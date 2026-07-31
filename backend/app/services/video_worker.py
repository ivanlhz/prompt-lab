"""Worker de fondo que hace polling de las video_tasks no terminales.

Arrancado en el `lifespan` de app/main.py (ver seccion 1.3 de
docs/VIDEO_TEAM_PLAN.md): el estado vive en SQLite, asi que un reinicio de
uvicorn no pierde nada. Al arrancar, `reconcile_on_startup` marca como
`failed`/`submit_interrupted` las filas `queued` sin `native` (submit inline
interrumpido a medias); NUNCA se reintenta un submit automaticamente por el
riesgo de doble cobro. Despues, `_run_loop` recoge las tasks `queued`/`running`
con `native` (submit ya hecho) y sigue el polling con backoff creciente.

Asume un unico proceso worker (un solo `uvicorn --workers 1`): dos procesos
polleando la misma fila duplicarian llamadas al provider. Ver seccion 6,
riesgo 10 del plan.
"""

from __future__ import annotations

import asyncio
import logging
import os
from datetime import datetime, timedelta, timezone

from sqlalchemy import select
from sqlalchemy.orm.attributes import flag_modified

from app.config import settings
from app.database import async_session
from app.models.video_task import VideoTask
from app.services.video_service import commit_with_lock
from app.video.adapters import build_adapter
from app.video.errors import VideoError

logger = logging.getLogger("app.video_worker")
logger.setLevel(logging.INFO)
# uvicorn no configura el root logger (solo sus propios loggers "uvicorn.*"),
# asi que sin esto los logger.info/.warning de este modulo no salen por
# consola. basicConfig() es no-op si el root ya tiene un handler.
logging.basicConfig(level=logging.INFO, format="%(asctime)s %(name)s %(levelname)s %(message)s")

_ACTIVE_STATES = ("queued", "running")

_task: asyncio.Task | None = None
_semaphore: asyncio.Semaphore | None = None


def _get_semaphore() -> asyncio.Semaphore:
    global _semaphore
    if _semaphore is None:
        _semaphore = asyncio.Semaphore(settings.VIDEO_MAX_CONCURRENT_POLLS)
    return _semaphore


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _aware(value: datetime | None) -> datetime | None:
    if value is None:
        return None
    if value.tzinfo is None:
        return value.replace(tzinfo=timezone.utc)
    return value


def _next_backoff_seconds(elapsed_since_submit: float) -> float:
    """Backoff por task: 5s los primeros 60s, luego 15s hasta 10 min, luego 30s."""
    if elapsed_since_submit < 60:
        return 5.0
    if elapsed_since_submit < 600:
        return 15.0
    return 30.0


async def reconcile_on_startup() -> None:
    """Marca como failed/submit_interrupted las filas queued sin native y >5 min."""
    cutoff = _now() - timedelta(minutes=5)
    async with async_session() as db:
        stmt = select(VideoTask).where(VideoTask.status.in_(_ACTIVE_STATES))
        tasks = (await db.execute(stmt)).scalars().all()
        changed = 0
        for task in tasks:
            if task.status != "queued" or task.native:
                continue
            created_at = _aware(task.created_at)
            if created_at is None or created_at > cutoff:
                continue
            task.status = "failed"
            task.error = (
                "Submit was interrupted (the process restarted before the submit "
                "to the provider completed)."
            )
            task.error_code = "submit_interrupted"
            task.updated_at = _now()
            changed += 1
        if changed:
            await commit_with_lock(db)
        logger.info("video_worker reconcile_on_startup: %d task(s) marked submit_interrupted", changed)


