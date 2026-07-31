"""Orquestacion del subsistema de video: modelos, estimacion, tasks.

Modos soportados: t2v (F-018), i2v (F-020), first_last (F-021). `create_task`
sigue el orden fijado en la seccion 1.6 y 4.1 punto 6 del plan: validar ->
normalizar -> estimar -> guardarrail de coste -> presupuesto diario -> resolver
imagen(es) -> persistir -> submit. El guardarrail y el presupuesto corren
SIEMPRE antes de tocar la API del provider y antes de crear la fila; la
resolucion de imagenes (incluida la subida a Cloudinary para piapi) corre
despues de los guardarrailes, para no gastarla si la generacion se bloquea.
"""

from __future__ import annotations

import asyncio
import secrets
import shutil
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import settings
from app.models.video_task import VideoTask
from app.schemas.video import (
    CostEstimate,
    CostGuard,
    VideoBudgetResponse,
    VideoEstimateBudget,
    VideoEstimateRequest,
    VideoEstimateResponse,
    VideoModelInfo,
    VideoModelsResponse,
    VideoProviderInfo,
    VideoTaskCreate,
    VideoTaskListResponse,
    VideoTaskRead,
    VideoTaskStatusRead,
)
from app.services import public_url_service, video_upload_service
from app.video.adapters import build_adapter
from app.video.errors import ProviderKeyMissing, VideoError
from app.video.pricing import VIDEO_PRICING, estimate_video_cost, price_per_second
from app.video.providers import (
    MOCK_MODELS,
    MOCK_PROVIDER_META,
    VIDEO_MODELS,
    VIDEO_PROVIDERS,
    VideoModelSpec,
    normalize_params,
)

_db_write_lock: asyncio.Lock | None = None

_BUDGET_WINDOW_HOURS = 24


def _get_db_write_lock() -> asyncio.Lock:
    global _db_write_lock
    if _db_write_lock is None:
        _db_write_lock = asyncio.Lock()
    return _db_write_lock


async def commit_with_lock(db: AsyncSession) -> None:
    """Serializa escrituras para evitar 'database is locked' con el worker en paralelo."""
    async with _get_db_write_lock():
        await db.commit()


def new_task_id() -> str:
    # UTC, no hora local: coherente con created_at/updated_at (ver _now()).
    timestamp = datetime.now(timezone.utc).strftime("%Y%m%d-%H%M%S")
    return f"vid_{timestamp}_{secrets.token_hex(3)}"


def _now() -> datetime:
    return datetime.now(timezone.utc)


# --------------------------------------------------------------------------- #
# Resolucion de provider/modelo (incluye "mock" si esta habilitado)
# --------------------------------------------------------------------------- #


def _provider_registry() -> dict[str, dict[str, VideoModelSpec]]:
    registry = dict(VIDEO_MODELS)
    if settings.VIDEO_MOCK_ENABLED:
        registry["mock"] = MOCK_MODELS
    return registry


def _provider_meta(provider: str) -> dict:
    if provider == "mock":
        return MOCK_PROVIDER_META
    return VIDEO_PROVIDERS[provider]


def _resolve(provider: str, model: str | None) -> tuple[str, VideoModelSpec]:
    registry = _provider_registry()
    provider_name = (provider or "").strip().lower()
    if provider_name not in registry:
        raise VideoError(
            "unknown_provider",
            f"Unknown video provider '{provider_name}'.",
            {"valid_providers": list(registry)},
        )
    models = registry[provider_name]
    model_id = model or _provider_meta(provider_name)["default_model"]
    if model_id not in models:
        raise VideoError(
            "unknown_model",
            f"Model '{model_id}' does not belong to provider '{provider_name}'.",
            {"valid_models": list(models)},
        )
    return provider_name, models[model_id]


def _key_configured(provider: str) -> bool:
    if provider == "gemini":
        return bool(settings.GEMINI_API_KEY)
    if provider == "fal":
        return bool(settings.FAL_KEY)
    if provider == "piapi":
        return bool(settings.pyapi_api_key)
    if provider == "mock":
        return True
    return False


# --------------------------------------------------------------------------- #
# 3.1 list_models
# --------------------------------------------------------------------------- #


