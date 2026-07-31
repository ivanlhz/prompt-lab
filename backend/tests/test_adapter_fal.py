"""Tests de app.video.adapters.fal: cola REST de fal.ai mockeada con respx.

Portado de image-mcp/tests/test_adapter_fal.py: imports adaptados a
app.video, y el VideoTask dataclass sustituido por un SimpleNamespace minimo
(task_id, native, params, prompt).

Ningun test hace red real: httpx queda interceptado por respx en las tres
llamadas (submit, status, result) y tambien en la descarga del video, que usa
el mismo cliente httpx a traves de `download_to`.
"""

from __future__ import annotations

import base64
import json
from pathlib import Path
from types import SimpleNamespace

import httpx
import pytest
import respx

from app.config import settings
from app.video.adapters.fal import FalAdapter, _local_image_to_data_uri
from app.video.providers import VIDEO_MODELS

LTX_23_FAST = VIDEO_MODELS["fal"]["fal-ai/ltx-2.3/text-to-video/fast"]

_T2V_PARAMS = {
    "duration": 6,
    "resolution": "1080p",
    "aspect_ratio": "16:9",
    "audio": True,
    "fps": None,
    "image_url": None,
}


@pytest.fixture(autouse=True)
def _fal_key(monkeypatch):
    """Configura una FAL_KEY de pega: nunca se usa contra la red real."""
    monkeypatch.setattr(settings, "FAL_KEY", "fal-test-key")


def _make_task(native: dict, params: dict | None = None):
    return SimpleNamespace(
        task_id="vid_20260731-160000_abc123",
        provider="fal",
        model="fal-ai/ltx-2.3/text-to-video/fast",
        prompt="a cat riding a bicycle",
        params=params or dict(_T2V_PARAMS),
        native=native,
    )


# --------------------------------------------------------------------------- #
# submit
# --------------------------------------------------------------------------- #


@respx.mock
async def test_submit_t2v_llama_al_endpoint_del_model_id_y_manda_el_body_esperado():
    route = respx.post("https://queue.fal.run/fal-ai/ltx-2.3/text-to-video/fast").mock(
        return_value=httpx.Response(
            200,
            json={
                "request_id": "req-t2v-1",
                "status_url": "https://queue.fal.run/fal-ai/ltx-2.3/requests/req-t2v-1/status",
                "response_url": "https://queue.fal.run/fal-ai/ltx-2.3/requests/req-t2v-1",
            },
        )
    )

    adapter = FalAdapter()
    result = await adapter.submit(LTX_23_FAST, "a cat riding a bicycle", dict(_T2V_PARAMS))

    assert route.called
    request = route.calls.last.request
    assert request.headers["Authorization"] == "Key fal-test-key"
    sent = json.loads(request.content)
    assert sent == {
        "prompt": "a cat riding a bicycle",
        "duration": 6,
        "resolution": "1080p",
        "aspect_ratio": "16:9",
        "generate_audio": True,
    }
    assert result.native == {
        "request_id": "req-t2v-1",
        "status_url": "https://queue.fal.run/fal-ai/ltx-2.3/requests/req-t2v-1/status",
        "response_url": "https://queue.fal.run/fal-ai/ltx-2.3/requests/req-t2v-1",
    }


@respx.mock
async def test_submit_i2v_usa_el_endpoint_distinto_de_i2v_model_id():
    route_t2v = respx.post("https://queue.fal.run/fal-ai/ltx-2.3/text-to-video/fast")
    route_i2v = respx.post("https://queue.fal.run/fal-ai/ltx-2.3/image-to-video/fast").mock(
        return_value=httpx.Response(
            200,
            json={
                "request_id": "req-i2v-1",
                "status_url": "https://queue.fal.run/fal-ai/ltx-2.3/requests/req-i2v-1/status",
                "response_url": "https://queue.fal.run/fal-ai/ltx-2.3/requests/req-i2v-1",
            },
        )
    )

    params = dict(_T2V_PARAMS)
    params["image_url"] = "https://example.com/source.png"

    adapter = FalAdapter()
    await adapter.submit(LTX_23_FAST, "a cat riding a bicycle", params)

    assert not route_t2v.called
    assert route_i2v.called
    sent = json.loads(route_i2v.calls.last.request.content)
    assert sent["image_url"] == "https://example.com/source.png"


