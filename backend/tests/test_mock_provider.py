"""Tests del adaptador mock (app/video/adapters/mock.py, seccion 4.1 punto 3
de docs/VIDEO_TEAM_PLAN.md). Nuevo: no existe en image-mcp.

`status` decide el estado por tiempo transcurrido desde `task.submitted_at`
sin red; `result` copia un fixture MP4 determinista y nunca reporta coste.
"""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from types import SimpleNamespace

import pytest

from app.config import settings
from app.video.adapters.mock import MockAdapter
from app.video.errors import VideoError
from app.video.providers import MOCK_MODELS


def _make_task(model: str, seconds_ago: float, poll_count: int = 0, task_id: str = "vid_mock_test"):
    return SimpleNamespace(
        task_id=task_id,
        provider="mock",
        model=model,
        prompt="a paper boat",
        params={},
        native={"mock_model": model},
        submitted_at=datetime.now(timezone.utc) - timedelta(seconds=seconds_ago),
        poll_count=poll_count,
    )


async def test_submit_no_hace_red_y_devuelve_native():
    adapter = MockAdapter()
    result = await adapter.submit(MOCK_MODELS["mock-fast"], "prompt", {})
    assert result.native == {"mock_model": "mock-fast"}


async def test_status_mock_fast_primer_poll_es_queued():
    adapter = MockAdapter()
    task = _make_task("mock-fast", seconds_ago=0.1, poll_count=0)
    result = await adapter.status(task)
    assert result.state == "queued"


async def test_status_mock_fast_antes_del_umbral_es_running():
    adapter = MockAdapter()
    task = _make_task("mock-fast", seconds_ago=1, poll_count=1)
    result = await adapter.status(task)
    assert result.state == "running"


async def test_status_mock_fast_tras_el_umbral_es_completed():
    adapter = MockAdapter()
    task = _make_task("mock-fast", seconds_ago=6, poll_count=2)
    result = await adapter.status(task)
    assert result.state == "completed"


async def test_status_mock_slow_no_completa_antes_de_30s():
    adapter = MockAdapter()
    task = _make_task("mock-slow", seconds_ago=10, poll_count=1)
    result = await adapter.status(task)
    assert result.state == "running"


async def test_status_mock_slow_completa_tras_30s():
    adapter = MockAdapter()
    task = _make_task("mock-slow", seconds_ago=31, poll_count=1)
    result = await adapter.status(task)
    assert result.state == "completed"


async def test_status_mock_fail_falla_tras_el_umbral():
    adapter = MockAdapter()
    task = _make_task("mock-fail", seconds_ago=6, poll_count=1)
    result = await adapter.status(task)
    assert result.state == "failed"
    assert result.error is not None


async def test_result_copia_un_fixture_a_result_mp4(tmp_path, monkeypatch, mock_fixtures_dir):
    monkeypatch.setattr(settings, "VIDEO_MOCK_FIXTURES_DIR", str(mock_fixtures_dir))
    adapter = MockAdapter()
    task = _make_task("mock-fast", seconds_ago=6)

    payload = await adapter.result(task, tmp_path)

    assert payload.video_path == tmp_path / "result.mp4"
    assert payload.video_path.read_bytes() in {b"FAKE-MP4-BYTES-A", b"FAKE-MP4-BYTES-B"}
    assert payload.cost_actual == {"cost_usd": 0.0, "is_estimate": False, "source": "mock"}


async def test_result_sin_fixtures_lanza_video_error_mock_fixture_missing(tmp_path, monkeypatch):
    empty_dir = tmp_path / "empty-fixtures"
    empty_dir.mkdir()
    monkeypatch.setattr(settings, "VIDEO_MOCK_FIXTURES_DIR", str(empty_dir))
    adapter = MockAdapter()
    task = _make_task("mock-fast", seconds_ago=6)

    with pytest.raises(VideoError) as exc_info:
        await adapter.result(task, tmp_path / "dest")

    assert exc_info.value.code == "mock_fixture_missing"


def test_estimate_cost_es_siempre_cero():
    adapter = MockAdapter()
    result = adapter.estimate_cost("mock-fast", duration=4, resolution="720p", audio=False)
    assert result["cost_usd"] == 0.0
    assert result["is_estimate"] is False
