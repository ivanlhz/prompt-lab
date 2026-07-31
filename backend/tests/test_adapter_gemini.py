"""Tests de GeminiVeoAdapter: submit, status (SDK y fallback REST) y result.

Portado de image-mcp/tests/test_adapter_gemini.py: imports adaptados a
app.video, y el VideoTask dataclass de filesystem sustituido por un
SimpleNamespace con los atributos que el adaptador realmente usa (seccion 4.1
punto 2 de docs/VIDEO_TEAM_PLAN.md: task_id, native, params, prompt, poll_count).

Sin red real. El cliente `google.genai.Client` se sustituye por un doble de
prueba via monkeypatch (submit, status por SDK, error de operacion); respx
solo cubre las llamadas REST explicitas: el fallback de status cuando el SDK
lanza excepcion, y la descarga final via REST.
"""

from __future__ import annotations

from types import SimpleNamespace

import httpx
import pytest
import respx
from google.genai import types

from app.config import settings
from app.video.adapters.gemini_veo import GeminiVeoAdapter
from app.video.pricing import estimate_video_cost
from app.video.providers import VIDEO_MODELS

SPEC = VIDEO_MODELS["gemini"]["veo-3.1-lite-generate-preview"]
OPERATION_NAME = "models/veo-3.1-lite-generate-preview/operations/abc123"
REST_BASE_URL = "https://generativelanguage.googleapis.com"


@pytest.fixture(autouse=True)
def _gemini_config(monkeypatch):
    monkeypatch.setattr(settings, "GEMINI_API_KEY", "test-gemini-key")
    monkeypatch.setattr(settings, "GEMINI_API_BASE_URL", "")


def _make_task(native: dict | None = None, poll_count: int = 0):
    return SimpleNamespace(
        task_id="vid_20260731-120000_abcdef",
        provider="gemini",
        model=SPEC.model_id,
        prompt="a cat riding a bicycle",
        params={
            "duration": 4,
            "resolution": "720p",
            "aspect_ratio": "16:9",
            "audio": True,
            "fps": None,
            "image_url": None,
        },
        native=native if native is not None else {"operation_name": OPERATION_NAME},
        poll_count=poll_count,
    )


class _FakeModels:
    def __init__(self, operation):
        self.operation = operation
        self.calls: list[dict] = []

    def generate_videos(self, *, model, prompt, image, config):
        self.calls.append({"model": model, "prompt": prompt, "image": image, "config": config})
        return self.operation


class _FakeOperations:
    def __init__(self, operation=None, error: Exception | None = None):
        self.operation = operation
        self.error = error
        self.calls: list[str] = []

    def get(self, operation, *, config=None):
        self.calls.append(operation.name)
        if self.error is not None:
            raise self.error
        return self.operation


class _FakeFiles:
    def __init__(self, video_bytes: bytes = b"FAKE-MP4-BYTES"):
        self.video_bytes = video_bytes
        self.downloaded: list = []

    def download(self, *, file, config=None):
        self.downloaded.append(file)
        file.video_bytes = self.video_bytes
        return self.video_bytes


class _FakeGenaiClient:
    def __init__(self, operation=None, operations_error: Exception | None = None):
        self.models = _FakeModels(operation)
        self.operations = _FakeOperations(operation, error=operations_error)
        self.files = _FakeFiles()


def _install_fake_client(monkeypatch, operation=None, operations_error=None) -> _FakeGenaiClient:
    fake_client = _FakeGenaiClient(operation=operation, operations_error=operations_error)
    monkeypatch.setattr("google.genai.Client", lambda *args, **kwargs: fake_client)
    return fake_client


# --------------------------------------------------------------------------- #
# submit
# --------------------------------------------------------------------------- #