@respx.mock
async def test_submit_first_last_incluye_end_image_url_en_el_endpoint_i2v():
    """F-021 criterio 3: end_image_url junto a image_url, contra el endpoint i2v."""
    route_i2v = respx.post("https://queue.fal.run/fal-ai/ltx-2.3/image-to-video/fast").mock(
        return_value=httpx.Response(
            200,
            json={
                "request_id": "req-first-last-1",
                "status_url": "https://queue.fal.run/fal-ai/ltx-2.3/requests/req-first-last-1/status",
                "response_url": "https://queue.fal.run/fal-ai/ltx-2.3/requests/req-first-last-1",
            },
        )
    )

    params = dict(_T2V_PARAMS)
    params["image_url"] = "https://example.com/first.png"
    params["last_image_url"] = "https://example.com/last.png"

    adapter = FalAdapter()
    await adapter.submit(LTX_23_FAST, "a cat riding a bicycle", params)

    assert route_i2v.called
    sent = json.loads(route_i2v.calls.last.request.content)
    assert sent["image_url"] == "https://example.com/first.png"
    assert sent["end_image_url"] == "https://example.com/last.png"


@respx.mock
async def test_submit_first_last_con_rutas_locales_convierte_ambas_a_data_uri(tmp_path):
    first_path = tmp_path / "first.png"
    first_path.write_bytes(b"\x89PNG\r\n\x1a\nfirst-frame")
    last_path = tmp_path / "last.png"
    last_path.write_bytes(b"\x89PNG\r\n\x1a\nlast-frame")

    route_i2v = respx.post("https://queue.fal.run/fal-ai/ltx-2.3/image-to-video/fast").mock(
        return_value=httpx.Response(
            200,
            json={
                "request_id": "req-first-last-local",
                "status_url": "https://queue.fal.run/x/status",
                "response_url": "https://queue.fal.run/x",
            },
        )
    )

    params = dict(_T2V_PARAMS)
    params["image_url"] = str(first_path)
    params["last_image_url"] = str(last_path)

    adapter = FalAdapter()
    await adapter.submit(LTX_23_FAST, "a cat riding a bicycle", params)

    assert route_i2v.called
    sent = json.loads(route_i2v.calls.last.request.content)
    assert sent["image_url"].startswith("data:image/png;base64,")
    assert sent["end_image_url"].startswith("data:image/png;base64,")
    assert sent["image_url"] != sent["end_image_url"]


@respx.mock
async def test_submit_sin_last_image_url_no_incluye_end_image_url():
    route = respx.post("https://queue.fal.run/fal-ai/ltx-2.3/text-to-video/fast").mock(
        return_value=httpx.Response(
            200,
            json={
                "request_id": "req-no-last",
                "status_url": "https://queue.fal.run/x/status",
                "response_url": "https://queue.fal.run/x",
            },
        )
    )

    adapter = FalAdapter()
    await adapter.submit(LTX_23_FAST, "a cat riding a bicycle", dict(_T2V_PARAMS))

    sent = json.loads(route.calls.last.request.content)
    assert "end_image_url" not in sent


@respx.mock
async def test_submit_incluye_fps_solo_si_no_es_none():
    route = respx.post("https://queue.fal.run/fal-ai/ltx-2.3/text-to-video/fast").mock(
        return_value=httpx.Response(
            200,
            json={
                "request_id": "req-fps-1",
                "status_url": "https://queue.fal.run/fal-ai/ltx-2.3/requests/req-fps-1/status",
                "response_url": "https://queue.fal.run/fal-ai/ltx-2.3/requests/req-fps-1",
            },
        )
    )

    params = dict(_T2V_PARAMS)
    params["fps"] = 25

    adapter = FalAdapter()
    await adapter.submit(LTX_23_FAST, "a cat riding a bicycle", params)

    sent = json.loads(route.calls.last.request.content)
    assert sent["fps"] == 25


