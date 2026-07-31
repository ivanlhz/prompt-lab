"""Tests de la API HTTP de video (httpx ASGITransport, ver seccion 4.1 punto 14
y los 10 criterios de aceptacion de F-018 en agent-os/features.json).
"""

from __future__ import annotations

import asyncio

import httpx
import pytest
import respx

from app.config import settings
from app.services import video_worker
from app.video.adapters.fal import FalAdapter
from app.video.providers import VIDEO_MODELS


# --------------------------------------------------------------------------- #
# criterio 1: GET /api/video/models
# --------------------------------------------------------------------------- #


async def test_get_models_incluye_los_tres_providers_reales_y_mock(client):
    resp = await client.get("/api/video/models")
    assert resp.status_code == 200
    body = resp.json()

    names = {p["name"] for p in body["providers"]}
    assert names == {"gemini", "fal", "piapi", "mock"}
    assert body["mock_enabled"] is True
    assert body["max_cost_usd"] == settings.VIDEO_MAX_COST_USD

    gemini = next(p for p in body["providers"] if p["name"] == "gemini")
    lite = next(m for m in gemini["models"] if m["id"] == "veo-3.1-lite-generate-preview")
    assert lite["price_per_second"] == {"720p": 0.05, "1080p": 0.08}
    assert lite["durations"] == [4, 6, 8]
    assert lite["duration_range"] is None
    assert lite["default_duration"] == 4
    assert lite["default_resolution"] == "720p"
    assert lite["supports_t2v"] is True
    assert lite["supports_i2v"] is True
    assert lite["supports_first_last"] is False
    assert lite["forced_duration_value"] == 8
    assert lite["forces_max_duration_at"] == ["1080p"]

    piapi = next(p for p in body["providers"] if p["name"] == "piapi")
    seedance = next(m for m in piapi["models"] if m["id"] == "seedance-2-fast")
    assert seedance["duration_range"] == [4, 15]
    assert seedance["durations"] is None

    mock = next(p for p in body["providers"] if p["name"] == "mock")
    assert mock["is_mock"] is True
    assert mock["key_configured"] is True
    ids = {m["id"] for m in mock["models"]}
    assert ids == {"mock-fast", "mock-slow", "mock-fail"}
    for model in mock["models"]:
        assert all(v == 0.0 for v in model["price_per_second"].values())


async def test_get_models_sin_mock_no_lo_incluye(client, monkeypatch):
    monkeypatch.setattr(settings, "VIDEO_MOCK_ENABLED", False)
    resp = await client.get("/api/video/models")
    names = {p["name"] for p in resp.json()["providers"]}
    assert "mock" not in names


# --------------------------------------------------------------------------- #
# criterio 2: POST /api/video/estimate sin red
# --------------------------------------------------------------------------- #


@respx.mock
async def test_estimate_no_abre_ninguna_conexion_de_red(client):
    resp = await client.post(
        "/api/video/estimate",
        json={
            "mode": "t2v",
            "provider": "gemini",
            "model": "veo-3.1-lite-generate-preview",
            "prompt": "",
            "duration": 4,
            "resolution": "1080p",
        },
    )
    assert resp.status_code == 200
    body = resp.json()
    assert body["params"]["duration"] == 8  # 1080p fuerza 8s en Veo Lite
    assert any("8s" in n for n in body["normalization_notes"])
    assert body["cost_estimate"]["cost_usd"] == pytest.approx(0.64)
    assert body["cost_guard"]["would_block"] is False
    assert body["budget"]["would_exceed"] is False


async def test_estimate_unknown_provider_400(client):
    resp = await client.post(
        "/api/video/estimate", json={"mode": "t2v", "provider": "does-not-exist", "model": "x"}
    )
    assert resp.status_code == 400
    assert resp.json()["detail"]["code"] == "unknown_provider"


async def test_estimate_unknown_model_400(client):
    resp = await client.post(
        "/api/video/estimate",
        json={"mode": "t2v", "provider": "gemini", "model": "not-a-real-model"},
    )
    assert resp.status_code == 400
    assert resp.json()["detail"]["code"] == "unknown_model"


async def test_estimate_invalid_resolution_400(client):
    resp = await client.post(
        "/api/video/estimate",
        json={
            "mode": "t2v",
            "provider": "fal",
            "model": "fal-ai/ltx-2.3/text-to-video/fast",
            "resolution": "720p",
        },
    )
    assert resp.status_code == 400
    assert resp.json()["detail"]["code"] == "invalid_resolution"


