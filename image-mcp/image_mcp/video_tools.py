"""Tools MCP de generación de vídeo en dos fases (submit + status).

La generación de vídeo tarda de minutos a horas según el provider, así que
ninguna tool bloquea esperando el resultado: `video_generate` valida, estima el
coste, aplica el guardarraíl y hace SOLO el submit (devuelve un task_id al
instante); `video_status` hace como máximo un request por llamada y descarga el
MP4 a disco en cuanto el clip está listo (crítico: Gemini borra el vídeo del
servidor a los 2 días y PiAPI no documenta su retención).

Las implementaciones `_*_impl` son puras (sin decorador MCP) para que los tests
y el CLI de integración (`tests/video_cli.py`) puedan invocarlas directamente.
"""

from __future__ import annotations

import json
from datetime import datetime, timedelta
from typing import Any

from mcp.server.fastmcp import FastMCP

from image_mcp import video_store
from image_mcp.config import config
from image_mcp.video_adapters import build_adapter
from image_mcp.video_pricing import (
    VIDEO_PRICING,
    estimate_video_cost,
    price_per_second,
)
from image_mcp.video_providers import (
    VIDEO_MODELS,
    VIDEO_PROVIDERS,
    VideoModelSpec,
    normalize_params,
    resolve_provider_and_model,
)
from image_mcp.video_store import VideoTask

# Retención estimada del vídeo en el servidor del provider, en días.
# Gemini documenta 2; fal documenta >=7; PiAPI no lo documenta (3 asumido por
# analogía con sus otros modelos).
_RETENTION_DAYS = {"gemini": 2, "fal": 7, "piapi": 3}

_RAW_LIMIT = 2048  # bytes aprox. de respuesta cruda que se persisten por task


def _now_iso() -> str:
    return datetime.now().isoformat(timespec="seconds")


def _trim_raw(raw: dict[str, Any] | None) -> dict[str, Any] | None:
    """Recorta la respuesta cruda del provider a ~2 KB para el task store."""
    if raw is None:
        return None
    try:
        text = json.dumps(raw, ensure_ascii=False, default=str)
    except Exception:
        return {"unserializable": str(raw)[:_RAW_LIMIT]}
    if len(text) <= _RAW_LIMIT:
        return raw
    return {"truncated": text[:_RAW_LIMIT]}


def _provider_key_status(provider: str) -> tuple[bool, str]:
    """Devuelve (clave_configurada, nombre_de_env_a_configurar) del provider."""
    if provider == "gemini":
        return bool(config.GEMINI_API_KEY), "GEMINI_API_KEY"
    if provider == "fal":
        return bool(config.FAL_KEY), "FAL_KEY"
    if provider == "piapi":
        return bool(config.PIAPI_KEY), "PIAPI_KEY (o PYAPI_API_KEY)"
    return False, "desconocida"


def _require_key(provider: str) -> None:
    ok, env_name = _provider_key_status(provider)
    if not ok:
        raise RuntimeError(
            f"El provider '{provider}' no tiene API key configurada. "
            f"Define {env_name} en image-mcp/.env o backend/.env."
        )


def _effective_cost_ceiling(max_cost: float | None) -> float:
    """Techo efectivo: `max_cost` solo puede endurecer el techo global, nunca superarlo."""
    if max_cost is None:
        return config.VIDEO_MAX_COST_USD
    return min(max_cost, config.VIDEO_MAX_COST_USD)


