"""Adaptador de video para Gemini (familia Veo 3.1), via `google-genai`.

Portado de image-mcp/image_mcp/video_adapters/gemini_veo.py (seccion 1.1 y 4.1
punto 1 de docs/VIDEO_TEAM_PLAN.md): `app.config.settings` sustituye a
`image_mcp.config.config`, leido DENTRO de cada funcion (nunca en import time)
para que un PATCH de /api/settings surta efecto sin reiniciar el proceso.

`submit` lanza la generacion con el SDK. `status` intenta primero el plan A
(SDK, `client.operations.get`) y si lanza cualquier excepcion cae al plan B
(REST directo), dejando constancia en `task.native["status_via"]` de cual
funciono para que `result` sepa por donde descargar sin repetir la deteccion.
Este fallback cubre el caso de que el proceso se reinicie entre `submit` y
`status`, o de que el SDK cambie de comportamiento entre versiones.

Para imagen a video (i2v, F-020), el SDK de Gemini solo acepta bytes en
memoria (`types.Image(image_bytes=..., mime_type=...)`), no URLs.
"""

from __future__ import annotations

import asyncio
import mimetypes
from pathlib import Path
from typing import Any

from app.config import settings
from app.video.adapters._http import download_to, http_client
from app.video.errors import ProviderKeyMissing
from app.video.pricing import estimate_video_cost
from app.video.providers import (
    ResultPayload,
    StatusResult,
    SubmitResult,
    VideoModelSpec,
)

_DEFAULT_REST_BASE_URL = "https://generativelanguage.googleapis.com"


def _gemini_rest_base_url() -> str:
    """Base URL REST: usa GEMINI_API_BASE_URL si esta configurada, si no el default publico."""
    return settings.GEMINI_API_BASE_URL or _DEFAULT_REST_BASE_URL


def _is_local_path(image_url: str) -> bool:
    """Distingue una ruta local de una URL publica (http/https) o una data URI."""
    lowered = image_url.strip().lower()
    return not (
        lowered.startswith("http://")
        or lowered.startswith("https://")
        or lowered.startswith("data:")
    )


async def _load_image_bytes(image_url: str) -> tuple[bytes, str]:
    """Resuelve `image_url` (ruta local o URL http/https) a bytes y mime type."""
    if _is_local_path(image_url):
        path = Path(image_url)
        if not path.is_file():
            raise RuntimeError(
                f"Local image '{image_url}' was not found for image-to-video."
            )
        data = path.read_bytes()
        mime_type = mimetypes.guess_type(path.name)[0] or "image/png"
        return data, mime_type

    async with http_client() as client:
        response = await client.get(image_url)
        response.raise_for_status()
        data = response.content
        content_type = response.headers.get("content-type", "").split(";")[0].strip()
        mime_type = content_type or mimetypes.guess_type(image_url)[0] or "image/png"
        return data, mime_type


def _map_operation_state(
    done: bool | None, error: dict[str, Any] | None, poll_count: int
) -> tuple[str, str | None]:
    """Traduce el estado de una operacion de Gemini al vocabulario de VIDEO_STATES.

    `done == False` -> "running" (o "queued" en el primer poll); `done == True`
    sin error -> "completed"; con error -> "failed" junto al mensaje.
    """
    if not done:
        return ("queued" if poll_count == 0 else "running"), None
    if error:
        message = error.get("message") if isinstance(error, dict) else str(error)
        return "failed", message or "The Gemini operation failed with no error message."
    return "completed", None


def _dest_path(task: Any, dest_dir: Path) -> Path:
    """Calcula la ruta destino del MP4: usa `params['filename']` si viene informado."""
    filename = (task.params or {}).get("filename") if task.params else None
    if filename:
        name = filename if filename.lower().endswith(".mp4") else f"{filename}.mp4"
    else:
        name = f"{task.task_id}.mp4"
    return dest_dir / name


