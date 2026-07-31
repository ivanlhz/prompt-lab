"""Tests del worker de fondo (app/services/video_worker.py, seccion 4.1 punto 7
y criterio 4 de F-018 en agent-os/features.json).

La prueba de fuego REAL del criterio 4 (uvicorn arriba, task mock en curso,
matar el proceso, relanzar, ver el log del worker recuperandola hasta
completed) se documenta aparte con un uvicorn real (ver informe final); estos
tests cubren la logica que hace posible esa recuperacion: reconciliacion al
arranque y el ciclo de polling, sin depender de un proceso real.
"""

from __future__ import annotations

from datetime import datetime, timedelta, timezone

import pytest

from app.config import settings
from app.database import async_session
from app.models.video_task import VideoTask
from app.services import video_worker


async def _insert_task(**overrides) -> VideoTask:
    now = datetime.now(timezone.utc)
    fields = dict(
        task_id="vid_worker_test_000001",
        mode="t2v",
        provider="mock",
        model="mock-fast",
        status="queued",
        prompt="a paper boat",
        params={"duration": 4, "resolution": "720p", "aspect_ratio": "16:9", "audio": False, "fps": None},
        normalization_notes=[],
        native={},
        cost_estimate={"cost_usd": 0.0},
        cost_actual=None,
        is_mock=True,
        created_at=now,
        updated_at=now,
    )
    fields.update(overrides)
    task = VideoTask(**fields)
    async with async_session() as db:
        db.add(task)
        await db.commit()
        await db.refresh(task)
    return task


async def _reload(task_id: str) -> VideoTask:
    async with async_session() as db:
        return await db.get(VideoTask, task_id)


# --------------------------------------------------------------------------- #
# reconcile_on_startup: submit interrumpido
# --------------------------------------------------------------------------- #


async def test_reconcile_marca_queued_sin_native_y_antiguo_como_submit_interrupted():
    stale = datetime.now(timezone.utc) - timedelta(minutes=10)
    await _insert_task(
        task_id="vid_worker_test_stale",
        status="queued",
        native={},
        created_at=stale,
        updated_at=stale,
    )

    await video_worker.reconcile_on_startup()

    task = await _reload("vid_worker_test_stale")
    assert task.status == "failed"
    assert task.error_code == "submit_interrupted"


async def test_reconcile_no_toca_queued_reciente_sin_native():
    await _insert_task(task_id="vid_worker_test_fresh", status="queued", native={})

    await video_worker.reconcile_on_startup()

    task = await _reload("vid_worker_test_fresh")
    assert task.status == "queued"
    assert task.error_code is None


async def test_reconcile_no_toca_queued_antiguo_con_native_ya_enviado():
    stale = datetime.now(timezone.utc) - timedelta(minutes=10)
    await _insert_task(
        task_id="vid_worker_test_submitted",
        status="queued",
        native={"mock_model": "mock-fast"},
        created_at=stale,
        updated_at=stale,
        submitted_at=stale,
    )

    await video_worker.reconcile_on_startup()

    task = await _reload("vid_worker_test_submitted")
    assert task.status == "queued"
    assert task.error_code is None


# --------------------------------------------------------------------------- #
# poll: transiciones del provider mock
# --------------------------------------------------------------------------- #


async def test_poll_task_mock_fast_primer_poll_es_queued():
    submitted_at = datetime.now(timezone.utc) - timedelta(seconds=1)
    await _insert_task(
        task_id="vid_worker_test_first_poll",
        status="queued",
        native={"mock_model": "mock-fast"},
        submitted_at=submitted_at,
    )

    await video_worker._poll_task("vid_worker_test_first_poll")

    task = await _reload("vid_worker_test_first_poll")
    assert task.status == "queued"
    assert task.poll_count == 1


async def test_poll_task_mock_fast_running_antes_del_umbral():
    submitted_at = datetime.now(timezone.utc) - timedelta(seconds=1)
    await _insert_task(
        task_id="vid_worker_test_running",
        status="queued",
        native={"mock_model": "mock-fast"},
        submitted_at=submitted_at,
        poll_count=1,
    )

    await video_worker._poll_task("vid_worker_test_running")

    task = await _reload("vid_worker_test_running")
    assert task.status == "running"
    assert task.poll_count == 2


async def test_poll_task_mock_fast_completa_y_descarga_a_result_mp4(monkeypatch, mock_fixtures_dir):
    monkeypatch.setattr(settings, "VIDEO_MOCK_FIXTURES_DIR", str(mock_fixtures_dir))
    submitted_at = datetime.now(timezone.utc) - timedelta(seconds=6)
    await _insert_task(
        task_id="vid_worker_test_completed",
        status="running",
        native={"mock_model": "mock-fast"},
        submitted_at=submitted_at,
        poll_count=1,
    )

    await video_worker._poll_task("vid_worker_test_completed")

    task = await _reload("vid_worker_test_completed")
    assert task.status == "completed"
    assert task.video_path is not None
    assert task.video_path.endswith("result.mp4")
    assert task.cost_actual == {"cost_usd": 0.0, "is_estimate": False, "source": "mock"}
    assert task.duration_ms is not None
    assert task.duration_ms >= 0