def _apply_cost_guard(cost: dict[str, Any], max_cost: float | None) -> str | None:
    """Aplica el guardarraíl de coste ANTES del submit.

    Devuelve un aviso (str) si se continúa sin tarifa conocida, o lanza
    RuntimeError si la estimación supera el techo o no se puede garantizar.
    """
    ceiling = _effective_cost_ceiling(max_cost)
    cost_usd = cost.get("cost_usd")

    if cost_usd is None:
        if max_cost is not None:
            raise RuntimeError(
                "No hay tarifa registrada para esa combinación de modelo y "
                "resolución, así que no se puede garantizar el max_cost pedido. "
                "Generación abortada sin llamar a la API. Revisa "
                "data/video_pricing.json o quita max_cost si asumes el riesgo."
            )
        return (
            "⚠️ Sin tarifa registrada para esta combinación: el coste real es "
            "desconocido y no se aplicó guardarraíl."
        )

    if cost_usd > ceiling:
        origin = (
            f"max_cost={max_cost}" if max_cost is not None and max_cost <= ceiling
            else f"techo global IMAGE_MCP_VIDEO_MAX_COST={config.VIDEO_MAX_COST_USD}"
        )
        raise RuntimeError(
            f"Generación abortada SIN llamar a la API: coste estimado "
            f"${cost_usd:.2f} supera el techo ${ceiling:.2f} ({origin}). "
            f"Opciones: baja la duración o la resolución, elige un modelo más "
            f"barato, o sube max_cost/IMAGE_MCP_VIDEO_MAX_COST a conciencia."
        )
    return None


def _format_cost_line(cost: dict[str, Any]) -> str:
    cost_usd = cost.get("cost_usd")
    if cost_usd is None:
        return f"Coste estimado: n/d ({cost.get('note', 'sin tarifa')})"
    return (
        f"Coste estimado: ${cost_usd:.4f} USD "
        f"(${cost.get('price_per_second'):.4f}/s x {cost.get('duration_seconds')}s, "
        f"{cost.get('resolution')}, tarifas {cost.get('pricing_updated')})"
    )


# --------------------------------------------------------------------------- #
# video_generate
# --------------------------------------------------------------------------- #


async def _video_generate_impl(
    prompt: str,
    provider: str | None = None,
    model: str | None = None,
    image_url: str | None = None,
    duration: int | None = None,
    resolution: str | None = None,
    aspect_ratio: str | None = None,
    audio: bool | None = None,
    negative_prompt: str | None = None,
    fps: int | None = None,
    max_cost: float | None = None,
    filename: str | None = None,
) -> str:
    if not prompt or not prompt.strip():
        raise RuntimeError("El prompt está vacío")

    # 1-2. Resolver provider/modelo y comprobar la clave.
    provider_name, spec = resolve_provider_and_model(provider, model)
    _require_key(provider_name)

    # 3-4. Normalizar parámetros y estimar coste.
    params, notes = normalize_params(
        spec, duration, resolution, aspect_ratio, audio, fps, image_url
    )
    cost = estimate_video_cost(
        provider_name,
        spec.model_id,
        params["duration"],
        params["resolution"],
        params["audio"],
    )

    # 5. Guardarraíl de coste, SIEMPRE antes de tocar la API.
    guard_warning = _apply_cost_guard(cost, max_cost)

    params["negative_prompt"] = negative_prompt
    params["filename"] = filename

    # 6. Persistir el task en estado queued ANTES del submit: un fallo del
    #    submit deja rastro en disco en vez de perderse.
    now = _now_iso()
    task = VideoTask(
        schema_version=1,
        task_id=video_store.new_task_id(),
        provider=provider_name,
        model=spec.model_id,
        status="queued",
        prompt=prompt,
        params=params,
        normalization_notes=notes,
        native={},
        cost_estimate=cost,
        cost_actual=None,
        created_at=now,
        updated_at=now,
        completed_at=None,
        expires_at_hint=None,
        video_url=None,
        video_path=None,
        error=None,
        poll_count=0,
        raw_last_status=None,
    )
    video_store.save(task)

    # 7. Submit. En error: el task queda en failed con el motivo y se relanza.
    adapter = build_adapter(provider_name)
    try:
        submit = await adapter.submit(spec, prompt, params)
    except Exception as exc:
        video_store.update(task.task_id, status="failed", error=str(exc))
        raise

    expires_hint = (
        datetime.now() + timedelta(days=_RETENTION_DAYS[provider_name])
    ).isoformat(timespec="seconds")
    video_store.update(
        task.task_id,
        native=submit.native,
        expires_at_hint=expires_hint,
        raw_last_status=_trim_raw(submit.raw),
    )

    # 8. Respuesta inmediata: nunca se hace polling aquí.
    lines = [
        "🎬 Generación de vídeo lanzada (NO bloqueante).",
        "",
        f"Task ID: {task.task_id}",
        f"Provider/modelo: {provider_name}/{spec.model_id}",
        f"Parámetros: {json.dumps({k: v for k, v in params.items() if v is not None}, ensure_ascii=False)}",
    ]
    if notes:
        lines.append("Ajustes aplicados: " + " | ".join(notes))
    lines.append(_format_cost_line(cost))
    if guard_warning:
        lines.append(guard_warning)
    if spec.deprecated_on:
        lines.append(f"⚠️ Modelo deprecado a partir de {spec.deprecated_on}.")
    lines += [
        f"Espera típica: {spec.typical_wait}",
        "",
        f'Consulta el estado con: video_status(task_id="{task.task_id}")',
        "El task sobrevive a reinicios del MCP (persistido en output/video-tasks/).",
    ]
    return "\n".join(lines)