async def test_submit_sin_imagen_usa_person_generation_allow_all(monkeypatch):
    operation = types.GenerateVideosOperation(name=OPERATION_NAME, done=False)
    fake_client = _install_fake_client(monkeypatch, operation=operation)

    adapter = GeminiVeoAdapter()
    params = {
        "duration": 4,
        "resolution": "720p",
        "aspect_ratio": "16:9",
        "audio": True,
        "fps": None,
        "image_url": None,
    }

    result = await adapter.submit(SPEC, "a cat riding a bicycle", params)

    assert result.native == {"operation_name": OPERATION_NAME}
    call = fake_client.models.calls[0]
    assert call["model"] == SPEC.model_id
    assert call["prompt"] == "a cat riding a bicycle"
    assert call["image"] is None
    assert call["config"].person_generation == "allow_all"
    assert call["config"].duration_seconds == 4
    assert call["config"].resolution == "720p"
    assert call["config"].aspect_ratio == "16:9"


async def test_submit_con_imagen_local_usa_person_generation_allow_adult(monkeypatch, tmp_path):
    image_path = tmp_path / "ref.png"
    image_path.write_bytes(b"\x89PNG\r\n\x1a\nfake-png-bytes")

    operation = types.GenerateVideosOperation(name=OPERATION_NAME, done=False)
    fake_client = _install_fake_client(monkeypatch, operation=operation)

    adapter = GeminiVeoAdapter()
    params = {
        "duration": 4,
        "resolution": "720p",
        "aspect_ratio": "16:9",
        "audio": True,
        "fps": None,
        "image_url": str(image_path),
    }

    await adapter.submit(SPEC, "a cat riding a bicycle", params)

    call = fake_client.models.calls[0]
    assert call["config"].person_generation == "allow_adult"
    assert call["image"].image_bytes == image_path.read_bytes()
    assert call["image"].mime_type == "image/png"


async def test_submit_first_last_incluye_last_frame_en_config(monkeypatch, tmp_path):
    """F-021 criterio 2: config.last_frame construido con la imagen final."""
    first_path = tmp_path / "first.png"
    first_path.write_bytes(b"\x89PNG\r\n\x1a\nfirst-frame-bytes")
    last_path = tmp_path / "last.png"
    last_path.write_bytes(b"\x89PNG\r\n\x1a\nlast-frame-bytes")

    operation = types.GenerateVideosOperation(name=OPERATION_NAME, done=False)
    fake_client = _install_fake_client(monkeypatch, operation=operation)

    adapter = GeminiVeoAdapter()
    params = {
        "duration": 8,
        "resolution": "720p",
        "aspect_ratio": "16:9",
        "audio": True,
        "fps": None,
        "image_url": str(first_path),
        "last_image_url": str(last_path),
    }

    await adapter.submit(SPEC, "a cat riding a bicycle", params)

    call = fake_client.models.calls[0]
    assert call["image"].image_bytes == first_path.read_bytes()
    assert call["config"].last_frame.image_bytes == last_path.read_bytes()
    assert call["config"].last_frame.mime_type == "image/png"
    assert call["config"].person_generation == "allow_adult"


async def test_submit_sin_last_image_url_no_incluye_last_frame(monkeypatch):
    operation = types.GenerateVideosOperation(name=OPERATION_NAME, done=False)
    fake_client = _install_fake_client(monkeypatch, operation=operation)

    adapter = GeminiVeoAdapter()
    params = {
        "duration": 4,
        "resolution": "720p",
        "aspect_ratio": "16:9",
        "audio": True,
        "fps": None,
        "image_url": None,
    }

    await adapter.submit(SPEC, "prompt", params)

    call = fake_client.models.calls[0]
    assert call["config"].last_frame is None


async def test_submit_sin_api_key_lanza_runtimeerror(monkeypatch):
    monkeypatch.setattr(settings, "GEMINI_API_KEY", "")
    adapter = GeminiVeoAdapter()
    params = {
        "duration": 4,
        "resolution": "720p",
        "aspect_ratio": "16:9",
        "audio": True,
        "fps": None,
        "image_url": None,
    }

    with pytest.raises(RuntimeError):
        await adapter.submit(SPEC, "prompt", params)


# --------------------------------------------------------------------------- #
# status: en curso y completado por SDK
# --------------------------------------------------------------------------- #