def _model_info(provider: str, spec: VideoModelSpec) -> VideoModelInfo:
    if provider == "mock":
        prices = {res: 0.0 for res in spec.resolutions}
        unpriced: list[str] = []
    else:
        prices = {}
        unpriced = []
        for res in spec.resolutions:
            pps = price_per_second(provider, spec.model_id, res, audio=False)
            if pps is None:
                unpriced.append(res)
            else:
                prices[res] = pps

    return VideoModelInfo(
        id=spec.model_id,
        label=spec.label,
        durations=list(spec.durations) if spec.durations is not None else None,
        duration_range=list(spec.duration_range) if spec.duration_range is not None else None,
        resolutions=list(spec.resolutions),
        aspect_ratios=list(spec.aspect_ratios),
        default_duration=spec.default_duration,
        default_resolution=spec.default_resolution,
        default_aspect_ratio=spec.default_aspect_ratio,
        audio_mode=spec.audio_mode,
        default_audio=spec.default_audio,
        supports_t2v=spec.supports_t2v,
        supports_i2v=spec.supports_i2v,
        supports_first_last=spec.supports_first_last,
        first_last_forces_duration=spec.first_last_forces_duration,
        accepts_local_image=spec.accepts_local_image,
        forces_max_duration_at=list(spec.forces_max_duration_at),
        forced_duration_value=spec.forced_duration_value,
        fps_options=list(spec.fps_options),
        default_fps=spec.default_fps,
        supports_negative_prompt=spec.supports_negative_prompt,
        typical_wait=spec.typical_wait,
        deprecated_on=spec.deprecated_on,
        notes=spec.notes,
        price_per_second=prices,
        unpriced_resolutions=unpriced,
    )


def list_models() -> VideoModelsResponse:
    providers: list[VideoProviderInfo] = []
    for provider_name, models in VIDEO_MODELS.items():
        meta = VIDEO_PROVIDERS[provider_name]
        providers.append(
            VideoProviderInfo(
                name=provider_name,
                label=meta["label"],
                key_env=meta["key_env"],
                key_configured=_key_configured(provider_name),
                is_mock=False,
                notes=meta["notes"],
                models=[_model_info(provider_name, spec) for spec in models.values()],
            )
        )

    if settings.VIDEO_MOCK_ENABLED:
        providers.append(
            VideoProviderInfo(
                name="mock",
                label=MOCK_PROVIDER_META["label"],
                key_env=MOCK_PROVIDER_META["key_env"],
                key_configured=True,
                is_mock=True,
                notes=MOCK_PROVIDER_META["notes"],
                models=[_model_info("mock", spec) for spec in MOCK_MODELS.values()],
            )
        )

    return VideoModelsResponse(
        pricing_updated=VIDEO_PRICING.get("updated", ""),
        currency=VIDEO_PRICING.get("currency", "USD"),
        mock_enabled=settings.VIDEO_MOCK_ENABLED,
        max_cost_usd=settings.VIDEO_MAX_COST_USD,
        providers=providers,
    )


# --------------------------------------------------------------------------- #
# Normalizacion y coste compartidos por estimate() y create_task()
# --------------------------------------------------------------------------- #


def _public_params(params: dict) -> dict:
    """Params de ejecucion visibles al cliente: sin image_url (siempre None en F-018)."""
    return {k: v for k, v in params.items() if k != "image_url"}


def _normalize_or_raise(spec: VideoModelSpec, body: VideoEstimateRequest) -> tuple[dict, list[str]]:
    try:
        return normalize_params(
            spec, body.duration, body.resolution, body.aspect_ratio, body.audio, body.fps,
            image_url=None, mode=body.mode,
        )
    except RuntimeError as exc:
        raise VideoError("invalid_resolution", str(exc)) from exc


@dataclass
class _CostGuardEval:
    effective_ceiling_usd: float
    would_block: bool
    block_code: str | None
    warning: str | None