# --------------------------------------------------------------------------- #
# video_status
# --------------------------------------------------------------------------- #


def _final_video_name(task: VideoTask) -> str:
    """Nombre final del MP4: `filename` del caller o `<task_id>-<slug>.mp4`."""
    filename = (task.params or {}).get("filename")
    if filename:
        return filename if filename.lower().endswith(".mp4") else f"{filename}.mp4"
    from image_mcp.server import _slugify  # import perezoso: evita ciclo

    return f"{task.task_id}-{_slugify(task.prompt)}.mp4"


def _log_video_generation(task: VideoTask) -> None:
    """Registra el vídeo en generations.jsonl + sidecar, vía el logger del server."""
    from image_mcp.server import _log_generation  # import perezoso: evita ciclo
    from pathlib import Path

    cost_for_log = task.cost_actual or task.cost_estimate or {}
    _log_generation(
        Path(task.video_path),
        kind="video",
        prompt=task.prompt,
        provider=task.provider,
        model=task.model,
        params={k: v for k, v in (task.params or {}).items() if v is not None},
        meta={
            "provider": task.provider,
            "model": task.model,
            "task_id": task.task_id,
            "video_url": task.video_url,
            "duration_seconds": (task.params or {}).get("duration"),
        },
        cost=cost_for_log,
        extra={
            "task_id": task.task_id,
            "duration_seconds": (task.params or {}).get("duration"),
            "cost_estimate": task.cost_estimate,
            "cost_actual": task.cost_actual,
            "video_url": task.video_url,
        },
    )


def _completed_message(task: VideoTask) -> str:
    cost_actual = task.cost_actual or {}
    cost_usd = cost_actual.get("cost_usd")
    if cost_usd is not None:
        real = "" if cost_actual.get("is_estimate") else " (real, informado por el provider)"
        cost_line = f"Coste: ${float(cost_usd):.4f} USD{real}"
        if cost_actual.get("is_estimate"):
            cost_line += " (estimado, el provider no expone coste real)"
    else:
        cost_line = _format_cost_line(task.cost_estimate or {})
    return "\n".join(
        [
            "✅ Vídeo completado.",
            "",
            f"Task ID: {task.task_id}",
            f"Provider/modelo: {task.provider}/{task.model}",
            f"Fichero local: {task.video_path}",
            f"URL del provider: {task.video_url or 'n/d'}",
            cost_line,
            f"Registrado en: {config.OUTPUT_DIR / 'generations.jsonl'}",
        ]
    )