class GeminiVeoAdapter:
    """Adaptador `VideoProvider` para la familia Veo 3.1 via Gemini API."""

    name = "gemini"

    def _build_client(self):
        if not settings.GEMINI_API_KEY:
            raise ProviderKeyMissing("GEMINI_API_KEY is not configured")

        from google import genai
        from google.genai import types

        http_options = None
        if settings.GEMINI_API_BASE_URL:
            http_options = types.HttpOptions(base_url=settings.GEMINI_API_BASE_URL)
        return genai.Client(api_key=settings.GEMINI_API_KEY, http_options=http_options)

    # ------------------------------------------------------------------ #
    # submit
    # ------------------------------------------------------------------ #

    async def submit(
        self, spec: VideoModelSpec, prompt: str, params: dict[str, Any]
    ) -> SubmitResult:
        if not settings.GEMINI_API_KEY:
            raise ProviderKeyMissing("GEMINI_API_KEY is not configured")

        from google.genai import types

        image_url = params.get("image_url")
        image = None
        if image_url:
            image_bytes, mime_type = await _load_image_bytes(image_url)
            image = types.Image(image_bytes=image_bytes, mime_type=mime_type)

        # first_last (F-021): imagen final opcional, solo veo-3.1-fast/standard
        # la soportan (spec.supports_first_last); video_service.py ya lo valida
        # antes de llegar aqui.
        last_image_url = params.get("last_image_url")
        last_frame = None
        if last_image_url:
            last_image_bytes, last_mime_type = await _load_image_bytes(last_image_url)
            last_frame = types.Image(image_bytes=last_image_bytes, mime_type=last_mime_type)

        # i2v/first_last exigen restringir la generacion de personas; sin
        # imagen se permite todo.
        person_generation = (
            "allow_adult" if (image is not None or last_frame is not None) else "allow_all"
        )

        # `generate_audio` NO se envia: la Gemini Developer API (modo api_key) lo
        # rechaza con ValueError (solo existe en modo Enterprise); en Veo 3.1 el
        # audio va siempre incluido y la normalizacion ya fuerza audio=True.
        generate_config = types.GenerateVideosConfig(
            aspect_ratio=params.get("aspect_ratio"),
            resolution=params.get("resolution"),
            duration_seconds=params.get("duration"),
            negative_prompt=params.get("negative_prompt"),
            number_of_videos=1,
            person_generation=person_generation,
            last_frame=last_frame,
        )

        client = self._build_client()

        def _call_sync():
            return client.models.generate_videos(
                model=spec.model_id,
                prompt=prompt,
                image=image,
                config=generate_config,
            )

        operation = await asyncio.to_thread(_call_sync)

        return SubmitResult(
            native={"operation_name": operation.name},
            raw={"name": operation.name, "done": operation.done},
        )

    # ------------------------------------------------------------------ #
    # status
    # ------------------------------------------------------------------ #

    async def _get_operation_via_sdk(
        self, operation_name: str
    ) -> tuple[bool, dict[str, Any] | None, dict[str, Any]]:
        from google.genai import types

        client = self._build_client()

        def _call_sync():
            operation = types.GenerateVideosOperation(name=operation_name)
            return client.operations.get(operation)

        operation = await asyncio.to_thread(_call_sync)
        raw = {"name": operation.name, "done": operation.done, "error": operation.error}
        return bool(operation.done), operation.error, raw

    async def _get_operation_json_via_rest(self, operation_name: str) -> dict[str, Any]:
        url = f"{_gemini_rest_base_url()}/v1beta/{operation_name}"
        headers = {"x-goog-api-key": settings.GEMINI_API_KEY}
        async with http_client() as client:
            response = await client.get(url, headers=headers)
            response.raise_for_status()
            return response.json()

    async def status(self, task: Any) -> StatusResult:
        if not settings.GEMINI_API_KEY:
            raise ProviderKeyMissing("GEMINI_API_KEY is not configured")

        operation_name = (task.native or {}).get("operation_name")
        if not operation_name:
            raise RuntimeError(
                f"Task '{task.task_id}' has no Gemini operation_name recorded."
            )

        try:
            done, error, raw = await self._get_operation_via_sdk(operation_name)
            task.native["status_via"] = "sdk"
        except Exception:
            data = await self._get_operation_json_via_rest(operation_name)
            done = bool(data.get("done"))
            error = data.get("error")
            raw = data
            task.native["status_via"] = "rest"

        state, error_message = _map_operation_state(done, error, task.poll_count)
        return StatusResult(state=state, progress=None, error=error_message, raw=raw)

    # ------------------------------------------------------------------ #
    # result
    # ------------------------------------------------------------------ #

    async def result(self, task: Any, dest_dir: Path) -> ResultPayload:
        if not settings.GEMINI_API_KEY:
            raise ProviderKeyMissing("GEMINI_API_KEY is not configured")

        operation_name = (task.native or {}).get("operation_name")
        if not operation_name:
            raise RuntimeError(
                f"Task '{task.task_id}' has no Gemini operation_name recorded."
            )

        dest = _dest_path(task, dest_dir)
        # El worker pasa DATA_DIR/videos/<task_id>/, que aun no existe en la via
        # SDK: video.save() no crea directorios (download_to de la via REST si).
        dest.parent.mkdir(parents=True, exist_ok=True)
        status_via = (task.native or {}).get("status_via", "sdk")

        if status_via == "rest":
            data = await self._get_operation_json_via_rest(operation_name)
            samples = (
                data.get("response", {})
                .get("generateVideoResponse", {})
                .get("generatedSamples", [])
            )
            if not samples:
                raise RuntimeError(
                    "The Gemini REST response does not include any generated videos."
                )
            video_uri = samples[0].get("video", {}).get("uri")
            if not video_uri:
                raise RuntimeError("The Gemini REST response does not include the video URI.")

            await download_to(
                f"{video_uri}?alt=media",
                dest,
                headers={"x-goog-api-key": settings.GEMINI_API_KEY},
            )
            return ResultPayload(video_path=dest, video_url=video_uri, cost_actual=None, raw=data)

        from google.genai import types

        client = self._build_client()

        def _call_sync():
            operation = types.GenerateVideosOperation(name=operation_name)
            operation = client.operations.get(operation)
            response = operation.response
            if not response or not response.generated_videos:
                raise RuntimeError("The Gemini operation did not return any generated videos.")
            video = response.generated_videos[0].video
            client.files.download(file=video)
            video.save(str(dest))
            return video

        video = await asyncio.to_thread(_call_sync)
        return ResultPayload(
            video_path=dest,
            video_url=video.uri,
            cost_actual=None,
            raw={"name": operation_name},
        )

    # ------------------------------------------------------------------ #
    # coste
    # ------------------------------------------------------------------ #

    def estimate_cost(
        self, model: str, duration: int, resolution: str, audio: bool
    ) -> dict[str, Any]:
        return estimate_video_cost("gemini", model, duration, resolution, audio)
