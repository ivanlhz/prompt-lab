"""Tests del flujo i2v end-to-end via la API (F-020, criterios 1-5 y 9 de
agent-os/features.json, seccion 4.1 puntos 15-17 de docs/VIDEO_TEAM_PLAN.md).

Cubre lo que los tests de adaptador (test_adapter_gemini.py,
test_adapter_fal.py, test_adapter_piapi.py) no pueden: que
POST /api/video/tasks con mode='i2v' resuelve image_id a la ruta subida por
POST /api/video/uploads y la pasa correctamente a cada provider (gemini:
bytes; fal: data URI al endpoint i2v; piapi: URL publica via Cloudinary o
400 accionable sin credenciales).
"""

from __future__ import annotations

import io
import json

import httpx
import respx
from google.genai import types
from PIL import Image

from app.config import settings

_CLOUDINARY_UPLOAD_URL = "https://api.cloudinary.com/v1_1/demo-cloud/image/upload"


def _png_bytes() -> bytes:
    buf = io.BytesIO()
    Image.new("RGB", (6, 4), color=(0, 0, 255)).save(buf, format="PNG")
    return buf.getvalue()


async def _upload_image(client) -> tuple[str, bytes]:
    data = _png_bytes()
    resp = await client.post(
        "/api/video/uploads", files={"image": ("source.png", data, "image/png")}
    )
    assert resp.status_code == 201, resp.text
    return resp.json()["image_id"], data


# --------------------------------------------------------------------------- #
# validacion de mode/image_id (criterio 5: antes de cualquier red)
# --------------------------------------------------------------------------- #


async def test_i2v_sin_image_id_400_missing_image(client):
    resp = await client.post(
        "/api/video/tasks",
        json={"mode": "i2v", "provider": "mock", "model": "mock-fast", "prompt": "a cat"},
    )
    assert resp.status_code == 400
    assert resp.json()["detail"]["code"] == "missing_image"


async def test_i2v_con_image_id_inexistente_400_missing_image(client):
    resp = await client.post(
        "/api/video/tasks",
        json={
            "mode": "i2v", "provider": "mock", "model": "mock-fast", "prompt": "a cat",
            "image_id": "img_does_not_exist",
        },
    )
    assert resp.status_code == 400
    assert resp.json()["detail"]["code"] == "missing_image"


# --------------------------------------------------------------------------- #
# Seguridad: path traversal via image_id (hallazgo del techlead, explotado en
# vivo contra la API viva: image_id='../canario' devolvia 201 y el adaptador
# leia el fichero fuera de uploads/). Los 3 vectores literales.
# --------------------------------------------------------------------------- #


async def test_i2v_image_id_dotdot_slash_400_missing_image_sin_red_ni_fila(client):
    with respx.mock(assert_all_mocked=True):
        resp = await client.post(
            "/api/video/tasks",
            json={
                "mode": "i2v", "provider": "fal", "model": "fal-ai/ltx-2.3/text-to-video/fast",
                "prompt": "a cat", "image_id": "../canario",
            },
        )

    assert resp.status_code == 400
    assert resp.json()["detail"]["code"] == "missing_image"

    listing = await client.get("/api/video/tasks")
    assert listing.json()["total"] == 0


async def test_i2v_image_id_dotdot_dotdot_400_missing_image_sin_red_ni_fila(client):
    with respx.mock(assert_all_mocked=True):
        resp = await client.post(
            "/api/video/tasks",
            json={
                "mode": "i2v", "provider": "fal", "model": "fal-ai/ltx-2.3/text-to-video/fast",
                "prompt": "a cat", "image_id": "../../canario2",
            },
        )

    assert resp.status_code == 400
    assert resp.json()["detail"]["code"] == "missing_image"

    listing = await client.get("/api/video/tasks")
    assert listing.json()["total"] == 0


async def test_i2v_image_id_backslash_400_missing_image_sin_red_ni_fila(client):
    with respx.mock(assert_all_mocked=True):
        resp = await client.post(
            "/api/video/tasks",
            json={
                "mode": "i2v", "provider": "fal", "model": "fal-ai/ltx-2.3/text-to-video/fast",
                "prompt": "a cat", "image_id": "..\\canario",
            },
        )

    assert resp.status_code == 400
    assert resp.json()["detail"]["code"] == "missing_image"

    listing = await client.get("/api/video/tasks")
    assert listing.json()["total"] == 0