async def test_estimate_first_last_con_veo_lite_400_unsupported_mode(client):
    # F-021 criterio 1: veo-3.1-lite declara supports_first_last=false.
    resp = await client.post(
        "/api/video/estimate",
        json={"mode": "first_last", "provider": "gemini", "model": "veo-3.1-lite-generate-preview"},
    )
    assert resp.status_code == 400
    assert resp.json()["detail"]["code"] == "unsupported_mode"


async def test_estimate_mode_desconocido_400_unsupported_mode(client):
    resp = await client.post(
        "/api/video/estimate",
        json={"mode": "omni_reference", "provider": "gemini", "model": "veo-3.1-lite-generate-preview"},
    )
    assert resp.status_code == 400
    assert resp.json()["detail"]["code"] == "unsupported_mode"


# --------------------------------------------------------------------------- #
# criterio 3: guardarrail de coste y presupuesto diario
# --------------------------------------------------------------------------- #


class _ExplodingModels:
    def generate_videos(self, **kwargs):
        raise AssertionError("the provider API must never be called when a guard blocks")


class _ExplodingGenaiClient:
    def __init__(self, *args, **kwargs):
        self.models = _ExplodingModels()


async def test_create_task_cost_guard_exceeded_no_llama_api_ni_crea_fila(client, monkeypatch):
    monkeypatch.setattr("google.genai.Client", _ExplodingGenaiClient)

    resp = await client.post(
        "/api/video/tasks",
        json={
            "mode": "t2v",
            "provider": "gemini",
            "model": "veo-3.1-lite-generate-preview",
            "prompt": "a cat",
            "duration": 4,
            "resolution": "720p",
            "max_cost_usd": 0.01,
        },
    )
    assert resp.status_code == 400
    detail = resp.json()["detail"]
    assert detail["code"] == "cost_guard_exceeded"
    # Claves consumidas literalmente por el frontend (F-019): deben ser planas,
    # no anidadas dentro de otro objeto.
    assert detail["context"]["cost_usd"] == pytest.approx(0.20)
    assert detail["context"]["effective_ceiling_usd"] == 0.01

    listing = await client.get("/api/video/tasks")
    assert listing.json()["total"] == 0


async def test_create_task_daily_budget_exceeded_no_llama_api_ni_crea_fila(client, monkeypatch):
    monkeypatch.setattr("google.genai.Client", _ExplodingGenaiClient)
    monkeypatch.setattr(settings, "VIDEO_DAILY_BUDGET_USD", 0.01)

    resp = await client.post(
        "/api/video/tasks",
        json={
            "mode": "t2v",
            "provider": "gemini",
            "model": "veo-3.1-lite-generate-preview",
            "prompt": "a cat",
            "duration": 4,
            "resolution": "720p",
        },
    )
    assert resp.status_code == 400
    detail = resp.json()["detail"]
    assert detail["code"] == "daily_budget_exceeded"
    # Claves consumidas literalmente por el frontend (F-019).
    assert detail["context"]["budget_usd"] == 0.01
    assert detail["context"]["remaining_usd"] == pytest.approx(0.01)

    listing = await client.get("/api/video/tasks")
    assert listing.json()["total"] == 0


async def test_create_task_unsupported_mode_400(client):
    # t2v/i2v/first_last son los unicos modos reales; cualquier otra cadena
    # se rechaza sin llegar a resolver provider/modelo.
    resp = await client.post(
        "/api/video/tasks",
        json={"mode": "omni_reference", "provider": "mock", "model": "mock-fast", "prompt": "a cat"},
    )
    assert resp.status_code == 400
    assert resp.json()["detail"]["code"] == "unsupported_mode"


async def test_create_task_prompt_vacio_422(client):
    resp = await client.post(
        "/api/video/tasks",
        json={"mode": "t2v", "provider": "mock", "model": "mock-fast", "prompt": ""},
    )
    assert resp.status_code == 422  # pydantic min_length=1, envelope de FastAPI

    listing = await client.get("/api/video/tasks")
    assert listing.json()["total"] == 0


async def test_create_task_prompt_solo_espacios_400_empty_prompt(client):
    resp = await client.post(
        "/api/video/tasks",
        json={"mode": "t2v", "provider": "mock", "model": "mock-fast", "prompt": "   "},
    )
    assert resp.status_code == 400
    assert resp.json()["detail"]["code"] == "empty_prompt"

    listing = await client.get("/api/video/tasks")
    assert listing.json()["total"] == 0


async def test_estimate_tolera_prompt_vacio_a_diferencia_de_create_task(client):
    """VideoEstimateRequest NO exige prompt (el estimate no cuesta dinero)."""
    resp = await client.post(
        "/api/video/estimate",
        json={"mode": "t2v", "provider": "mock", "model": "mock-fast", "prompt": ""},
    )
    assert resp.status_code == 200