def _cost_guard(cost: dict, max_cost_usd: float | None) -> _CostGuardEval:
    ceiling = (
        min(max_cost_usd, settings.VIDEO_MAX_COST_USD)
        if max_cost_usd is not None
        else settings.VIDEO_MAX_COST_USD
    )
    cost_usd = cost.get("cost_usd")

    if cost_usd is None:
        if max_cost_usd is not None:
            return _CostGuardEval(
                ceiling, True, "no_pricing",
                "No pricing registered for this provider/model/resolution: cannot "
                "guarantee max_cost_usd.",
            )
        return _CostGuardEval(
            ceiling, False, None,
            "No pricing registered for this provider/model/resolution: cost is unknown.",
        )

    if cost_usd > ceiling:
        return _CostGuardEval(
            ceiling, True, "cost_guard_exceeded",
            f"Estimated cost ${cost_usd:.2f} exceeds the ceiling ${ceiling:.2f}.",
        )
    return _CostGuardEval(ceiling, False, None, None)


async def _budget_totals(db: AsyncSession) -> tuple[float, int]:
    window_start = _now() - timedelta(hours=_BUDGET_WINDOW_HOURS)
    stmt = select(VideoTask).where(VideoTask.created_at >= window_start)
    rows = (await db.execute(stmt)).scalars().all()
    spent = sum(float((r.cost_estimate or {}).get("cost_usd") or 0.0) for r in rows)
    return spent, len(rows)


def _estimate_cost(provider: str, model_id: str, duration: int, resolution: str, audio: bool) -> dict:
    """Estima el coste: el provider mock siempre cuesta 0 (no tiene tarifa en el JSON)."""
    if provider == "mock":
        return {
            "cost_usd": 0.0,
            "currency": "USD",
            "is_estimate": False,
            "price_per_second": 0.0,
            "duration_seconds": duration,
            "resolution": resolution,
            "audio": audio,
            "pricing_updated": "mock",
            "note": "Mock provider: no cost, no network.",
        }
    return estimate_video_cost(provider, model_id, duration, resolution, audio)


_SUPPORTED_MODES = ("t2v", "i2v", "first_last")


def _require_supported_mode(mode: str) -> None:
    if mode not in _SUPPORTED_MODES:
        raise VideoError(
            "unsupported_mode",
            f"Mode '{mode}' is not available yet: this feature only supports "
            "'t2v', 'i2v' and 'first_last'.",
        )


def _require_prompt(prompt: str) -> None:
    """Blocks whitespace-only prompts before any cost is incurred.

    VideoTaskCreate.prompt already has min_length=1 (rejects ""), but a
    whitespace-only string like " " passes that check and would still submit
    a real, billable generation to the provider.
    """
    if not prompt or not prompt.strip():
        raise VideoError("empty_prompt", "Prompt cannot be empty or whitespace-only.")


# --------------------------------------------------------------------------- #
# 3.2 estimate
# --------------------------------------------------------------------------- #


async def estimate(db: AsyncSession, body: VideoEstimateRequest) -> VideoEstimateResponse:
    _require_supported_mode(body.mode)
    provider_name, spec = _resolve(body.provider, body.model)
    if body.mode == "i2v" and not spec.supports_i2v:
        raise VideoError(
            "unsupported_mode",
            f"{provider_name}/{spec.model_id} does not support image-to-video (i2v).",
        )
    if body.mode == "first_last" and not spec.supports_first_last:
        raise VideoError(
            "unsupported_mode",
            f"{provider_name}/{spec.model_id} does not support first+last frame mode.",
        )
    params, notes = _normalize_or_raise(spec, body)

    cost = _estimate_cost(
        provider_name, spec.model_id, params["duration"], params["resolution"], params["audio"]
    )
    guard = _cost_guard(cost, body.max_cost_usd)

    spent_usd, _count = await _budget_totals(db)
    budget_usd = settings.VIDEO_DAILY_BUDGET_USD
    cost_usd = cost.get("cost_usd") or 0.0
    would_exceed = (spent_usd + cost_usd) > budget_usd

    return VideoEstimateResponse(
        provider=provider_name,
        model=spec.model_id,
        mode=body.mode,
        params={**_public_params(params), "negative_prompt": body.negative_prompt},
        normalization_notes=notes,
        cost_estimate=CostEstimate(**cost),
        cost_guard=CostGuard(
            max_cost_usd=settings.VIDEO_MAX_COST_USD,
            effective_ceiling_usd=guard.effective_ceiling_usd,
            would_block=guard.would_block,
            block_code=guard.block_code,
            warning=guard.warning,
        ),
        budget=VideoEstimateBudget(
            window_hours=_BUDGET_WINDOW_HOURS,
            budget_usd=budget_usd,
            spent_usd=round(spent_usd, 6),
            remaining_usd=round(budget_usd - spent_usd, 6),
            would_exceed=would_exceed,
        ),
    )