async def test_status_en_curso_via_sdk_primer_poll_es_queued(monkeypatch):
    operation = types.GenerateVideosOperation(name=OPERATION_NAME, done=False)
    _install_fake_client(monkeypatch, operation=operation)

    adapter = GeminiVeoAdapter()
    task = _make_task(poll_count=0)

    result = await adapter.status(task)

    assert result.state == "queued"
    assert result.error is None
    assert task.native["status_via"] == "sdk"


async def test_status_en_curso_via_sdk_siguientes_polls_es_running(monkeypatch):
    operation = types.GenerateVideosOperation(name=OPERATION_NAME, done=False)
    _install_fake_client(monkeypatch, operation=operation)

    adapter = GeminiVeoAdapter()
    task = _make_task(poll_count=2)

    result = await adapter.status(task)

    assert result.state == "running"


async def test_status_completado_via_sdk(monkeypatch):
    operation = types.GenerateVideosOperation(name=OPERATION_NAME, done=True)
    _install_fake_client(monkeypatch, operation=operation)

    adapter = GeminiVeoAdapter()
    task = _make_task(poll_count=5)

    result = await adapter.status(task)

    assert result.state == "completed"
    assert result.error is None
    assert task.native["status_via"] == "sdk"


async def test_status_operacion_con_error_es_failed(monkeypatch):
    operation = types.GenerateVideosOperation(
        name=OPERATION_NAME,
        done=True,
        error={"message": "contenido bloqueado por politicas", "code": 3},
    )
    _install_fake_client(monkeypatch, operation=operation)

    adapter = GeminiVeoAdapter()
    task = _make_task()

    result = await adapter.status(task)

    assert result.state == "failed"
    assert result.error == "contenido bloqueado por politicas"


async def test_status_sin_operation_name_lanza_runtimeerror(monkeypatch):
    _install_fake_client(monkeypatch, operation=types.GenerateVideosOperation())

    adapter = GeminiVeoAdapter()
    task = _make_task(native={})

    with pytest.raises(RuntimeError):
        await adapter.status(task)


# --------------------------------------------------------------------------- #
# status: fallback REST cuando el plan A (SDK) lanza excepcion
# --------------------------------------------------------------------------- #


@respx.mock
async def test_status_cae_a_rest_si_el_sdk_lanza_excepcion(monkeypatch):
    _install_fake_client(monkeypatch, operations_error=RuntimeError("el SDK esta caido"))

    route = respx.get(f"{REST_BASE_URL}/v1beta/{OPERATION_NAME}").mock(
        return_value=httpx.Response(
            200, json={"name": OPERATION_NAME, "done": True, "response": {}}
        )
    )

    adapter = GeminiVeoAdapter()
    task = _make_task()

    result = await adapter.status(task)

    assert route.called
    assert route.calls.last.request.headers["x-goog-api-key"] == "test-gemini-key"
    assert result.state == "completed"
    assert task.native["status_via"] == "rest"


@respx.mock
async def test_status_rest_operacion_en_curso_es_running(monkeypatch):
    _install_fake_client(monkeypatch, operations_error=RuntimeError("el SDK esta caido"))

    respx.get(f"{REST_BASE_URL}/v1beta/{OPERATION_NAME}").mock(
        return_value=httpx.Response(200, json={"name": OPERATION_NAME, "done": False})
    )

    adapter = GeminiVeoAdapter()
    task = _make_task(poll_count=3)

    result = await adapter.status(task)

    assert result.state == "running"
    assert task.native["status_via"] == "rest"


# --------------------------------------------------------------------------- #
# result: por SDK y por REST
# --------------------------------------------------------------------------- #


async def test_result_via_sdk_descarga_y_guarda_el_mp4(monkeypatch, tmp_path):
    video = types.Video(uri="https://files.example/abc:download", mime_type="video/mp4")
    generated = types.GeneratedVideo(video=video)
    response = types.GenerateVideosResponse(generated_videos=[generated])
    operation = types.GenerateVideosOperation(name=OPERATION_NAME, done=True, response=response)
    fake_client = _install_fake_client(monkeypatch, operation=operation)

    adapter = GeminiVeoAdapter()
    task = _make_task(native={"operation_name": OPERATION_NAME, "status_via": "sdk"})

    result = await adapter.result(task, tmp_path)

    assert result.video_path == tmp_path / f"{task.task_id}.mp4"
    assert result.video_path.read_bytes() == b"FAKE-MP4-BYTES"
    assert result.video_url == video.uri
    assert result.cost_actual is None
    assert fake_client.files.downloaded == [video]