# --------------------------------------------------------------------------- #
# criterio 6/7 (mock + submit) + criterios generales de creacion de tasks
# --------------------------------------------------------------------------- #


async def test_create_task_mock_success_queda_en_queued(client):
    resp = await client.post(
        "/api/video/tasks",
        json={
            "mode": "t2v",
            "provider": "mock",
            "model": "mock-fast",
            "prompt": "a paper boat sailing across a puddle",
            "duration": 4,
            "resolution": "720p",
        },
    )
    assert resp.status_code == 201
    body = resp.json()
    assert body["status"] == "queued"
    assert body["provider"] == "mock"
    assert body["model_label"] == "Mock (fast)"
    assert body["is_mock"] is True
    assert body["cost_estimate"]["cost_usd"] == 0.0
    assert body["params"] == {
        "duration": 4, "resolution": "720p", "aspect_ratio": "16:9", "audio": False, "fps": None,
    }
    assert body["video_url"] is None


async def test_mock_flow_completa_en_menos_de_15_segundos(client, mock_fixtures_dir, monkeypatch):
    """Criterio 6: queued -> running -> completed en <15s, cost_usd 0.0, sin red."""
    monkeypatch.setattr(settings, "VIDEO_MOCK_FIXTURES_DIR", str(mock_fixtures_dir))

    with respx.mock(assert_all_mocked=True):
        resp = await client.post(
            "/api/video/tasks",
            json={
                "mode": "t2v",
                "provider": "mock",
                "model": "mock-fast",
                "prompt": "a paper boat",
                "duration": 4,
                "resolution": "720p",
            },
        )
        assert resp.status_code == 201
        task_id = resp.json()["task_id"]

        started = asyncio.get_event_loop().time()
        status = "queued"
        while status != "completed" and (asyncio.get_event_loop().time() - started) < 15:
            await video_worker.poll_once()
            status_resp = await client.get(f"/api/video/tasks/{task_id}/status")
            status = status_resp.json()["status"]
            if status != "completed":
                await asyncio.sleep(0.5)

    elapsed = asyncio.get_event_loop().time() - started
    assert status == "completed"
    assert elapsed < 15

    final = await client.get(f"/api/video/tasks/{task_id}")
    body = final.json()
    assert body["cost_actual"]["cost_usd"] == 0.0
    assert body["video_url"] == f"/api/video/file/{task_id}/result.mp4"


# --------------------------------------------------------------------------- #
# lectura, listado, cancelacion, borrado
# --------------------------------------------------------------------------- #


async def test_get_task_not_found_404(client):
    resp = await client.get("/api/video/tasks/vid_no_existe")
    assert resp.status_code == 404
    assert resp.json()["detail"]["code"] == "task_not_found"


async def test_get_task_status_not_found_404(client):
    resp = await client.get("/api/video/tasks/vid_no_existe/status")
    assert resp.status_code == 404
    assert resp.json()["detail"]["code"] == "task_not_found"


async def test_list_tasks_orden_descendente_por_created_at(client):
    ids = []
    for i in range(3):
        resp = await client.post(
            "/api/video/tasks",
            json={
                "mode": "t2v", "provider": "mock", "model": "mock-fast",
                "prompt": f"clip {i}", "title": f"clip-{i}",
            },
        )
        ids.append(resp.json()["task_id"])

    listing = await client.get("/api/video/tasks", params={"limit": 10})
    body = listing.json()
    assert body["total"] == 3
    returned_ids = [item["task_id"] for item in body["items"]]
    assert returned_ids == list(reversed(ids))


async def test_list_tasks_filtra_por_status(client):
    await client.post(
        "/api/video/tasks",
        json={"mode": "t2v", "provider": "mock", "model": "mock-fast", "prompt": "a"},
    )
    listing = await client.get("/api/video/tasks", params={"status": "failed"})
    assert listing.json()["total"] == 0


async def test_cancel_task_marca_cancelled(client):
    created = await client.post(
        "/api/video/tasks",
        json={"mode": "t2v", "provider": "mock", "model": "mock-slow", "prompt": "a"},
    )
    task_id = created.json()["task_id"]

    resp = await client.post(f"/api/video/tasks/{task_id}/cancel")
    assert resp.status_code == 200
    assert resp.json()["status"] == "cancelled"


async def test_cancel_task_not_found_404(client):
    resp = await client.post("/api/video/tasks/vid_no_existe/cancel")
    assert resp.status_code == 404


async def test_delete_task_204_and_then_404(client):
    created = await client.post(
        "/api/video/tasks",
        json={"mode": "t2v", "provider": "mock", "model": "mock-fast", "prompt": "a"},
    )
    task_id = created.json()["task_id"]

    resp = await client.delete(f"/api/video/tasks/{task_id}")
    assert resp.status_code == 204

    resp2 = await client.get(f"/api/video/tasks/{task_id}")
    assert resp2.status_code == 404