async def test_poll_task_mock_fail_marca_failed_con_mensaje():
    submitted_at = datetime.now(timezone.utc) - timedelta(seconds=6)
    await _insert_task(
        task_id="vid_worker_test_failed",
        status="running",
        provider="mock",
        model="mock-fail",
        native={"mock_model": "mock-fail"},
        submitted_at=submitted_at,
        poll_count=1,
    )

    await video_worker._poll_task("vid_worker_test_failed")

    task = await _reload("vid_worker_test_failed")
    assert task.status == "failed"
    assert task.error is not None


async def test_poll_task_result_sin_fixtures_marca_mock_fixture_missing(monkeypatch, tmp_path):
    empty_dir = tmp_path / "empty"
    empty_dir.mkdir()
    monkeypatch.setattr(settings, "VIDEO_MOCK_FIXTURES_DIR", str(empty_dir))
    submitted_at = datetime.now(timezone.utc) - timedelta(seconds=6)
    await _insert_task(
        task_id="vid_worker_test_missing_fixture",
        status="running",
        native={"mock_model": "mock-fast"},
        submitted_at=submitted_at,
        poll_count=1,
    )

    await video_worker._poll_task("vid_worker_test_missing_fixture")

    task = await _reload("vid_worker_test_missing_fixture")
    assert task.status == "failed"
    assert task.error_code == "mock_fixture_missing"


async def test_poll_task_timeout_marca_failed(monkeypatch):
    monkeypatch.setattr(settings, "VIDEO_TASK_TIMEOUT_MINUTES", 1)
    submitted_at = datetime.now(timezone.utc) - timedelta(minutes=5)
    await _insert_task(
        task_id="vid_worker_test_timeout",
        status="running",
        native={"mock_model": "mock-slow"},
        model="mock-slow",
        submitted_at=submitted_at,
        poll_count=1,
    )

    await video_worker._poll_task("vid_worker_test_timeout")

    task = await _reload("vid_worker_test_timeout")
    assert task.status == "failed"
    assert "timed out" in task.error.lower()


async def test_poll_task_ignora_tasks_sin_native_submit_no_hecho():
    await _insert_task(task_id="vid_worker_test_no_native", status="queued", native={})

    await video_worker._poll_task("vid_worker_test_no_native")

    task = await _reload("vid_worker_test_no_native")
    assert task.status == "queued"
    assert task.poll_count == 0


# --------------------------------------------------------------------------- #
# poll_once: recoge solo las tasks debidas (native presente y next_poll_at vencido)
# --------------------------------------------------------------------------- #


async def test_poll_once_completa_ciclo_hasta_completed(monkeypatch, mock_fixtures_dir):
    """Simula el flujo completo end-to-end del worker sin sleeps reales:
    queued -> running -> completed, avanzando `submitted_at` hacia el pasado
    entre ciclos en vez de esperar segundos reales de reloj."""
    monkeypatch.setattr(settings, "VIDEO_MOCK_FIXTURES_DIR", str(mock_fixtures_dir))
    now = datetime.now(timezone.utc)
    await _insert_task(
        task_id="vid_worker_test_e2e",
        status="queued",
        native={"mock_model": "mock-fast"},
        submitted_at=now,
        next_poll_at=now,
    )

    await video_worker.poll_once()
    task = await _reload("vid_worker_test_e2e")
    assert task.status in ("queued", "running")

    # Adelanta el reloj simulado: retrocede submitted_at 6s y fuerza next_poll_at
    # al pasado para que el segundo ciclo la recoja de inmediato.
    async with async_session() as db:
        row = await db.get(VideoTask, "vid_worker_test_e2e")
        row.submitted_at = now - timedelta(seconds=6)
        row.next_poll_at = now - timedelta(seconds=1)
        await db.commit()

    await video_worker.poll_once()
    task = await _reload("vid_worker_test_e2e")
    assert task.status == "completed"


# --------------------------------------------------------------------------- #
# regresion: mutacion in-place de task.native (Gemini status_via) persiste
# --------------------------------------------------------------------------- #


async def test_poll_task_persiste_mutacion_in_place_de_native(monkeypatch):
    """GeminiVeoAdapter.status() muta task.native["status_via"] in-place (no
    reasigna el dict). Sin flag_modified(task, "native") en video_worker.py,
    SQLAlchemy no detecta el cambio en el JSON column y el commit no lo
    persiste: tras recargar la fila, status_via se perderia."""
    from google.genai import types

    operation_name = "models/veo-3.1-lite-generate-preview/operations/regression"
    operation = types.GenerateVideosOperation(name=operation_name, done=False)

    class _FakeModels:
        def generate_videos(self, **kwargs):  # pragma: no cover - no se usa aqui
            raise AssertionError("submit should not be called by a status poll")

    class _FakeOperations:
        def get(self, operation, *, config=None):
            return operation

    class _FakeGenaiClient:
        def __init__(self, *args, **kwargs):
            self.models = _FakeModels()
            self.operations = _FakeOperations()

    monkeypatch.setattr("google.genai.Client", lambda *a, **k: _FakeGenaiClient())
    monkeypatch.setattr(settings, "GEMINI_API_KEY", "test-gemini-key")

    submitted_at = datetime.now(timezone.utc)
    await _insert_task(
        task_id="vid_worker_test_native_mutation",
        provider="gemini",
        model="veo-3.1-lite-generate-preview",
        status="queued",
        native={"operation_name": operation_name},
        submitted_at=submitted_at,
        poll_count=0,
    )

    await video_worker._poll_task("vid_worker_test_native_mutation")

    task = await _reload("vid_worker_test_native_mutation")
    assert task.native.get("status_via") == "sdk"
