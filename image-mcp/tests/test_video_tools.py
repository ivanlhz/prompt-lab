"""Tests de las tools de vídeo (impls puras) con adaptadores falsos.

Cubren: ciclo completo generate -> status -> descarga -> log, respuesta
cacheada sin red en estados terminales, persistencia del task antes del submit
y notas de normalización en la respuesta.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest

import image_mcp.video_tools as video_tools
from image_mcp import video_store
from image_mcp.config import config
from image_mcp.video_providers import ResultPayload, StatusResult, SubmitResult


class FakeAdapter:
    """Adaptador falso configurable por test."""

    name = "fake"

    def __init__(self, states: list[str] | None = None) -> None:
        self.submit_calls = 0
        self.status_calls = 0
        self.result_calls = 0
        self.states = list(states or [])
        self.fail_submit = False

    async def submit(self, spec: Any, prompt: str, params: dict) -> SubmitResult:
        self.submit_calls += 1
        if self.fail_submit:
            raise RuntimeError("boom del provider")
        return SubmitResult(native={"fake_id": "abc"}, raw={"queued": True})

    async def status(self, task: Any) -> StatusResult:
        self.status_calls += 1
        state = self.states.pop(0) if self.states else "running"
        error = "se rompió" if state == "failed" else None
        return StatusResult(state=state, progress=None, error=error, raw={"s": state})

    async def result(self, task: Any, dest_dir: Path) -> ResultPayload:
        self.result_calls += 1
        dest_dir.mkdir(parents=True, exist_ok=True)
        path = dest_dir / "descarga-cruda.mp4"
        path.write_bytes(b"mp4 falso")
        return ResultPayload(
            video_path=path,
            video_url="https://cdn.example/video.mp4",
            cost_actual={"cost_usd": 0.4, "is_estimate": False, "source": "test"},
            raw={},
        )

    def estimate_cost(self, model, duration, resolution, audio):  # pragma: no cover
        return {}


@pytest.fixture()
def fake_env(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "VIDEO_TASKS_DIR", tmp_path / "video-tasks")
    monkeypatch.setattr(config, "VIDEO_DIR", tmp_path / "videos")
    monkeypatch.setattr(config, "OUTPUT_DIR", tmp_path / "output")
    (tmp_path / "output").mkdir()
    monkeypatch.setattr(config, "GEMINI_API_KEY", "clave-test")
    monkeypatch.setattr(config, "PIAPI_KEY", "clave-test")
    adapter = FakeAdapter()
    monkeypatch.setattr(video_tools, "build_adapter", lambda provider: adapter)
    return adapter


def _task_id_from(out: str) -> str:
    for line in out.splitlines():
        if line.startswith("Task ID: "):
            return line.removeprefix("Task ID: ").strip()
    raise AssertionError(f"Sin task_id en la salida:\n{out}")


async def test_generate_devuelve_task_id_y_persiste_queued(fake_env):
    out = await video_tools._video_generate_impl(
        prompt="una peonza girando", provider="gemini"
    )
    task_id = _task_id_from(out)
    assert task_id.startswith("vid_")
    task = video_store.load(task_id)
    assert task.status == "queued"
    assert task.native == {"fake_id": "abc"}
    assert task.cost_estimate["cost_usd"] == pytest.approx(0.20)
    assert "video_status" in out


async def test_generate_normaliza_duration_5_en_veo_a_6_con_nota(fake_env):
    out = await video_tools._video_generate_impl(
        prompt="una peonza girando", provider="gemini", duration=5
    )
    task = video_store.load(_task_id_from(out))
    assert task.params["duration"] == 6
    assert any("ajustada a 6s" in n for n in task.normalization_notes)
    assert "Ajustes aplicados" in out


async def test_generate_con_submit_roto_deja_task_failed(fake_env, tmp_path):
    fake_env.fail_submit = True
    with pytest.raises(RuntimeError, match="boom del provider"):
        await video_tools._video_generate_impl(
            prompt="una peonza girando", provider="gemini"
        )
    # El task se persistió ANTES del submit y quedó marcado como failed.
    tasks = list((tmp_path / "video-tasks").glob("vid_*.json"))
    assert len(tasks) == 1
    data = json.loads(tasks[0].read_text(encoding="utf-8"))
    assert data["status"] == "failed"
    assert "boom del provider" in data["error"]


async def test_ciclo_completo_hasta_descarga_y_log(fake_env, tmp_path):
    out = await video_tools._video_generate_impl(
        prompt="una peonza girando", provider="gemini", filename="peonza"
    )
    task_id = _task_id_from(out)

    fake_env.states = ["running", "completed"]

    primero = await video_tools._video_status_impl(task_id)
    assert "running" in primero
    assert fake_env.result_calls == 0

    segundo = await video_tools._video_status_impl(task_id)
    assert "✅" in segundo

    task = video_store.load(task_id)
    assert task.status == "completed"
    assert task.video_path is not None and task.video_path.endswith("peonza.mp4")
    assert Path(task.video_path).is_file()
    assert task.cost_actual["is_estimate"] is False

    # Log central con kind="video" y sidecar junto al MP4.
    log_file = tmp_path / "output" / "generations.jsonl"
    entries = [json.loads(l) for l in log_file.read_text(encoding="utf-8").splitlines()]
    assert len(entries) == 1
    entry = entries[0]
    assert entry["kind"] == "video"
    assert entry["media_type"] == "video"
    assert entry["provider"] == "gemini"
    assert entry["task_id"] == task_id
    assert entry["cost_actual"]["cost_usd"] == pytest.approx(0.4)
    assert Path(task.video_path + ".json").is_file()


async def test_status_terminal_con_fichero_no_toca_la_red(fake_env, tmp_path):
    out = await video_tools._video_generate_impl(
        prompt="una peonza girando", provider="gemini"
    )
    task_id = _task_id_from(out)
    mp4 = tmp_path / "videos" / "ya-descargado.mp4"
    mp4.parent.mkdir(parents=True, exist_ok=True)
    mp4.write_bytes(b"mp4")
    video_store.update(
        task_id,
        status="completed",
        video_path=str(mp4),
        cost_actual={"cost_usd": 0.2, "is_estimate": True},
    )

    fake_env.status_calls = 0
    out2 = await video_tools._video_status_impl(task_id)
    assert "✅" in out2
    assert fake_env.status_calls == 0  # cero requests: respuesta cacheada


async def test_status_failed_devuelve_motivo(fake_env):
    out = await video_tools._video_generate_impl(
        prompt="una peonza girando", provider="gemini"
    )
    task_id = _task_id_from(out)
    fake_env.states = ["failed"]
    res = await video_tools._video_status_impl(task_id)
    assert "❌" in res
    assert "se rompió" in res


async def test_status_task_inexistente_sugiere_list_tasks(fake_env):
    with pytest.raises(RuntimeError, match="video_list_tasks"):
        await video_tools._video_status_impl("vid_00000000-000000_ffffff")


async def test_list_models_incluye_precios_y_ids_exactos(fake_env):
    out = video_tools._video_list_models_impl()
    assert "veo-3.1-lite-generate-preview" in out
    assert "fal-ai/ltx-2.3/text-to-video/fast" in out
    assert "seedance-2-fast" in out
    assert "$0.05/s" in out  # Veo Lite 720p
    assert "$0.06/s" in out  # LTX-2.3 Fast 1080p
    assert "$0.08/s" in out  # Seedance Fast 480p
    assert "2026-07" in out  # fecha de la tabla


async def test_list_tasks_muestra_el_task(fake_env):
    out = await video_tools._video_generate_impl(
        prompt="una peonza girando", provider="gemini"
    )
    task_id = _task_id_from(out)
    listado = video_tools._video_list_tasks_impl()
    assert task_id in listado
    assert "queued" in listado
