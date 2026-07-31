"""Tests del guardarraíl de coste de video_generate.

El submit al provider es lo ÚLTIMO: si la estimación supera el techo (max_cost
o el global IMAGE_MCP_VIDEO_MAX_COST), la tool aborta sin llamar a la API.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest

import image_mcp.video_tools as video_tools
from image_mcp.config import config
from image_mcp.video_providers import SubmitResult


class FakeAdapter:
    """Adaptador falso que registra si submit fue invocado."""

    name = "fake"

    def __init__(self) -> None:
        self.submit_called = False

    async def submit(self, spec: Any, prompt: str, params: dict) -> SubmitResult:
        self.submit_called = True
        return SubmitResult(native={"fake_id": "abc"}, raw={})

    async def status(self, task: Any):  # pragma: no cover - no usado aquí
        raise AssertionError("status no debería llamarse en estos tests")

    async def result(self, task: Any, dest_dir: Path):  # pragma: no cover
        raise AssertionError("result no debería llamarse en estos tests")

    def estimate_cost(self, model, duration, resolution, audio):  # pragma: no cover
        return {}


@pytest.fixture()
def fake_env(tmp_path, monkeypatch):
    """Aísla store/salidas en tmp y configura claves falsas."""
    monkeypatch.setattr(config, "VIDEO_TASKS_DIR", tmp_path / "video-tasks")
    monkeypatch.setattr(config, "VIDEO_DIR", tmp_path / "videos")
    monkeypatch.setattr(config, "OUTPUT_DIR", tmp_path / "output")
    monkeypatch.setattr(config, "GEMINI_API_KEY", "clave-test")
    adapter = FakeAdapter()
    monkeypatch.setattr(video_tools, "build_adapter", lambda provider: adapter)
    return adapter


async def test_max_cost_inferior_aborta_sin_llamar_a_la_api(fake_env, tmp_path):
    # Veo Lite 4s 720p = $0.20 estimado; max_cost=0.01 debe abortar.
    with pytest.raises(RuntimeError, match="SIN llamar a la API"):
        await video_tools._video_generate_impl(
            prompt="un gato con sombrero", provider="gemini", max_cost=0.01
        )
    assert fake_env.submit_called is False
    # No se creó ningún task: el guardarraíl actúa antes de persistir nada.
    assert not list((tmp_path / "video-tasks").glob("*.json"))


async def test_techo_global_env_aborta_aunque_no_haya_max_cost(fake_env, monkeypatch):
    monkeypatch.setattr(config, "VIDEO_MAX_COST_USD", 0.01)
    with pytest.raises(RuntimeError, match="techo"):
        await video_tools._video_generate_impl(
            prompt="un gato con sombrero", provider="gemini"
        )
    assert fake_env.submit_called is False


async def test_max_cost_no_puede_superar_el_techo_global(fake_env, monkeypatch):
    # max_cost alto no relaja el techo global: min(max_cost, techo) manda.
    monkeypatch.setattr(config, "VIDEO_MAX_COST_USD", 0.01)
    with pytest.raises(RuntimeError):
        await video_tools._video_generate_impl(
            prompt="un gato con sombrero", provider="gemini", max_cost=99.0
        )
    assert fake_env.submit_called is False


async def test_sin_tarifa_con_max_cost_aborta(fake_env, monkeypatch):
    monkeypatch.setattr(
        video_tools,
        "estimate_video_cost",
        lambda *a, **k: {"cost_usd": None, "note": "sin tarifa"},
    )
    with pytest.raises(RuntimeError, match="no se puede garantizar"):
        await video_tools._video_generate_impl(
            prompt="un gato con sombrero", provider="gemini", max_cost=1.0
        )
    assert fake_env.submit_called is False


async def test_sin_tarifa_sin_max_cost_continua_con_aviso(fake_env, monkeypatch):
    monkeypatch.setattr(
        video_tools,
        "estimate_video_cost",
        lambda *a, **k: {"cost_usd": None, "note": "sin tarifa"},
    )
    out = await video_tools._video_generate_impl(
        prompt="un gato con sombrero", provider="gemini"
    )
    assert fake_env.submit_called is True
    assert "Sin tarifa" in out


async def test_dentro_del_techo_hace_submit(fake_env):
    out = await video_tools._video_generate_impl(
        prompt="un gato con sombrero", provider="gemini", max_cost=1.0
    )
    assert fake_env.submit_called is True
    assert "vid_" in out