@respx.mock
async def test_submit_reconstruye_urls_solo_si_faltan_en_la_respuesta():
    respx.post("https://queue.fal.run/fal-ai/ltx-2.3/text-to-video/fast").mock(
        return_value=httpx.Response(200, json={"request_id": "req-sin-urls"})
    )

    adapter = FalAdapter()
    result = await adapter.submit(LTX_23_FAST, "a cat riding a bicycle", dict(_T2V_PARAMS))

    assert result.native["status_url"] == (
        "https://queue.fal.run/fal-ai/ltx-2.3/requests/req-sin-urls/status"
    )
    assert result.native["response_url"] == (
        "https://queue.fal.run/fal-ai/ltx-2.3/requests/req-sin-urls"
    )
    assert "status_url_reconstructed" in result.raw
    assert "response_url_reconstructed" in result.raw


# --------------------------------------------------------------------------- #
# status
# --------------------------------------------------------------------------- #


@respx.mock
async def test_status_usa_el_status_url_guardado_no_uno_reconstruido():
    # El status_url devuelto por el submit real no coincide con la reconstruccion
    # "de las dos primeras partes del id"; el adapter debe usar el guardado tal cual.
    peculiar_status_url = "https://queue.fal.run/fal-ai/ltx-2.3/text-to-video/fast/requests/req-1/status"
    route = respx.get(peculiar_status_url).mock(
        return_value=httpx.Response(200, json={"status": "IN_QUEUE"})
    )

    task = _make_task(
        native={
            "request_id": "req-1",
            "status_url": peculiar_status_url,
            "response_url": "https://queue.fal.run/fal-ai/ltx-2.3/text-to-video/fast/requests/req-1",
        }
    )

    adapter = FalAdapter()
    result = await adapter.status(task)

    assert route.called
    assert result.state == "queued"


@pytest.mark.parametrize(
    "raw_status,expected_state",
    [
        ("IN_QUEUE", "queued"),
        ("IN_PROGRESS", "running"),
        ("COMPLETED", "completed"),
    ],
)
@respx.mock
async def test_status_mapea_los_tres_estados_nativos(raw_status, expected_state):
    status_url = "https://queue.fal.run/fal-ai/ltx-2.3/requests/req-2/status"
    respx.get(status_url).mock(return_value=httpx.Response(200, json={"status": raw_status}))

    task = _make_task(
        native={
            "request_id": "req-2",
            "status_url": status_url,
            "response_url": "https://queue.fal.run/fal-ai/ltx-2.3/requests/req-2",
        }
    )

    adapter = FalAdapter()
    result = await adapter.status(task)

    assert result.state == expected_state


@respx.mock
async def test_status_404_es_expired():
    status_url = "https://queue.fal.run/fal-ai/ltx-2.3/requests/req-3/status"
    respx.get(status_url).mock(return_value=httpx.Response(404, text="not found"))

    task = _make_task(
        native={
            "request_id": "req-3",
            "status_url": status_url,
            "response_url": "https://queue.fal.run/fal-ai/ltx-2.3/requests/req-3",
        }
    )

    adapter = FalAdapter()
    result = await adapter.status(task)

    assert result.state == "expired"


@respx.mock
async def test_status_otro_4xx_es_failed():
    status_url = "https://queue.fal.run/fal-ai/ltx-2.3/requests/req-4/status"
    respx.get(status_url).mock(return_value=httpx.Response(400, text="bad request"))

    task = _make_task(
        native={
            "request_id": "req-4",
            "status_url": status_url,
            "response_url": "https://queue.fal.run/fal-ai/ltx-2.3/requests/req-4",
        }
    )

    adapter = FalAdapter()
    result = await adapter.status(task)

    assert result.state == "failed"
    assert result.error is not None


# --------------------------------------------------------------------------- #
# result
# --------------------------------------------------------------------------- #


