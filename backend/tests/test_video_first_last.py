"""Tests del flujo first_last end-to-end via la API (F-021, criterios 1-4 y 9
de agent-os/features.json, seccion 4.1 puntos 18-19 de docs/VIDEO_TEAM_PLAN.md).

Mismo patron que test_video_i2v.py: los tests de adaptador
(test_adapter_gemini.py, test_adapter_fal.py, test_adapter_piapi.py) prueban
el payload literal aislado; estos prueban que POST /api/video/tasks con
mode='first_last' resuelve image_id/last_image_id (subidos con
POST /api/video/uploads) y los pasa correctamente a cada provider.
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


def _png_bytes(color: tuple[int, int, int]) -> bytes:
    buf = io.BytesIO()
    Image.new("RGB", (6, 4), color=color).save(buf, format="PNG")
    return buf.getvalue()


async def _upload(client, color: tuple[int, int, int], filename: str) -> tuple[str, bytes]:
    data = _png_bytes(color)
    resp = await client.post(
        "/api/video/uploads", files={"image": (filename, data, "image/png")}
    )
    assert resp.status_code == 201, resp.text
    return resp.json()["image_id"], data


async def _upload_pair(client) -> tuple[str, bytes, str, bytes]:
    first_id, first_bytes = await _upload(client, (255, 0, 0), "first.png")
    last_id, last_bytes = await _upload(client, (0, 0, 255), "last.png")
    return first_id, first_bytes, last_id, last_bytes


# --------------------------------------------------------------------------- #
# validacion de image_id/last_image_id (antes de cualquier red)
# --------------------------------------------------------------------------- #


async def test_first_last_sin_last_image_id_400_missing_image(client):
    first_id, _ = await _upload(client, (255, 0, 0), "first.png")

    resp = await client.post(
        "/api/video/tasks",
        json={
            "mode": "first_last", "provider": "mock", "model": "mock-fast",
            "prompt": "transition", "image_id": first_id,
        },
    )

    assert resp.status_code == 400
    assert resp.json()["detail"]["code"] == "missing_image"


async def test_first_last_sin_image_id_400_missing_image(client):
    last_id, _ = await _upload(client, (0, 0, 255), "last.png")

    resp = await client.post(
        "/api/video/tasks",
        json={
            "mode": "first_last", "provider": "mock", "model": "mock-fast",
            "prompt": "transition", "last_image_id": last_id,
        },
    )

    assert resp.status_code == 400
    assert resp.json()["detail"]["code"] == "missing_image"


async def test_first_last_modelo_sin_soporte_400_unsupported_mode_sin_red(client):
    """Criterio 1: veo-3.1-lite (supports_first_last=false) rechaza antes de red."""
    first_id, _, last_id, _ = await _upload_pair(client)

    with respx.mock(assert_all_mocked=True):
        resp = await client.post(
            "/api/video/tasks",
            json={
                "mode": "first_last", "provider": "gemini",
                "model": "veo-3.1-lite-generate-preview", "prompt": "transition",
                "image_id": first_id, "last_image_id": last_id,
            },
        )

    assert resp.status_code == 400
    assert resp.json()["detail"]["code"] == "unsupported_mode"


# --------------------------------------------------------------------------- #
# criterio 2: gemini fuerza duration=8 y envia config.last_frame
# --------------------------------------------------------------------------- #


async def test_first_last_gemini_fuerza_duracion_8_y_envia_last_frame(client, monkeypatch):
    first_id, first_bytes, last_id, last_bytes = await _upload_pair(client)

    operation = types.GenerateVideosOperation(
        name="models/veo-3.1-fast-generate-preview/operations/first-last-1", done=False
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
            "mode": "first_last", "provider": "gemini",
            "model": "veo-3.1-fast-generate-preview", "prompt": "sunrise to sunset",
            "duration": 4, "resolution": "720p",
            "image_id": first_id, "last_image_id": last_id,
        },
    )

    assert resp.status_code == 201, resp.text
    body = resp.json()
    assert body["params"]["duration"] == 8
    assert any("first_last" in n and "8s" in n for n in body["normalization_notes"])
    assert body["source_image_url"] == f"/api/video/file/uploads/{first_id}.png"
    assert body["last_image_url"] == f"/api/video/file/uploads/{last_id}.png"

    assert len(calls) == 1
    assert calls[0]["config"].duration_seconds == 8
    assert calls[0]["image"].image_bytes == first_bytes
    assert calls[0]["config"].last_frame.image_bytes == last_bytes


# --------------------------------------------------------------------------- #
# criterio 3: fal incluye end_image_url
# --------------------------------------------------------------------------- #


@respx.mock
async def test_first_last_fal_incluye_end_image_url(client, monkeypatch):
    monkeypatch.setattr(settings, "FAL_KEY", "fal-test-key")

    route = respx.post("https://queue.fal.run/fal-ai/ltx-2.3/image-to-video/fast").mock(
        return_value=httpx.Response(
            200,
            json={
                "request_id": "req-first-last",
                "status_url": "https://queue.fal.run/x/status",
                "response_url": "https://queue.fal.run/x",
            },
        )
    )

    first_id, _, last_id, _ = await _upload_pair(client)

    resp = await client.post(
        "/api/video/tasks",
        json={
            "mode": "first_last", "provider": "fal",
            "model": "fal-ai/ltx-2.3/text-to-video/fast", "prompt": "sunrise to sunset",
            "duration": 6, "resolution": "1080p",
            "image_id": first_id, "last_image_id": last_id,
        },
    )

    assert resp.status_code == 201, resp.text
    assert route.called
    sent = json.loads(route.calls.last.request.content)
    assert sent["image_url"].startswith("data:image/png;base64,")
    assert sent["end_image_url"].startswith("data:image/png;base64,")
    assert sent["image_url"] != sent["end_image_url"]


# --------------------------------------------------------------------------- #
# criterio 4: piapi manda mode + 2 image_urls en orden, o 400 sin Cloudinary
# --------------------------------------------------------------------------- #


async def test_first_last_piapi_sin_cloudinary_400_public_url_unavailable(client):
    first_id, _, last_id, _ = await _upload_pair(client)

    with respx.mock(assert_all_mocked=True):
        resp = await client.post(
            "/api/video/tasks",
            json={
                "mode": "first_last", "provider": "piapi", "model": "seedance-2-fast",
                "prompt": "sunrise to sunset", "image_id": first_id, "last_image_id": last_id,
            },
        )

    assert resp.status_code == 400
    detail = resp.json()["detail"]
    assert detail["code"] == "public_url_unavailable"
    assert "cloudinary" in detail["message"].lower()

    listing = await client.get("/api/video/tasks")
    assert listing.json()["total"] == 0


@respx.mock
async def test_first_last_piapi_con_cloudinary_manda_mode_y_2_image_urls_en_orden(
    client, monkeypatch
):
    monkeypatch.setattr(settings, "CLOUDINARY_CLOUD_NAME", "demo-cloud")
    monkeypatch.setattr(settings, "CLOUDINARY_API_KEY", "demo-key")
    monkeypatch.setattr(settings, "CLOUDINARY_API_SECRET", "demo-secret")
    monkeypatch.setattr(settings, "PIAPI_KEY", "test-piapi-key")

    upload_route = respx.post(_CLOUDINARY_UPLOAD_URL)
    upload_route.side_effect = [
        httpx.Response(200, json={"secure_url": "https://res.cloudinary.com/first.png"}),
        httpx.Response(200, json={"secure_url": "https://res.cloudinary.com/last.png"}),
    ]
    piapi_route = respx.post(settings.pyapi_base_url).mock(
        return_value=httpx.Response(200, json={"data": {"task_id": "piapi_task_first_last"}})
    )

    first_id, _, last_id, _ = await _upload_pair(client)

    resp = await client.post(
        "/api/video/tasks",
        json={
            "mode": "first_last", "provider": "piapi", "model": "seedance-2-fast",
            "prompt": "sunrise to sunset", "image_id": first_id, "last_image_id": last_id,
        },
    )

    assert resp.status_code == 201, resp.text

    assert piapi_route.called
    sent = json.loads(piapi_route.calls.last.request.content)
    assert sent["input"]["mode"] == "first_last_frames"
    assert sent["input"]["image_urls"] == [
        "https://res.cloudinary.com/first.png",
        "https://res.cloudinary.com/last.png",
    ]


# --------------------------------------------------------------------------- #
# mock: soporta first_last sin cambios (ya ignora params por completo)
# --------------------------------------------------------------------------- #


async def test_first_last_mock_acepta_ambas_imagenes_sin_red(client):
    first_id, _, last_id, _ = await _upload_pair(client)

    resp = await client.post(
        "/api/video/tasks",
        json={
            "mode": "first_last", "provider": "mock", "model": "mock-fast",
            "prompt": "sunrise to sunset", "image_id": first_id, "last_image_id": last_id,
        },
    )

    assert resp.status_code == 201, resp.text
    body = resp.json()
    assert body["status"] == "queued"
    assert body["source_image_url"] == f"/api/video/file/uploads/{first_id}.png"
    assert body["last_image_url"] == f"/api/video/file/uploads/{last_id}.png"
    assert body["is_mock"] is True