async def _video_status_impl(task_id: str, download: bool = True) -> str:
    # 1. Cargar el task; error legible si no existe.
    try:
        task = video_store.load(task_id)
    except KeyError as exc:
        raise RuntimeError(
            f"{exc.args[0]} Usa video_list_tasks() para ver los tasks registrados."
        ) from exc

    # 2. Estados terminales ya resueltos: respuesta cacheada, sin red.
    if task.status == "completed" and task.video_path:
        from pathlib import Path

        if Path(task.video_path).is_file():
            return _completed_message(task)
    if task.status == "failed":
        return (
            f"❌ Task {task.task_id} falló: {task.error or 'motivo desconocido'}\n"
            f"Coste estimado no consumido salvo que el provider facture fallos."
        )
    if task.status == "expired":
        est = (task.cost_estimate or {}).get("cost_usd")
        est_str = f"${est:.4f}" if est is not None else "n/d"
        return (
            f"⌛ Task {task.task_id} expirado: el vídeo ya no es recuperable del "
            f"provider y no hay copia local. Coste ya incurrido (estimado): {est_str}."
        )

    # 3. Un único request de estado al provider. Se persiste también `native`:
    #    algunos adaptadores lo mutan durante status (p.ej. status_via de Gemini).
    adapter = build_adapter(task.provider)
    status = await adapter.status(task)
    task = video_store.update(
        task.task_id,
        status=status.state,
        poll_count=task.poll_count + 1,
        error=status.error,
        native=task.native,
        raw_last_status=_trim_raw(status.raw),
    )

    # 4. Transiciones.
    if status.state == "completed":
        if not download:
            video_store.update(task.task_id, completed_at=_now_iso())
            return (
                f"✅ Task {task.task_id} completado en el provider (download=False: "
                f"no se ha descargado). Vuelve a llamar con download=True pronto: "
                f"la retención es limitada ({_RETENTION_DAYS[task.provider]} días aprox.)."
            )
        # Descargar YA: la retención del provider es corta (Gemini 2 días).
        payload = await adapter.result(task, config.VIDEO_DIR)

        video_path = payload.video_path
        if video_path is not None:
            desired = config.VIDEO_DIR / _final_video_name(task)
            if video_path != desired:
                desired.parent.mkdir(parents=True, exist_ok=True)
                import os

                os.replace(video_path, desired)
                video_path = desired

        cost_actual = payload.cost_actual or dict(
            task.cost_estimate or {}, source="estimate"
        )
        task = video_store.update(
            task.task_id,
            status="completed",
            completed_at=_now_iso(),
            video_url=payload.video_url,
            video_path=str(video_path) if video_path else None,
            cost_actual=cost_actual,
        )
        _log_video_generation(task)
        return _completed_message(task)

    if status.state == "failed":
        return (
            f"❌ Task {task.task_id} falló en el provider: "
            f"{status.error or 'motivo desconocido'}"
        )

    if status.state == "expired":
        return (
            f"⌛ Task {task.task_id} ya no existe en el provider (expirado). "
            f"El vídeo no es recuperable."
        )

    # queued / running.
    spec = VIDEO_MODELS.get(task.provider, {}).get(task.model)
    wait_hint = spec.typical_wait if spec else "desconocida"
    progress = f" Progreso: {status.progress:.0%}." if status.progress is not None else ""
    return (
        f"⏳ Task {task.task_id}: {task.status} (consulta nº {task.poll_count})."
        f"{progress}\n"
        f"Espera típica de {task.provider}/{task.model}: {wait_hint}.\n"
        f"Vuelve a llamar a video_status más tarde; el task persiste en disco."
    )


# --------------------------------------------------------------------------- #
# video_list_models / video_list_tasks
# --------------------------------------------------------------------------- #


def _spec_durations_str(spec: VideoModelSpec) -> str:
    if spec.durations is not None:
        return ", ".join(str(d) for d in spec.durations) + " s"
    lo, hi = spec.duration_range  # type: ignore[misc]
    return f"{lo}-{hi} s (entero)"