async def test_t2v_con_image_id_400_unsupported_mode(client):
    image_id, _ = await _upload_image(client)
    resp = await client.post(
        "/api/video/tasks",
        json={
            "mode": "t2v", "provider": "mock", "model": "mock-fast", "prompt": "a cat",
            "image_id": image_id,
        },
    )
    assert resp.status_code == 400
    assert resp.json()["detail"]["code"] == "unsupported_mode"


async def test_i2v_modelo_sin_soporte_400_unsupported_mode_sin_red(client):
    """Criterio 5: un modelo con supports_i2v=false rechaza i2v antes de red.

    respx.mock(assert_all_mocked=True) sin rutas registradas: cualquier
    intento de llamar a fal.ai haria fallar el test.
    """
    image_id, _ = await _upload_image(client)

    with respx.mock(assert_all_mocked=True):
        resp = await client.post(
            "/api/video/tasks",
            json={
                "mode": "i2v", "provider": "fal", "model": "fal-ai/ltx-2/text-to-video/fast",
                "prompt": "a cat", "image_id": image_id,
            },
        )

    assert resp.status_code == 400
    assert resp.json()["detail"]["code"] == "unsupported_mode"


# --------------------------------------------------------------------------- #
# criterio 2: gemini (bytes) y fal (data URI al endpoint i2v)
# --------------------------------------------------------------------------- #


async def test_i2v_gemini_envia_los_bytes_de_la_imagen_subida(client, monkeypatch):
    image_id, image_bytes = await _upload_image(client)

    operation = types.GenerateVideosOperation(
        name="models/veo-3.1-lite-generate-preview/operations/i2v-1", done=False
    )
    calls: list[dict] = []

    class _FakeModels:
        def generate_videos(self, *, model, prompt, image, config):
            calls.append({"model": model, "prompt": prompt, "image": image, "config": config})
            return operation

    class _FakeClient:
        def __init__(self, *a, **k):
            self.models = _FakeModels()

    monkeypatch.setattr("google.genai.Client", _FakeClient)
    monkeypatch.setattr(settings, "GEMINI_API_KEY", "test-gemini-key")

    resp = await client.post(
        "/api/video/tasks",
        json={
            "mode": "i2v", "provider": "gemini", "model": "veo-3.1-lite-generate-preview",
            "prompt": "animate this", "duration": 4, "resolution": "720p", "image_id": image_id,
        },
    )

    assert resp.status_code == 201, resp.text
    body = resp.json()
    assert body["status"] == "queued"
    assert body["source_image_url"] == f"/api/video/file/uploads/{image_id}.png"

    assert len(calls) == 1
    assert calls[0]["image"].image_bytes == image_bytes
    assert calls[0]["image"].mime_type == "image/png"
    # i2v exige restringir la generacion de personas (ver gemini_veo.py).
    assert calls[0]["config"].person_generation == "allow_adult"


@respx.mock
async def test_i2v_fal_envia_data_uri_al_endpoint_i2v_model_id(client, monkeypatch):
    monkeypatch.setattr(settings, "FAL_KEY", "fal-test-key")

    route = respx.post("https://queue.fal.run/fal-ai/ltx-2.3/image-to-video/fast").mock(
        return_value=httpx.Response(
            200,
            json={
                "request_id": "req-i2v",
                "status_url": "https://queue.fal.run/x/status",
                "response_url": "https://queue.fal.run/x",
            },
        )
    )

    image_id, image_bytes = await _upload_image(client)

    resp = await client.post(
        "/api/video/tasks",
        json={
            "mode": "i2v", "provider": "fal", "model": "fal-ai/ltx-2.3/text-to-video/fast",
            "prompt": "animate this", "duration": 6, "resolution": "1080p", "image_id": image_id,
        },
    )

    assert resp.status_code == 201, resp.text
    assert route.called
    sent = json.loads(route.calls.last.request.content)
    assert sent["image_url"].startswith("data:image/png;base64,")


# --------------------------------------------------------------------------- #
# criterios 3 y 4: piapi manda mode explicito y exige URL publica (Cloudinary)
# --------------------------------------------------------------------------- #


async def test_i2v_piapi_sin_cloudinary_400_public_url_unavailable_sin_llamar_piapi(client):
    image_id, _ = await _upload_image(client)

    with respx.mock(assert_all_mocked=True):
        resp = await client.post(
            "/api/video/tasks",
            json={
                "mode": "i2v", "provider": "piapi", "model": "seedance-2-fast",
                "prompt": "animate this", "image_id": image_id,
            },
        )

    assert resp.status_code == 400
    detail = resp.json()["detail"]
    assert detail["code"] == "public_url_unavailable"
    assert "cloudinary" in detail["message"].lower()

    listing = await client.get("/api/video/tasks")
    assert listing.json()["total"] == 0