# --------------------------------------------------------------------------- #
# 3.4 create_task
# --------------------------------------------------------------------------- #


async def _resolve_and_prepare_image(
    image_id: str, spec: VideoModelSpec, provider_name: str
) -> tuple[str, str | None, str]:
    """Resuelve un image_id subido a (rel_path, public_url_or_None, submit_url).

    `rel_path` es la ruta relativa a `settings.videos_dir` para persistir en
    la fila (sirve tanto para source_image_path como para last_image_path).
    `submit_url` es lo que se pasa al adaptador: la ruta local si el provider
    la acepta (gemini/fal), o una URL publica subida via Cloudinary si no
    (piapi), en cuyo caso tambien se devuelve en `public_url_or_None`.
    """
    local_path = video_upload_service.resolve_image_path(image_id)
    if local_path is None:
        raise VideoError("missing_image", f"No uploaded image found for image_id '{image_id}'.")
    rel_path = local_path.relative_to(settings.videos_dir).as_posix()
    if spec.accepts_local_image:
        return rel_path, None, str(local_path)
    try:
        public_url = await public_url_service.get_public_url(local_path)
    except Exception as exc:
        raise VideoError(
            "public_url_unavailable", str(exc), {"provider": provider_name}
        ) from exc
    return rel_path, public_url, public_url