async def test_result_via_sdk_crea_el_directorio_destino_si_no_existe(monkeypatch, tmp_path):
    """Regresion del smoke real 2026-07-31: el worker pasa videos/<task_id>/ sin crear,
    y video.save() del SDK no hace mkdir (fallaba con Errno 2 tras pagar el clip)."""
    video = types.Video(uri="https://files.example/abc:download", mime_type="video/mp4")
    generated = types.GeneratedVideo(video=video)
    response = types.GenerateVideosResponse(generated_videos=[generated])
    operation = types.GenerateVideosOperation(name=OPERATION_NAME, done=True, response=response)
    _install_fake_client(monkeypatch, operation=operation)

    adapter = GeminiVeoAdapter()
    task = _make_task(native={"operation_name": OPERATION_NAME, "status_via": "sdk"})
    dest_dir = tmp_path / "videos" / task.task_id
    assert not dest_dir.exists()

    result = await adapter.result(task, dest_dir)

    assert result.video_path == dest_dir / f"{task.task_id}.mp4"
    assert result.video_path.read_bytes() == b"FAKE-MP4-BYTES"


async def test_result_via_sdk_usa_filename_de_params(monkeypatch, tmp_path):
    video = types.Video(uri="https://files.example/abc:download", mime_type="video/mp4")
    generated = types.GeneratedVideo(video=video)
    response = types.GenerateVideosResponse(generated_videos=[generated])
    operation = types.GenerateVideosOperation(name=OPERATION_NAME, done=True, response=response)
    _install_fake_client(monkeypatch, operation=operation)

    adapter = GeminiVeoAdapter()
    task = _make_task(native={"operation_name": OPERATION_NAME, "status_via": "sdk"})
    task.params["filename"] = "clip-final"

    result = await adapter.result(task, tmp_path)

    assert result.video_path == tmp_path / "clip-final.mp4"


@respx.mock
async def test_result_via_rest_descarga_el_video(monkeypatch, tmp_path):
    video_uri = "https://generativelanguage.googleapis.com/v1beta/files/abc:download"

    op_route = respx.get(f"{REST_BASE_URL}/v1beta/{OPERATION_NAME}").mock(
        return_value=httpx.Response(
            200,
            json={
                "name": OPERATION_NAME,
                "done": True,
                "response": {
                    "generateVideoResponse": {
                        "generatedSamples": [{"video": {"uri": video_uri}}]
                    }
                },
            },
        )
    )
    download_route = respx.get(f"{video_uri}?alt=media").mock(
        return_value=httpx.Response(
            200, content=b"FAKE-MP4-BYTES", headers={"content-type": "video/mp4"}
        )
    )

    adapter = GeminiVeoAdapter()
    task = _make_task(native={"operation_name": OPERATION_NAME, "status_via": "rest"})

    result = await adapter.result(task, tmp_path)

    assert op_route.called
    assert download_route.called
    assert result.video_url == video_uri
    assert result.video_path.read_bytes() == b"FAKE-MP4-BYTES"
    assert result.cost_actual is None


async def test_result_sin_operation_name_lanza_runtimeerror(tmp_path):
    adapter = GeminiVeoAdapter()
    task = _make_task(native={})

    with pytest.raises(RuntimeError):
        await adapter.result(task, tmp_path)


# --------------------------------------------------------------------------- #
# estimate_cost
# --------------------------------------------------------------------------- #


def test_estimate_cost_delega_en_estimate_video_cost():
    adapter = GeminiVeoAdapter()

    result = adapter.estimate_cost(
        "veo-3.1-lite-generate-preview", duration=6, resolution="720p", audio=True
    )

    expected = estimate_video_cost(
        "gemini", "veo-3.1-lite-generate-preview", duration=6, resolution="720p", audio=True
    )
    assert result == expected