async def test_budget_endpoint_refleja_las_tasks_creadas(client):
    resp = await client.get("/api/video/budget")
    assert resp.status_code == 200
    body = resp.json()
    assert body["task_count"] == 0
    assert body["budget_usd"] == settings.VIDEO_DAILY_BUDGET_USD


# --------------------------------------------------------------------------- #
# criterio 5: fichero servido con Range y sin path traversal
# --------------------------------------------------------------------------- #


async def test_video_file_range_206_and_200(client, tmp_path):
    task_dir = settings.videos_dir / "vid_range_test"
    task_dir.mkdir(parents=True, exist_ok=True)
    content = b"0123456789" * 200  # 2000 bytes
    (task_dir / "result.mp4").write_bytes(content)

    full = await client.get("/api/video/file/vid_range_test/result.mp4")
    assert full.status_code == 200
    assert full.content == content

    partial = await client.get(
        "/api/video/file/vid_range_test/result.mp4", headers={"Range": "bytes=0-1023"}
    )
    assert partial.status_code == 206
    assert len(partial.content) == 1024
    assert partial.headers["content-range"] == f"bytes 0-1023/{len(content)}"


async def test_video_file_traversal_bloqueado(client):
    resp = await client.get("/api/video/file/..%2F..%2Fpyproject.toml")
    assert resp.status_code in (400, 404)


async def test_video_file_inexistente_404(client):
    resp = await client.get("/api/video/file/vid_no_existe/result.mp4")
    assert resp.status_code == 404


# --------------------------------------------------------------------------- #
# criterio 7: FAL_KEY via GET/PATCH /api/settings, sin reiniciar
# --------------------------------------------------------------------------- #


async def test_get_settings_masks_fal_key(client):
    resp = await client.get("/api/settings")
    assert resp.status_code == 200
    body = resp.json()
    assert "FAL_KEY" in body
    assert body["FAL_KEY"] != settings.FAL_KEY
    assert body["FAL_KEY"].startswith("••••")


async def test_patch_fal_key_surte_efecto_sin_reiniciar_y_lo_usa_fal_adapter(
    client, monkeypatch, tmp_path
):
    import app.routers.settings as settings_router
    from app.config import Settings

    # ENV_PATH real (backend/.env) NUNCA se toca en tests: se redirige a un
    # fichero temporal, y se retira el FAL_KEY del entorno de proceso (puesto
    # por conftest.py) para que _reload_settings() lea el .env temporal en vez
    # del valor de entorno, igual que pasaria en un despliegue real.
    fake_env = tmp_path / ".env"
    fake_env.write_text("", encoding="utf-8")
    monkeypatch.setattr(settings_router, "ENV_PATH", fake_env)
    monkeypatch.setitem(Settings.model_config, "env_file", str(fake_env))
    monkeypatch.delenv("FAL_KEY", raising=False)

    resp = await client.patch("/api/settings", json={"FAL_KEY": "fresh-fal-key-e2e"})
    assert resp.status_code == 200
    assert settings.FAL_KEY == "fresh-fal-key-e2e"
    assert resp.json()["FAL_KEY"].endswith("e2e")
    assert resp.json()["FAL_KEY"] != "fresh-fal-key-e2e"

    spec = VIDEO_MODELS["fal"]["fal-ai/ltx-2.3/text-to-video/fast"]
    with respx.mock:
        route = respx.post("https://queue.fal.run/fal-ai/ltx-2.3/text-to-video/fast").mock(
            return_value=httpx.Response(
                200,
                json={
                    "request_id": "req-1",
                    "status_url": "https://queue.fal.run/x/status",
                    "response_url": "https://queue.fal.run/x",
                },
            )
        )
        adapter = FalAdapter()
        await adapter.submit(
            spec, "prompt",
            {"duration": 6, "resolution": "1080p", "aspect_ratio": "16:9", "audio": True, "fps": None},
        )
        assert route.calls.last.request.headers["Authorization"] == "Key fresh-fal-key-e2e"


# --------------------------------------------------------------------------- #
# criterio 10: las rutas existentes de imagen siguen funcionando
# --------------------------------------------------------------------------- #


async def test_existing_experiment_routes_still_work(client):
    resp = await client.post("/api/experiments", data={"name": "Video F-018 smoke test"})
    assert resp.status_code == 201
    exp = resp.json()

    resp2 = await client.get(f"/api/experiments/{exp['id']}")
    assert resp2.status_code == 200
    assert resp2.json()["name"] == "Video F-018 smoke test"

    resp3 = await client.get("/api/providers")
    assert resp3.status_code == 200
