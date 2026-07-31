"""Tests de app.video.adapters.piapi: submit, status, result y coste real.

Portado de image-mcp/tests/test_adapter_piapi.py: imports adaptados a
app.video, y PIAPI_KEY/PIAPI_BASE_URL monkeypatcheados via settings (el
adaptador usa las propiedades settings.pyapi_api_key / settings.pyapi_base_url,
que caen de vuelta a PIAPI_KEY/PIAPI_BASE_URL si PYAPI_API_KEY/PYAPI_BASE_URL
estan vacias).

Todo por respx (sin red real, sin claves reales).
"""

from __future__ import annotations

import json
from types import SimpleNamespace

import httpx
import pytest
import respx

from app.config import settings
from app.video.adapters.piapi import PiapiAdapter
from app.video.providers import VIDEO_MODELS

BASE_URL = "https://fake-piapi.test/api/v1/task"
SEEDANCE_FAST = VIDEO_MODELS["piapi"]["seedance-2-fast"]


@pytest.fixture(autouse=True)
def _piapi_config(monkeypatch):
    """Fija clave y base URL de PiAPI a valores de prueba para todos los tests."""
    monkeypatch.setattr(settings, "PIAPI_KEY", "test-key-123")
    monkeypatch.setattr(settings, "PYAPI_API_KEY", "")
    monkeypatch.setattr(settings, "PIAPI_BASE_URL", BASE_URL)
    monkeypatch.setattr(settings, "PYAPI_BASE_URL", "")


def _make_params(**overrides) -> dict:
    params = {
        "duration": 5,
        "resolution": "480p",
        "aspect_ratio": "16:9",
        "audio": True,
        "fps": None,
        "image_url": None,
    }
    params.update(overrides)
    return params


def _make_task(task_id: str = "vid_20260731-120000_aaaaaa", **overrides):
    fields = dict(
        task_id=task_id,
        provider="piapi",
        model="seedance-2-fast",
        prompt="a dragon flying over mountains",
        params=_make_params(),
        native={"task_id": "piapi_task_999"},
    )
    fields.update(overrides)
    return SimpleNamespace(**fields)


# --------------------------------------------------------------------------- #
# submit
# --------------------------------------------------------------------------- #


@respx.mock
async def test_submit_envia_body_exacto_y_parsea_task_id():
    route = respx.post(BASE_URL).mock(
        return_value=httpx.Response(200, json={"data": {"task_id": "piapi_task_999"}})
    )

    adapter = PiapiAdapter()
    result = await adapter.submit(
        SEEDANCE_FAST, "a dragon flying over mountains", _make_params()
    )

    assert result.native == {"task_id": "piapi_task_999"}
    assert route.called

    request = route.calls.last.request
    assert request.headers["x-api-key"] == "test-key-123"
    body = json.loads(request.content)
    assert body == {
        "model": "seedance",
        "task_type": "seedance-2-fast",
        "input": {
            "prompt": "a dragon flying over mountains",
            "duration": 5,
            "resolution": "480p",
            "aspect_ratio": "16:9",
            "audio": True,
            "mode": "text_to_video",
        },
    }
    # Sin webhook: el backend no expone un endpoint publico al que PiAPI llame.
    assert "config" not in body
    assert "webhook_config" not in body


@respx.mock
async def test_submit_i2v_incluye_mode_first_last_frames_y_1_image_url():
    """F-020, seccion 4.1 punto 17 (arreglo critico): Seedance 2 no tiene modo
    'image_to_video'; i2v con 1 imagen se envia como mode='first_last_frames'
    con image_urls de 1 elemento. Verificado sobre el JSON literal enviado."""
    respx.post(BASE_URL).mock(
        return_value=httpx.Response(200, json={"data": {"task_id": "piapi_task_999"}})
    )

    adapter = PiapiAdapter()
    params = _make_params(image_url="https://example.com/ref.png")
    await adapter.submit(SEEDANCE_FAST, "prompt", params)

    request = respx.calls.last.request
    body = json.loads(request.content)
    assert body["input"]["mode"] == "first_last_frames"
    assert body["input"]["image_urls"] == ["https://example.com/ref.png"]


@respx.mock
async def test_submit_first_last_incluye_mode_y_2_image_urls_en_orden():
    """F-021 criterio 4: mode='first_last_frames' con image_urls de EXACTAMENTE
    2 elementos, en orden [primera, ultima]. Verificado sobre el JSON literal."""
    respx.post(BASE_URL).mock(
        return_value=httpx.Response(200, json={"data": {"task_id": "piapi_task_999"}})
    )

    adapter = PiapiAdapter()
    params = _make_params(
        image_url="https://example.com/first.png",
        last_image_url="https://example.com/last.png",
    )
    await adapter.submit(SEEDANCE_FAST, "prompt", params)

    body = json.loads(respx.calls.last.request.content)
    assert body["input"]["mode"] == "first_last_frames"
    assert body["input"]["image_urls"] == [
        "https://example.com/first.png",
        "https://example.com/last.png",
    ]
    assert len(body["input"]["image_urls"]) == 2


@respx.mock
async def test_submit_first_last_ruta_local_en_last_image_url_se_rechaza():
    adapter = PiapiAdapter()
    params = _make_params(
        image_url="https://example.com/first.png",
        last_image_url="C:/tmp/last.png",
    )

    with pytest.raises(RuntimeError) as exc_info:
        await adapter.submit(SEEDANCE_FAST, "prompt", params)

    assert "public" in str(exc_info.value).lower()