def _video_list_models_impl(provider: str | None = None) -> str:
    providers = [provider.strip().lower()] if provider else list(VIDEO_MODELS)
    for p in providers:
        if p not in VIDEO_MODELS:
            raise RuntimeError(
                f"Provider desconocido: '{p}'. Usa: {', '.join(VIDEO_MODELS)}"
            )

    updated = VIDEO_PRICING.get("updated", "n/d")
    lines = [
        f"Modelos de vídeo disponibles (tarifas de {updated}, USD por segundo):",
        "",
    ]
    for p in providers:
        ok, env_name = _provider_key_status(p)
        estado = "✅ clave configurada" if ok else f"⚠️ falta la API key ({env_name})"
        lines.append(f"## {p}  ({estado})")
        lines.append(f"Notas del provider: {VIDEO_PROVIDERS[p]['notes']}")
        for model_id, spec in VIDEO_MODELS[p].items():
            prices = []
            for res in spec.resolutions:
                pps = price_per_second(p, model_id, res, audio=True)
                prices.append(f"{res}: ${pps:.2f}/s" if pps is not None else f"{res}: n/d")
            default_cost = estimate_video_cost(
                p, model_id, spec.default_duration, spec.default_resolution,
                spec.default_audio,
            ).get("cost_usd")
            default_cost_str = f"${default_cost:.2f}" if default_cost is not None else "n/d"
            lines.append(f"### {spec.label}  (`{model_id}`)")
            lines.append(f"- Precio/segundo: {' | '.join(prices)}")
            lines.append(
                f"- Duraciones: {_spec_durations_str(spec)} | Resoluciones: "
                f"{', '.join(spec.resolutions)}"
            )
            lines.append(
                f"- Defaults: {spec.default_duration}s {spec.default_resolution} "
                f"{spec.default_aspect_ratio} (clip default ≈ {default_cost_str})"
            )
            lines.append(
                f"- Audio: {'siempre incluido' if spec.audio_mode == 'always' else 'opcional (default ' + ('on' if spec.default_audio else 'off') + ')'}"
                f" | i2v: {'sí' if spec.supports_i2v else 'no'}"
                + (f" (endpoint {spec.i2v_model_id})" if spec.i2v_model_id else "")
            )
            lines.append(f"- Espera típica: {spec.typical_wait}")
            if spec.deprecated_on:
                lines.append(f"- ⚠️ DEPRECADO a partir de {spec.deprecated_on}")
            lines.append(f"- Notas: {spec.notes}")
            lines.append("")
    lines.append(
        f"Techo de coste por generación: ${config.VIDEO_MAX_COST_USD:.2f} "
        f"(env IMAGE_MCP_VIDEO_MAX_COST); el parámetro max_cost solo puede endurecerlo."
    )
    return "\n".join(lines)


def _video_list_tasks_impl(limit: int = 10, status: str | None = None) -> str:
    tasks = video_store.list_tasks(limit=limit, status=status)
    if not tasks:
        filtro = f" con estado '{status}'" if status else ""
        return f"No hay tasks de vídeo registrados{filtro}. (Store: {config.VIDEO_TASKS_DIR})"

    lines = [f"Tasks de vídeo ({len(tasks)} mostrados, store: {config.VIDEO_TASKS_DIR}):", ""]
    for t in tasks:
        est = (t.cost_estimate or {}).get("cost_usd")
        act = (t.cost_actual or {}).get("cost_usd") if t.cost_actual else None
        est_str = f"${est:.4f}" if est is not None else "n/d"
        act_str = f"${act:.4f}" if act is not None else "n/d"
        lines.append(
            f"• {t.task_id} [{t.status}] {t.provider}/{t.model}\n"
            f"  Creado: {t.created_at} | Actualizado: {t.updated_at}\n"
            f"  Coste estimado: {est_str} | real: {act_str}\n"
            f"  Fichero: {t.video_path or 'n/d'}\n"
            f"  Prompt: {t.prompt[:100]}{'…' if len(t.prompt) > 100 else ''}"
        )
    return "\n".join(lines)


# --------------------------------------------------------------------------- #
# Registro en el servidor MCP
# --------------------------------------------------------------------------- #