@respx.mock
async def test_result_parsea_video_url_y_descarga(tmp_path):
    response_url = "https://queue.fal.run/fal-ai/ltx-2.3/requests/req-5"
    video_url = "https://v3.fal.media/files/output-5.mp4"

    respx.get(response_url).mock(
        return_value=httpx.Response(
            200,
            json={"video": {"url": video_url, "file_name": "output-5.mp4", "duration": 6}},
        )
    )
    respx.get(video_url).mock(
        return_value=httpx.Response(
            200,
            headers={"content-type": "video/mp4"},
            content=b"contenido-mp4-de-prueba",
        )
    )

    task = _make_task(
        native={
            "request_id": "req-5",
            "status_url": "https://queue.fal.run/fal-ai/ltx-2.3/requests/req-5/status",
            "response_url": response_url,
        }
    )

    adapter = FalAdapter()
    payload = await adapter.result(task, tmp_path)

    assert payload.video_url == video_url
    assert payload.cost_actual is None
    assert payload.video_path == tmp_path / f"{task.task_id}.mp4"
    assert payload.video_path.read_bytes() == b"contenido-mp4-de-prueba"


@respx.mock
async def test_result_sin_video_url_lanza_error():
    response_url = "https://queue.fal.run/fal-ai/ltx-2.3/requests/req-6"
    respx.get(response_url).mock(return_value=httpx.Response(200, json={"video": {}}))

    task = _make_task(
        native={
            "request_id": "req-6",
            "status_url": "https://queue.fal.run/fal-ai/ltx-2.3/requests/req-6/status",
            "response_url": response_url,
        }
    )

    adapter = FalAdapter()
    with pytest.raises(RuntimeError):
        await adapter.result(task, Path("."))


# --------------------------------------------------------------------------- #
# conversion de ruta local a data URI
# --------------------------------------------------------------------------- #


def test_local_image_to_data_uri_codifica_en_base64(tmp_path):
    image_path = tmp_path / "reference.png"
    raw_bytes = b"\x89PNG\r\n\x1a\ncontenido-de-prueba"
    image_path.write_bytes(raw_bytes)

    data_uri = _local_image_to_data_uri(str(image_path))

    assert data_uri.startswith("data:image/png;base64,")
    encoded = data_uri.split(",", 1)[1]
    assert base64.b64decode(encoded) == raw_bytes


def test_local_image_to_data_uri_rechaza_ficheros_grandes(tmp_path):
    image_path = tmp_path / "big.png"
    image_path.write_bytes(b"0" * (10 * 1024 * 1024 + 1))

    with pytest.raises(RuntimeError, match="10 MB"):
        _local_image_to_data_uri(str(image_path))


def test_local_image_to_data_uri_fichero_inexistente(tmp_path):
    with pytest.raises(RuntimeError):
        _local_image_to_data_uri(str(tmp_path / "no-existe.png"))


@respx.mock
async def test_submit_i2v_con_ruta_local_convierte_a_data_uri(tmp_path):
    image_path = tmp_path / "source.png"
    image_path.write_bytes(b"\x89PNG\r\n\x1a\nimagen-local")

    route_i2v = respx.post("https://queue.fal.run/fal-ai/ltx-2.3/image-to-video/fast").mock(
        return_value=httpx.Response(
            200,
            json={
                "request_id": "req-i2v-local",
                "status_url": "https://queue.fal.run/fal-ai/ltx-2.3/requests/req-i2v-local/status",
                "response_url": "https://queue.fal.run/fal-ai/ltx-2.3/requests/req-i2v-local",
            },
        )
    )

    params = dict(_T2V_PARAMS)
    params["image_url"] = str(image_path)

    adapter = FalAdapter()
    await adapter.submit(LTX_23_FAST, "a cat riding a bicycle", params)

    assert route_i2v.called
    sent = json.loads(route_i2v.calls.last.request.content)
    assert sent["image_url"].startswith("data:image/png;base64,")


# --------------------------------------------------------------------------- #
# estimate_cost
# --------------------------------------------------------------------------- #


def test_estimate_cost_delega_en_estimate_video_cost():
    adapter = FalAdapter()
    result = adapter.estimate_cost(
        "fal-ai/ltx-2.3/text-to-video/fast", duration=6, resolution="1080p", audio=True
    )

    assert result["cost_usd"] == 0.36
    assert result["is_estimate"] is True
