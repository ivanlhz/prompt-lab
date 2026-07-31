"""Adaptador de video mock: sin red, sin coste, determinista por tiempo transcurrido.

Nuevo (no existe en image-mcp): permite probar el flujo E2E (submit -> poll ->
descarga) sin gastar dinero. Se activa solo si settings.VIDEO_MOCK_ENABLED
(ver app/services/video_service.py). Tres modelos:

- mock-fast: completa a los ~5s.
- mock-slow: completa a los ~30s (simula colas largas tipo PiAPI).
- mock-fail: falla deliberadamente a los ~5s.

`status` decide el estado segun el tiempo transcurrido desde `task.submitted_at`
(nunca hace red); `result` copia un fichero determinista de
settings.VIDEO_MOCK_FIXTURES_DIR a `dest_dir/result.mp4`.
"""

from __future__ import annotations

import shutil
import zlib
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from app.config import settings
from app.video.errors import VideoError
from app.video.providers import ResultPayload, StatusResult, SubmitResult, VideoModelSpec

_FAIL_AFTER_SECONDS = 5.0
_SLOW_AFTER_SECONDS = 30.0
_FAST_AFTER_SECONDS = 5.0


def _elapsed_seconds(task: Any) -> float:
    submitted_at = task.submitted_at
    if submitted_at is None:
        return 0.0
    if submitted_at.tzinfo is None:
        submitted_at = submitted_at.replace(tzinfo=timezone.utc)
    return (datetime.now(timezone.utc) - submitted_at).total_seconds()


class MockAdapter:
    """Adaptador `VideoProvider` determinista para pruebas E2E sin red ni coste."""

    name = "mock"

    async def submit(
        self, spec: VideoModelSpec, prompt: str, params: dict[str, Any]
    ) -> SubmitResult:
        return SubmitResult(
            native={"mock_model": spec.model_id},
            raw={"mock": True, "model": spec.model_id},
        )

    async def status(self, task: Any) -> StatusResult:
        elapsed = _elapsed_seconds(task)

        if task.model == "mock-fail":
            if elapsed < _FAIL_AFTER_SECONDS:
                state = "queued" if task.poll_count == 0 else "running"
                return StatusResult(state=state, progress=None, error=None, raw={"elapsed": elapsed})
            return StatusResult(
                state="failed",
                progress=None,
                error="Mock failure (deliberate, model='mock-fail').",
                raw={"elapsed": elapsed},
            )

        threshold = _SLOW_AFTER_SECONDS if task.model == "mock-slow" else _FAST_AFTER_SECONDS
        if elapsed < threshold:
            state = "queued" if task.poll_count == 0 else "running"
            return StatusResult(state=state, progress=None, error=None, raw={"elapsed": elapsed})
        return StatusResult(state="completed", progress=None, error=None, raw={"elapsed": elapsed})

    async def result(self, task: Any, dest_dir: Path) -> ResultPayload:
        fixtures_dir = Path(settings.VIDEO_MOCK_FIXTURES_DIR) if settings.VIDEO_MOCK_FIXTURES_DIR else None
        fixtures = sorted(fixtures_dir.glob("*.mp4")) if fixtures_dir and fixtures_dir.is_dir() else []
        if not fixtures:
            raise VideoError(
                "mock_fixture_missing",
                "No mock MP4 fixtures found. Set VIDEO_MOCK_FIXTURES_DIR to a "
                "directory containing at least one .mp4 file.",
                {"fixtures_dir": str(fixtures_dir) if fixtures_dir else None},
            )

        # zlib.crc32, no hash(): hash() de str es aleatorizado por proceso
        # (PYTHONHASHSEED), asi que el mismo task_id elegiria un fixture
        # distinto en cada reinicio; crc32 es estable entre procesos.
        chosen = fixtures[zlib.crc32(task.task_id.encode("utf-8")) % len(fixtures)]
        dest_dir.mkdir(parents=True, exist_ok=True)
        dest = dest_dir / "result.mp4"
        shutil.copyfile(chosen, dest)

        return ResultPayload(
            video_path=dest,
            video_url=None,
            cost_actual={"cost_usd": 0.0, "is_estimate": False, "source": "mock"},
            raw={"fixture": str(chosen)},
        )

    def estimate_cost(
        self, model: str, duration: int, resolution: str, audio: bool
    ) -> dict[str, Any]:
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