@respx.mock
async def test_submit_ruta_local_se_rechaza_sin_llamar_a_la_api():
    # Sin registrar ninguna ruta respx: si el adaptador llegase a llamar a la
    # API, respx lanzaria un error de "no mocked route" y el test fallaria.
    adapter = PiapiAdapter()
    params = _make_params(image_url="C:/tmp/foto.png")

    with pytest.raises(RuntimeError) as exc_info:
        await adapter.submit(SEEDANCE_FAST, "prompt", params)

    message = str(exc_info.value)
    assert "public" in message.lower()
    assert "gemini" in message.lower() or "fal" in message.lower()


@respx.mock
async def test_submit_mensaje_especifico_si_piapi_rechaza_la_url_de_imagen():
    respx.post(BASE_URL).mock(
        return_value=httpx.Response(
            400,
            json={"data": {"logs": ["input.image_urls[0]: invalid image url"]}},
        )
    )

    adapter = PiapiAdapter()
    params = _make_params(image_url="https://example.com/no-existe.png")

    with pytest.raises(RuntimeError) as exc_info:
        await adapter.submit(SEEDANCE_FAST, "prompt", params)

    assert "URL" in str(exc_info.value)
    assert "public" in str(exc_info.value).lower()


# --------------------------------------------------------------------------- #
# status
# --------------------------------------------------------------------------- #


@respx.mock
async def test_status_pending_mapea_a_queued():
    respx.get(f"{BASE_URL}/piapi_task_999").mock(
        return_value=httpx.Response(200, json={"data": {"status": "pending"}})
    )

    adapter = PiapiAdapter()
    result = await adapter.status(_make_task())

    assert result.state == "queued"
    assert result.error is None


@respx.mock
async def test_status_processing_mapea_a_running():
    respx.get(f"{BASE_URL}/piapi_task_999").mock(
        return_value=httpx.Response(200, json={"data": {"status": "processing"}})
    )

    adapter = PiapiAdapter()
    result = await adapter.status(_make_task())

    assert result.state == "running"


@respx.mock
async def test_status_desconocido_mapea_a_running_y_conserva_el_literal_en_raw():
    respx.get(f"{BASE_URL}/piapi_task_999").mock(
        return_value=httpx.Response(200, json={"data": {"status": "queued_weird"}})
    )

    adapter = PiapiAdapter()
    result = await adapter.status(_make_task())

    assert result.state == "running"
    assert result.raw["data"]["status"] == "queued_weird"


@respx.mock
async def test_status_failed_devuelve_mensaje_del_provider():
    respx.get(f"{BASE_URL}/piapi_task_999").mock(
        return_value=httpx.Response(
            200,
            json={"data": {"status": "failed", "error": {"message": "contenido bloqueado"}}},
        )
    )

    adapter = PiapiAdapter()
    result = await adapter.status(_make_task())

    assert result.state == "failed"
    assert result.error == "contenido bloqueado"


# --------------------------------------------------------------------------- #
# result: output.video y conversion de puntos a USD
# --------------------------------------------------------------------------- #


@respx.mock
async def test_result_completado_descarga_video_y_convierte_puntos_a_usd(tmp_path):
    video_url = "https://cdn.piapi.test/videos/piapi_task_999.mp4"
    respx.get(f"{BASE_URL}/piapi_task_999").mock(
        return_value=httpx.Response(
            200,
            json={
                "data": {
                    "status": "completed",
                    "output": {"video": video_url},
                    "meta": {"usage": {"consume": 6_400_000}},
                }
            },
        )
    )
    respx.get(video_url).mock(
        return_value=httpx.Response(
            200,
            headers={"content-type": "video/mp4"},
            content=b"contenido-de-video-falso",
        )
    )

    adapter = PiapiAdapter()
    task = _make_task()
    result = await adapter.result(task, tmp_path)

    assert result.video_url == video_url
    assert result.video_path is not None
    assert result.video_path.exists()
    assert result.video_path.read_bytes() == b"contenido-de-video-falso"
    assert result.video_path.parent == tmp_path

    # 6_400_000 puntos de un clip de 8s -> $0.64 (piapi_points_per_usd = 10_000_000).
    assert result.cost_actual == {
        "cost_usd": 0.64,
        "is_estimate": False,
        "source": "piapi.meta.usage.consume",
        "points": 6_400_000,
    }


@respx.mock
async def test_result_sin_meta_usage_deja_cost_actual_en_none(tmp_path):
    video_url = "https://cdn.piapi.test/videos/piapi_task_999.mp4"
    respx.get(f"{BASE_URL}/piapi_task_999").mock(
        return_value=httpx.Response(
            200,
            json={"data": {"status": "completed", "output": {"video": video_url}}},
        )
    )
    respx.get(video_url).mock(
        return_value=httpx.Response(200, content=b"x")
    )

    adapter = PiapiAdapter()
    result = await adapter.result(_make_task(), tmp_path)

    assert result.cost_actual is None


@respx.mock
async def test_result_sin_output_video_lanza_error(tmp_path):
    respx.get(f"{BASE_URL}/piapi_task_999").mock(
        return_value=httpx.Response(200, json={"data": {"status": "completed", "output": {}}})
    )

    adapter = PiapiAdapter()
    with pytest.raises(RuntimeError):
        await adapter.result(_make_task(), tmp_path)


# --------------------------------------------------------------------------- #
# estimate_cost
# --------------------------------------------------------------------------- #


def test_estimate_cost_delega_en_estimate_video_cost():
    adapter = PiapiAdapter()
    result = adapter.estimate_cost("seedance-2-fast", duration=5, resolution="480p", audio=True)

    assert result["cost_usd"] == 0.40
    assert result["is_estimate"] is True