def register_video_tools(mcp: FastMCP) -> None:
    """Registra las 4 tools de vídeo en el servidor FastMCP."""

    @mcp.tool()
    async def video_generate(
        prompt: str,
        provider: str | None = None,
        model: str | None = None,
        image_url: str | None = None,
        duration: int | None = None,
        resolution: str | None = None,
        aspect_ratio: str | None = None,
        audio: bool | None = None,
        negative_prompt: str | None = None,
        fps: int | None = None,
        max_cost: float | None = None,
        filename: str | None = None,
    ) -> str:
        """Lanza una generación de vídeo y devuelve un task_id AL INSTANTE (no espera).

        Patrón en dos fases: esta tool solo valida, estima el coste y hace el
        submit; el vídeo tarda de minutos a horas según el provider. Consulta el
        progreso con video_status(task_id) cuando quieras: el task persiste en
        disco y sobrevive a reinicios.

        Providers y modelos (precios SIEMPRE vía video_list_models, no de memoria):
        - gemini (default): Veo 3.1 Lite/Fast/estándar. Duraciones 4/6/8s, audio
          siempre incluido. Lite es el más barato de la familia.
        - fal: LTX-2.3 Fast. Duraciones 6-20s, resolución mínima 1080p, audio
          desactivable sin descuento. model parametrizable a otros ids de fal.
        - piapi: Seedance 2 (seedance-2-fast default). Duraciones 4-15s, default
          480p (720p cuesta el doble). OJO: colas de HORAS entre 09:00 y 15:00 GMT.

        Args:
            prompt: Descripción del vídeo a generar.
            provider: 'gemini' | 'fal' | 'piapi'. Default 'gemini'.
            model: id concreto del modelo; si se omite, el default del provider.
            image_url: imagen inicial (i2v): URL pública, o ruta local (solo
                gemini y fal; piapi exige URL pública).
            duration: segundos; si el valor no es válido para el modelo se
                redondea HACIA ARRIBA al permitido más cercano (con aviso).
            resolution: si no es válida para el modelo -> error con las válidas.
            aspect_ratio: p.ej. '16:9' (default), '9:16' según modelo.
            audio: false para desactivar donde se pueda (Veo siempre lo incluye).
            negative_prompt: solo Veo.
            fps: solo fal (24/25/48/50; >10s fuerza 25).
            max_cost: USD; si la estimación lo supera, aborta SIN llamar a la
                API. Además rige el techo global IMAGE_MCP_VIDEO_MAX_COST.
            filename: nombre del MP4 final (opcional).

        Devuelve task_id, parámetros normalizados y coste estimado.
        """
        return await _video_generate_impl(
            prompt=prompt,
            provider=provider,
            model=model,
            image_url=image_url,
            duration=duration,
            resolution=resolution,
            aspect_ratio=aspect_ratio,
            audio=audio,
            negative_prompt=negative_prompt,
            fps=fps,
            max_cost=max_cost,
            filename=filename,
        )

    @mcp.tool()
    async def video_status(task_id: str, download: bool = True) -> str:
        """Consulta el estado de una generación de vídeo (1 request como máximo).

        Si el vídeo está listo lo DESCARGA inmediatamente a output/videos/ (la
        retención en el provider es corta: Gemini 2 días) y registra la
        generación con su coste en generations.jsonl. Si sigue en cola, vuelve a
        llamar más tarde: en PiAPI/Seedance la cola puede ser de horas entre las
        09:00 y las 15:00 GMT, eso NO es un error.

        Args:
            task_id: el id devuelto por video_generate (vid_...).
            download: false para consultar sin descargar el MP4.
        """
        return await _video_status_impl(task_id=task_id, download=download)

    @mcp.tool()
    def video_list_models(provider: str | None = None) -> str:
        """Lista los modelos de vídeo disponibles con su precio por segundo.

        Precios leídos de la tabla versionada data/video_pricing.json (con
        fecha); incluye duraciones y resoluciones válidas, defaults, audio, i2v
        y estado de la API key de cada provider.

        Args:
            provider: filtra por 'gemini' | 'fal' | 'piapi' (opcional).
        """
        return _video_list_models_impl(provider=provider)

    @mcp.tool()
    def video_list_tasks(limit: int = 10, status: str | None = None) -> str:
        """Lista las generaciones de vídeo registradas (para recuperar task_ids).

        Útil si se perdió un task_id: el store persiste en output/video-tasks/
        y sobrevive a reinicios del MCP.

        Args:
            limit: nº de tasks más recientes (0 = todos).
            status: filtra por 'queued'|'running'|'completed'|'failed'|'expired'.
        """
        return _video_list_tasks_impl(limit=limit, status=status)
