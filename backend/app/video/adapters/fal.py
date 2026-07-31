"""Adaptador de video para fal.ai (familia LTX), via la cola REST de fal.

Portado de image-mcp/image_mcp/video_adapters/fal.py: `app.config.settings`
sustituye a `image_mcp.config.config`, leido dentro de cada funcion.

httpx entra igualmente por PiAPI y por las descargas de video, asi que
`fal-client` seria una dependencia extra (y sincrona) para tres endpoints REST
triviales (submit/status/result).

Auth: header `Authorization: Key {settings.FAL_KEY}` en las tres llamadas.
"""

from __future__ import annotations

import base64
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

_QUEUE_BASE_URL = "https://queue.fal.run"
_MAX_LOCAL_IMAGE_BYTES = 10 * 1024 * 1024  # 10 MB

# Mapeo de estados nativos de la cola de fal a los estados propios del backend.
# COMPLETED es el unico estado terminal de exito que expone la cola; el resto
# de casos de fallo llegan como codigos HTTP (ver `status`).
_STATUS_MAP = {
    "IN_QUEUE": "queued",
    "IN_PROGRESS": "running",
    "COMPLETED": "completed",
}


def _is_local_path(image_url: str) -> bool:
    """Distingue una ruta local de una URL publica o una data URI ya construida."""
    lowered = image_url.strip().lower()
    return not (
        lowered.startswith("http://")
        or lowered.startswith("https://")
        or lowered.startswith("data:")
    )


def _local_image_to_data_uri(image_url: str) -> str:
    """Convierte una ruta local a data URI base64, rechazando ficheros de mas de 10 MB."""
    path = Path(image_url).expanduser()
    if not path.is_file():
        raise RuntimeError(f"Local image file '{image_url}' does not exist.")

    size = path.stat().st_size
    if size > _MAX_LOCAL_IMAGE_BYTES:
        raise RuntimeError(
            f"Local image '{image_url}' is {size / (1024 * 1024):.1f} MB, over the "
            f"10 MB limit for converting it to a data URI. Upload the image to a "
            f"public URL and pass that URL in 'image_url' instead."
        )

    mime, _ = mimetypes.guess_type(path.name)
    if not mime:
        mime = "image/png"
    encoded = base64.b64encode(path.read_bytes()).decode("ascii")
    return f"data:{mime};base64,{encoded}"


class FalAdapter:
    """Adaptador de video para fal.ai (LTX-2.3 y LTX-2), cola REST via httpx."""

    name = "fal"

    def _auth_headers(self) -> dict[str, str]:
        if not settings.FAL_KEY:
            raise ProviderKeyMissing("FAL_KEY is not configured")
        return {"Authorization": f"Key {settings.FAL_KEY}"}

    async def submit(
        self, spec: VideoModelSpec, prompt: str, params: dict[str, Any]
    ) -> SubmitResult:
        image_url = params.get("image_url")
        # i2v_model_id=None significa "mismo endpoint" (contrato general del spec);
        # solo cambiamos de endpoint si hay imagen Y el spec declara uno distinto.
        model_id = spec.i2v_model_id if (image_url and spec.i2v_model_id) else spec.model_id

        body: dict[str, Any] = {
            "prompt": prompt,
            "duration": params["duration"],
            "resolution": params["resolution"],
            "aspect_ratio": params["aspect_ratio"],
            "generate_audio": params["audio"],
        }
        if params.get("fps") is not None:
            body["fps"] = params["fps"]
        if image_url:
            if _is_local_path(image_url):
                image_url = _local_image_to_data_uri(image_url)
            body["image_url"] = image_url

        # first_last (F-021): end_image_url junto a image_url en el mismo
        # endpoint i2v (fal: "generates a transition video between start and
        # end frames"). Igual que image_url, data URI si la ruta es local.
        last_image_url = params.get("last_image_url")
        if last_image_url:
            if _is_local_path(last_image_url):
                last_image_url = _local_image_to_data_uri(last_image_url)
            body["end_image_url"] = last_image_url

        async with http_client() as client:
            response = await client.post(
                f"{_QUEUE_BASE_URL}/{model_id}",
                headers=self._auth_headers(),
                json=body,
            )
            response.raise_for_status()
            data = response.json()

        request_id = data.get("request_id", "")
        status_url = data.get("status_url")
        response_url = data.get("response_url")
        raw: dict[str, Any] = dict(data)

        # Solo si el submit no trae las URLs se reconstruyen con las dos
        # primeras partes del model_id (p.ej. "fal-ai/ltx-2.3"), dejando
        # constancia de que fueron reconstruidas y no nativas.
        if not status_url or not response_url:
            base = "/".join(model_id.split("/")[:2])
            if not status_url:
                status_url = f"{_QUEUE_BASE_URL}/{base}/requests/{request_id}/status"
                raw["status_url_reconstructed"] = status_url
            if not response_url:
                response_url = f"{_QUEUE_BASE_URL}/{base}/requests/{request_id}"
                raw["response_url_reconstructed"] = response_url

        native = {
            "request_id": request_id,
            "status_url": status_url,
            "response_url": response_url,
        }
        return SubmitResult(native=native, raw=raw)

    async def status(self, task: Any) -> StatusResult:
        status_url = (task.native or {}).get("status_url")
        if not status_url:
            raise RuntimeError(f"Task '{task.task_id}' has no status_url stored.")

        async with http_client() as client:
            response = await client.get(status_url, headers=self._auth_headers())

        if response.status_code == 404:
            return StatusResult(
                state="expired", progress=None, error=None, raw={"status_code": 404}
            )
        if 400 <= response.status_code < 500:
            return StatusResult(
                state="failed",
                progress=None,
                error=f"fal returned HTTP {response.status_code}: {response.text}",
                raw={"status_code": response.status_code, "body": response.text},
            )
        response.raise_for_status()

        data = response.json()
        raw_state = data.get("status", "")
        state = _STATUS_MAP.get(raw_state, "running")  # defensivo ante estados no documentados
        return StatusResult(state=state, progress=None, error=None, raw=data)

    async def result(self, task: Any, dest_dir: Path) -> ResultPayload:
        response_url = (task.native or {}).get("response_url")
        if not response_url:
            raise RuntimeError(f"Task '{task.task_id}' has no response_url stored.")

        async with http_client() as client:
            response = await client.get(response_url, headers=self._auth_headers())
            response.raise_for_status()
            data = response.json()

        video = data.get("video") or {}
        video_url = video.get("url")
        if not video_url:
            raise RuntimeError(f"fal's response does not include video.url: {data}")

        dest = dest_dir / f"{task.task_id}.mp4"
        video_path = await download_to(video_url, dest)

        return ResultPayload(
            video_path=video_path, video_url=video_url, cost_actual=None, raw=data
        )

    def estimate_cost(
        self, model: str, duration: int, resolution: str, audio: bool
    ) -> dict[str, Any]:
        return estimate_video_cost("fal", model, duration, resolution, audio)