async def create_task(db: AsyncSession, body: VideoTaskCreate) -> VideoTaskRead:
    _require_prompt(body.prompt)
    _require_supported_mode(body.mode)

    if body.mode == "t2v" and (body.image_id or body.last_image_id):
        raise VideoError(
            "unsupported_mode",
            "mode='t2v' does not take image_id or last_image_id; use 'i2v' or "
            "'first_last' instead.",
        )
    if body.mode == "i2v":
        if body.last_image_id:
            raise VideoError(
                "unsupported_mode",
                "mode='i2v' does not take last_image_id; use 'first_last' for two images.",
            )
        if not body.image_id:
            raise VideoError("missing_image", "mode='i2v' requires image_id.")
    if body.mode == "first_last" and (not body.image_id or not body.last_image_id):
        raise VideoError(
            "missing_image",
            "mode='first_last' requires both image_id (first frame) and "
            "last_image_id (last frame).",
        )

    provider_name, spec = _resolve(body.provider, body.model)

    if body.mode == "i2v" and not spec.supports_i2v:
        raise VideoError(
            "unsupported_mode",
            f"{provider_name}/{spec.model_id} does not support image-to-video (i2v).",
        )
    if body.mode == "first_last" and not spec.supports_first_last:
        raise VideoError(
            "unsupported_mode",
            f"{provider_name}/{spec.model_id} does not support first+last frame mode.",
        )

    params, notes = _normalize_or_raise(spec, body)

    cost = _estimate_cost(
        provider_name, spec.model_id, params["duration"], params["resolution"], params["audio"]
    )

    guard = _cost_guard(cost, body.max_cost_usd)
    if guard.would_block:
        # context.cost_usd / context.effective_ceiling_usd are consumed as-is by
        # the frontend (F-019) to render the guard message; keep them flat, not
        # nested inside cost_estimate.
        raise VideoError(
            guard.block_code or "cost_guard_exceeded",
            guard.warning or "Cost guard blocked this generation.",
            {
                "cost_usd": cost.get("cost_usd"),
                "effective_ceiling_usd": guard.effective_ceiling_usd,
                "cost_estimate": cost,
            },
        )

    spent_usd, _count = await _budget_totals(db)
    cost_usd = cost.get("cost_usd") or 0.0
    budget_usd = settings.VIDEO_DAILY_BUDGET_USD
    if (spent_usd + cost_usd) > budget_usd:
        # context.budget_usd / context.remaining_usd are consumed as-is by the
        # frontend (F-019); remaining_usd matches the definition used in
        # VideoEstimateBudget (budget minus what was already spent today).
        raise VideoError(
            "daily_budget_exceeded",
            f"Daily budget of ${budget_usd:.2f} would be exceeded "
            f"(already spent ${spent_usd:.2f} + this ${cost_usd:.2f}).",
            {
                "budget_usd": budget_usd,
                "remaining_usd": round(budget_usd - spent_usd, 6),
                "spent_usd": spent_usd,
            },
        )

    # Resuelve la(s) imagen(es) de origen DESPUES de los guardarrailes (nada de
    # subir a Cloudinary si la generacion se va a bloquear igualmente), justo
    # antes de montar la fila. gemini/fal aceptan ruta local (leen bytes / data
    # URI); piapi exige URL publica, asi que se sube antes via public_url_service.
    source_image_rel_path: str | None = None
    source_image_public_url: str | None = None
    submit_image_url: str | None = None
    last_image_rel_path: str | None = None
    submit_last_image_url: str | None = None
    if body.mode in ("i2v", "first_last"):
        source_image_rel_path, source_image_public_url, submit_image_url = (
            await _resolve_and_prepare_image(body.image_id, spec, provider_name)
        )
    if body.mode == "first_last":
        last_image_rel_path, _last_public_url, submit_last_image_url = (
            await _resolve_and_prepare_image(body.last_image_id, spec, provider_name)
        )

    now = _now()
    task = VideoTask(
        task_id=new_task_id(),
        mode=body.mode,
        provider=provider_name,
        model=spec.model_id,
        status="queued",
        title=body.title,
        prompt=body.prompt,
        negative_prompt=body.negative_prompt,
        params=_public_params(params),
        normalization_notes=notes,
        native={},
        cost_estimate=cost,
        cost_actual=None,
        source_image_path=source_image_rel_path,
        source_image_public_url=source_image_public_url,
        last_image_path=last_image_rel_path,
        is_mock=(provider_name == "mock"),
        created_at=now,
        updated_at=now,
    )
    db.add(task)
    await commit_with_lock(db)
    await db.refresh(task)

    adapter = build_adapter(provider_name)
    submit_params = {
        **params,
        "negative_prompt": body.negative_prompt,
        "image_url": submit_image_url,
        "last_image_url": submit_last_image_url,
    }
    try:
        submit_result = await adapter.submit(spec, body.prompt, submit_params)
    except ProviderKeyMissing as exc:
        return await _mark_task_failed(db, task, str(exc), "provider_key_missing")
    except Exception as exc:
        return await _mark_task_failed(db, task, str(exc), "submit_failed")

    task.native = submit_result.native
    task.submitted_at = now
    task.next_poll_at = now
    task.updated_at = _now()
    await commit_with_lock(db)
    await db.refresh(task)
    return _to_task_read(task)


async def _mark_task_failed(
    db: AsyncSession, task: VideoTask, error: str, error_code: str | None
) -> VideoTaskRead:
    task.status = "failed"
    task.error = error
    task.error_code = error_code
    task.updated_at = _now()
    await commit_with_lock(db)
    await db.refresh(task)
    return _to_task_read(task)


# --------------------------------------------------------------------------- #
# Lectura de tasks
# --------------------------------------------------------------------------- #


def _model_label(provider: str, model: str) -> str:
    registry = _provider_registry()
    spec = registry.get(provider, {}).get(model)
    return spec.label if spec else model