@respx.mock
async def test_i2v_piapi_con_cloudinary_sube_la_imagen_y_manda_mode_first_last_frames(
    client, monkeypatch
):
    monkeypatch.setattr(settings, "CLOUDINARY_CLOUD_NAME", "demo-cloud")
    monkeypatch.setattr(settings, "CLOUDINARY_API_KEY", "demo-key")
    monkeypatch.setattr(settings, "CLOUDINARY_API_SECRET", "demo-secret")
    monkeypatch.setattr(settings, "PIAPI_KEY", "test-piapi-key")

    respx.post(_CLOUDINARY_UPLOAD_URL).mock(
        return_value=httpx.Response(
            200, json={"secure_url": "https://res.cloudinary.com/uploaded.png"}
        )
    )
    piapi_route = respx.post(settings.pyapi_base_url).mock(
        return_value=httpx.Response(200, json={"data": {"task_id": "piapi_task_i2v"}})
    )

    image_id, _ = await _upload_image(client)

    resp = await client.post(
        "/api/video/tasks",
        json={
            "mode": "i2v", "provider": "piapi", "model": "seedance-2-fast",
            "prompt": "animate this", "image_id": image_id,
        },
    )

    assert resp.status_code == 201, resp.text
    body = resp.json()
    assert body["status"] == "queued"

    assert piapi_route.called
    sent = json.loads(piapi_route.calls.last.request.content)
    assert sent["input"]["mode"] == "first_last_frames"
    assert sent["input"]["image_urls"] == ["https://res.cloudinary.com/uploaded.png"]


# --------------------------------------------------------------------------- #
# mock: soporta i2v sin quejarse (backend de F-020; el flujo E2E de UI es F-020 criterio 8)
# --------------------------------------------------------------------------- #


async def test_i2v_mock_acepta_la_imagen_sin_red_y_expone_source_image_url(client):
    image_id, _ = await _upload_image(client)

    resp = await client.post(
        "/api/video/tasks",
        json={
            "mode": "i2v", "provider": "mock", "model": "mock-fast",
            "prompt": "animate this", "image_id": image_id,
        },
    )

    assert resp.status_code == 201, resp.text
    body = resp.json()
    assert body["status"] == "queued"
    assert body["source_image_url"] == f"/api/video/file/uploads/{image_id}.png"
    assert body["is_mock"] is True


# --------------------------------------------------------------------------- #
# item 19 de la review del techlead: provider_key_missing tipado, no substring
# --------------------------------------------------------------------------- #


async def test_i2v_fal_sin_fal_key_error_code_provider_key_missing(client, monkeypatch):
    monkeypatch.setattr(settings, "FAL_KEY", "")
    image_id, _ = await _upload_image(client)

    with respx.mock(assert_all_mocked=True):
        resp = await client.post(
            "/api/video/tasks",
            json={
                "mode": "i2v", "provider": "fal", "model": "fal-ai/ltx-2.3/text-to-video/fast",
                "prompt": "animate this", "image_id": image_id,
            },
        )

    assert resp.status_code == 201  # el submit falla, pero la fila SI se crea (failed)
    body = resp.json()
    assert body["status"] == "failed"
    assert body["error_code"] == "provider_key_missing"
    assert "FAL_KEY is not configured" in body["error"]


# --------------------------------------------------------------------------- #
# estimate() en modo i2v: valida supports_i2v sin tocar disco ni red
# --------------------------------------------------------------------------- #


@respx.mock
async def test_estimate_i2v_valida_supports_i2v_sin_red_ni_disco(client):
    resp = await client.post(
        "/api/video/estimate",
        json={
            "mode": "i2v", "provider": "fal", "model": "fal-ai/ltx-2/text-to-video/fast",
            "image_id": "img_never_uploaded",
        },
    )
    assert resp.status_code == 400
    assert resp.json()["detail"]["code"] == "unsupported_mode"


@respx.mock
async def test_estimate_i2v_modelo_compatible_no_exige_imagen_real(client):
    resp = await client.post(
        "/api/video/estimate",
        json={
            "mode": "i2v", "provider": "gemini", "model": "veo-3.1-lite-generate-preview",
            "image_id": "img_never_uploaded",
        },
    )
    assert resp.status_code == 200