async def _poll_task(task_id: str) -> None:
    async with _get_semaphore():
        async with async_session() as db:
            task = await db.get(VideoTask, task_id)
            if not task or task.status not in _ACTIVE_STATES or not task.native:
                return

            submitted_at = _aware(task.submitted_at)
            if submitted_at and (_now() - submitted_at) > timedelta(
                minutes=settings.VIDEO_TASK_TIMEOUT_MINUTES
            ):
                task.status = "failed"
                task.error = (
                    f"Task timed out after {settings.VIDEO_TASK_TIMEOUT_MINUTES} minutes."
                )
                task.updated_at = _now()
                await commit_with_lock(db)
                logger.warning("video_worker: task %s timed out", task_id)
                return

            adapter = build_adapter(task.provider)
            try:
                status = await adapter.status(task)
            except Exception as exc:  # noqa: BLE001 - transient provider/network error
                # flag_modified: algunos adaptadores (Gemini) mutan task.native
                # in-place antes de poder lanzar (p.ej. status_via); sin esto
                # SQLAlchemy no detecta el cambio en un dict JSON mutado in-place
                # (una reasignacion `x = x` no lo marca dirty al ser el mismo objeto).
                flag_modified(task, "native")
                task.poll_count += 1
                task.updated_at = _now()
                elapsed = (_now() - submitted_at).total_seconds() if submitted_at else 0.0
                task.next_poll_at = _now() + timedelta(seconds=_next_backoff_seconds(elapsed))
                await commit_with_lock(db)
                logger.warning("video_worker: status poll failed for %s: %s", task_id, exc)
                return

            flag_modified(task, "native")  # ver comentario arriba
            task.poll_count += 1
            task.updated_at = _now()
            elapsed = (_now() - submitted_at).total_seconds() if submitted_at else 0.0
            task.next_poll_at = _now() + timedelta(seconds=_next_backoff_seconds(elapsed))

            if status.state in _ACTIVE_STATES:
                task.status = status.state
                await commit_with_lock(db)
                return

            if status.state == "failed":
                task.status = "failed"
                task.error = status.error or "Provider reported failure."
                await commit_with_lock(db)
                logger.info("video_worker: task %s failed at provider", task_id)
                return

            if status.state == "expired":
                task.status = "expired"
                task.error = "Video expired at the provider before it could be downloaded."
                await commit_with_lock(db)
                logger.info("video_worker: task %s expired", task_id)
                return

            # completed: descargar el MP4 a DATA_DIR/videos/<task_id>/result.mp4
            dest_dir = settings.videos_dir / task.task_id
            try:
                payload = await adapter.result(task, dest_dir)
            except VideoError as exc:
                task.status = "failed"
                task.error = exc.message
                task.error_code = exc.code
                await commit_with_lock(db)
                logger.warning("video_worker: result() failed for %s: %s", task_id, exc.message)
                return
            except Exception as exc:  # noqa: BLE001
                task.status = "failed"
                task.error = str(exc)
                await commit_with_lock(db)
                logger.warning("video_worker: result() failed for %s: %s", task_id, exc)
                return

            final_path = dest_dir / "result.mp4"
            if payload.video_path and payload.video_path != final_path:
                final_path.parent.mkdir(parents=True, exist_ok=True)
                os.replace(payload.video_path, final_path)
            elif payload.video_path is None:
                # No deberia ocurrir (todos los adaptadores devuelven video_path),
                # pero se deja constancia en vez de fallar en silencio.
                task.status = "failed"
                task.error = "Provider reported completed but returned no video file."
                await commit_with_lock(db)
                return

            completed_at = _now()
            task.status = "completed"
            task.completed_at = completed_at
            task.video_path = str(final_path)
            task.provider_video_url = payload.video_url
            task.cost_actual = payload.cost_actual or {
                **(task.cost_estimate or {}),
                "source": "estimate",
            }
            task.duration_ms = (
                int((completed_at - submitted_at).total_seconds() * 1000) if submitted_at else None
            )
            await commit_with_lock(db)
            logger.info("video_worker: task %s completed", task_id)


async def poll_once() -> None:
    """Un ciclo de polling: recoge tasks activas con submit ya hecho y debidas."""
    async with async_session() as db:
        stmt = select(VideoTask).where(VideoTask.status.in_(_ACTIVE_STATES))
        tasks = (await db.execute(stmt)).scalars().all()

    now = _now()
    due_ids = [
        t.task_id
        for t in tasks
        if t.native and (t.next_poll_at is None or _aware(t.next_poll_at) <= now)
    ]
    if not due_ids:
        return
    await asyncio.gather(*(_poll_task(task_id) for task_id in due_ids))


async def _run_loop() -> None:
    try:
        while True:
            try:
                await poll_once()
            except Exception:  # noqa: BLE001 - el loop nunca debe morir por un ciclo malo
                logger.exception("video_worker: unhandled error in poll_once")
            await asyncio.sleep(settings.VIDEO_POLL_TICK_SECONDS)
    except asyncio.CancelledError:
        raise


async def start() -> None:
    global _task
    await reconcile_on_startup()
    _task = asyncio.create_task(_run_loop(), name="video_worker")
    logger.info("video_worker started (tick=%ss)", settings.VIDEO_POLL_TICK_SECONDS)


async def stop() -> None:
    global _task
    if _task is None:
        return
    _task.cancel()
    try:
        await _task
    except asyncio.CancelledError:
        pass
    _task = None
    logger.info("video_worker stopped")