def _to_task_read(task: VideoTask) -> VideoTaskRead:
    video_url = f"/api/video/file/{task.task_id}/result.mp4" if task.video_path else None
    source_image_url = (
        f"/api/video/file/{task.source_image_path}" if task.source_image_path else None
    )
    last_image_url = (
        f"/api/video/file/{task.last_image_path}" if task.last_image_path else None
    )
    return VideoTaskRead(
        task_id=task.task_id,
        mode=task.mode,
        provider=task.provider,
        model=task.model,
        model_label=_model_label(task.provider, task.model),
        status=task.status,
        title=task.title,
        prompt=task.prompt,
        negative_prompt=task.negative_prompt,
        params=task.params or {},
        normalization_notes=task.normalization_notes or [],
        cost_estimate=task.cost_estimate,
        cost_actual=task.cost_actual,
        video_url=video_url,
        provider_video_url=task.provider_video_url,
        source_image_url=source_image_url,
        last_image_url=last_image_url,
        error=task.error,
        error_code=task.error_code,
        progress=None,
        poll_count=task.poll_count,
        is_mock=task.is_mock,
        created_at=task.created_at,
        updated_at=task.updated_at,
        completed_at=task.completed_at,
        expires_at_hint=task.expires_at_hint,
        duration_ms=task.duration_ms,
    )


async def get_task(db: AsyncSession, task_id: str) -> VideoTaskRead | None:
    task = await db.get(VideoTask, task_id)
    return _to_task_read(task) if task else None


async def get_task_status(db: AsyncSession, task_id: str) -> VideoTaskStatusRead | None:
    task = await db.get(VideoTask, task_id)
    if not task:
        return None
    video_url = f"/api/video/file/{task.task_id}/result.mp4" if task.video_path else None
    cost_actual_usd = (task.cost_actual or {}).get("cost_usd") if task.cost_actual else None
    return VideoTaskStatusRead(
        task_id=task.task_id,
        status=task.status,
        progress=None,
        poll_count=task.poll_count,
        updated_at=task.updated_at,
        completed_at=task.completed_at,
        video_url=video_url,
        cost_actual_usd=cost_actual_usd,
        duration_ms=task.duration_ms,
        error=task.error,
        error_code=task.error_code,
    )


async def list_tasks(
    db: AsyncSession,
    status: str | None = None,
    provider: str | None = None,
    mode: str | None = None,
    limit: int = 20,
    offset: int = 0,
) -> VideoTaskListResponse:
    stmt = select(VideoTask)
    count_stmt = select(func.count()).select_from(VideoTask)
    if status:
        stmt = stmt.where(VideoTask.status == status)
        count_stmt = count_stmt.where(VideoTask.status == status)
    if provider:
        stmt = stmt.where(VideoTask.provider == provider)
        count_stmt = count_stmt.where(VideoTask.provider == provider)
    if mode:
        stmt = stmt.where(VideoTask.mode == mode)
        count_stmt = count_stmt.where(VideoTask.mode == mode)

    total = (await db.execute(count_stmt)).scalar_one()
    stmt = stmt.order_by(VideoTask.created_at.desc()).limit(limit).offset(offset)
    rows = (await db.execute(stmt)).scalars().all()
    return VideoTaskListResponse(
        items=[_to_task_read(r) for r in rows], total=total, limit=limit, offset=offset
    )


async def cancel_task(db: AsyncSession, task_id: str) -> VideoTaskRead | None:
    task = await db.get(VideoTask, task_id)
    if not task:
        return None
    if task.status in ("queued", "running"):
        task.status = "cancelled"
        task.error = (
            "Cancelled locally; the provider may still bill the generation."
        )
        task.updated_at = _now()
        await commit_with_lock(db)
        await db.refresh(task)
    return _to_task_read(task)


async def delete_task(db: AsyncSession, task_id: str) -> bool:
    task = await db.get(VideoTask, task_id)
    if not task:
        return False
    task_dir = settings.videos_dir / task_id
    if task_dir.exists():
        shutil.rmtree(task_dir)
    await db.delete(task)
    await commit_with_lock(db)
    return True


async def budget(db: AsyncSession) -> VideoBudgetResponse:
    spent_usd, count = await _budget_totals(db)
    budget_usd = settings.VIDEO_DAILY_BUDGET_USD
    return VideoBudgetResponse(
        window_hours=_BUDGET_WINDOW_HOURS,
        budget_usd=budget_usd,
        spent_usd=round(spent_usd, 6),
        remaining_usd=round(budget_usd - spent_usd, 6),
        task_count=count,
    )
