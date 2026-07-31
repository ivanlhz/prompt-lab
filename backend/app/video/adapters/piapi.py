"""Adaptador de video para PiAPI (Seedance 2).

Portado de image-mcp/image_mcp/video_adapters/piapi.py: `app.config.settings`
sustituye a `image_mcp.config.config`, leido dentro de cada funcion. Usa las
propiedades `settings.pyapi_api_key` / `settings.pyapi_base_url` ya existentes
en el backend (fallback PIAPI_KEY -> PYAPI_API_KEY, igual que en image-mcp).

Autocontenido: solo depende de `app.config`, `app.video.pricing`,
`app.video.providers` (contrato/dataclasses) y del helper HTTP comun de
`_http.py`. Auth por header `x-api-key`. Sin webhook: el backend no expone un
endpoint publico al que PiAPI pueda llamar, asi que el polling es explicito
(un request por llamada, nunca en bucle).

ARREGLO CRITICO (F-020, seccion 4.1 punto 17 del plan): la doc oficial de
Seedance 2 (piapi.ai/docs/seedance-api/seedance-2) solo admite
`input.mode` en {"text_to_video", "first_last_frames", "omni_reference"}; NO
existe un modo "image_to_video" a secas. El adaptador portado de image-mcp
nunca enviaba `mode`. Ahora se envia siempre: "text_to_video" sin imagen,
"first_last_frames" con `image_urls` de 1 elemento en i2v y de 2 elementos
(orden [primera, ultima]) en first_last (F-021, mismo precio que t2v segun
la doc de PiAPI).

Toda cadena de aqui que pueda llegar a la UI via task.error va en ingles (ver
docstring de app/video/providers.py).
"""

from __future__ import annotations

import re
from pathlib import Path
from typing import Any

import httpx

from app.config import settings
from app.video.adapters._http import download_to, http_client
from app.video.errors import ProviderKeyMissing
from app.video.pricing import estimate_video_cost, points_to_usd
from app.video.providers import (
    ResultPayload,
    StatusResult,
    SubmitResult,
    VideoModelSpec,
)

# Mapeo de estados crudos de PiAPI (en minusculas) a los estados internos del
# backend. Cualquier valor no listado aqui se trata como "running" de forma
# defensiva (estado no documentado, pero probablemente en curso).
_STATUS_MAP: dict[str, str] = {
    "pending": "queued",
    "staged": "queued",
    "processing": "running",
    "completed": "completed",
    "success": "completed",
    "succeed": "completed",
    "failed": "failed",
    "error": "failed",
}


def _is_local_path(image_url: str) -> bool:
    """Distingue una ruta local de una URL publica o una data URI.

    Duplicado deliberadamente de la misma comprobacion en `app.video.providers`
    (alli es privada): PiAPI necesita repetir la validacion en el propio
    adaptador porque `submit` puede invocarse sin pasar antes por
    `normalize_params` (p. ej. en tests).
    """
    lowered = image_url.strip().lower()
    return not (
        lowered.startswith("http://")
        or lowered.startswith("https://")
        or lowered.startswith("data:")
    )


def _slugify(text: str, max_len: int = 40) -> str:
    slug = re.sub(r"[^a-zA-Z0-9]+", "-", text.strip().lower()).strip("-")
    return (slug[:max_len].strip("-")) or "video"


def _dest_path(task: Any, dest_dir: Path) -> Path:
    """Construye la ruta de destino del MP4 dentro de `dest_dir`.

    Usa `task.params["filename"]` si se indico uno explicito, si no
    `<task_id>-<slug del prompt>.mp4`.
    """
    filename = (task.params or {}).get("filename")
    if filename:
        name = filename if filename.lower().endswith(".mp4") else f"{filename}.mp4"
    else:
        name = f"{task.task_id}-{_slugify(task.prompt)}.mp4"
    return dest_dir / name


def _format_submit_error(response: httpx.Response) -> str:
    """Formatea el error de submit, con mensaje especifico si PiAPI rechazo la imagen.

    Mismo patron que `app/providers/pyapi.py`: si `data.logs` menciona una URL
    de imagen invalida, PiAPI exige URLs publicas en `image_urls`.
    """
    try:
        payload = response.json()
    except Exception:
        payload = None

    if isinstance(payload, dict):
        data = payload.get("data")
        logs = data.get("logs") if isinstance(data, dict) else None
        if isinstance(logs, list):
            log_text = " | ".join(str(item) for item in logs)
            if "invalid image url" in log_text.lower():
                return (
                    "PiAPI rejected the reference image URL. This endpoint requires "
                    "PUBLIC URLs in input.image_urls; it does not accept local files "
                    "or data URIs."
                )

    return f"PiAPI submit failed: {response.status_code} {response.text[:500]}"


def _extract_cost_actual(data: dict[str, Any]) -> dict[str, Any] | None:
    """Extrae el coste real de `data.meta.usage.consume` (puntos PiAPI -> USD).

    Devuelve None si la respuesta no trae `meta.usage` (p. ej. si el task aun
    no esta completado o el provider no lo reporta).
    """
    meta = data.get("meta")
    if not isinstance(meta, dict):
        return None
    usage = meta.get("usage")
    if not isinstance(usage, dict):
        return None
    consume = usage.get("consume")
    if consume is None:
        return None
    return {
        "cost_usd": points_to_usd(consume),
        "is_estimate": False,
        "source": "piapi.meta.usage.consume",
        "points": consume,
    }


class PiapiAdapter:
    """Adaptador de video para PiAPI (Seedance 2), via la cola REST `/api/v1/task`."""

    name = "piapi"

    async def submit(
        self, spec: VideoModelSpec, prompt: str, params: dict[str, Any]
    ) -> SubmitResult:
        if not settings.pyapi_api_key:
            raise ProviderKeyMissing(
                "PIAPI_KEY is not configured (or its alias PYAPI_API_KEY in backend/.env)."
            )

        image_url = params.get("image_url")
        last_image_url = params.get("last_image_url")
        for url in (image_url, last_image_url):
            if url and _is_local_path(url):
                raise RuntimeError(
                    "PiAPI requires a public URL in image_url to animate an image "
                    "(i2v/first_last); local paths are not supported. Use the "
                    "'gemini' or 'fal' provider to start from a local image, or "
                    "configure Cloudinary to host it publicly."
                )

        input_payload: dict[str, Any] = {
            "prompt": prompt,
            "duration": params["duration"],
            "resolution": params["resolution"],
            "aspect_ratio": params["aspect_ratio"],
            "audio": params["audio"],
        }
        # input.mode es obligatorio (ver docstring del modulo): "first_last_frames"
        # con 1 elemento en image_urls cubre i2v, con 2 ([primera, ultima]) cubre
        # first_last; sin imagen es "text_to_video".
        if image_url and last_image_url:
            input_payload["mode"] = "first_last_frames"
            input_payload["image_urls"] = [image_url, last_image_url]
        elif image_url:
            input_payload["mode"] = "first_last_frames"
            input_payload["image_urls"] = [image_url]
        else:
            input_payload["mode"] = "text_to_video"

        payload = {
            "model": "seedance",
            "task_type": spec.model_id,
            "input": input_payload,
        }

        async with http_client() as client:
            response = await client.post(
                settings.pyapi_base_url,
                headers={"Content-Type": "application/json", "x-api-key": settings.pyapi_api_key},
                json=payload,
            )
            if not response.is_success:
                raise RuntimeError(_format_submit_error(response))
            body = response.json()

        data = body.get("data") or {}
        task_id = data.get("task_id")
        if not task_id:
            raise RuntimeError(f"PiAPI did not return a task_id in the submit response: {body}")

        return SubmitResult(native={"task_id": task_id}, raw=body)

    async def status(self, task: Any) -> StatusResult:
        task_id = (task.native or {}).get("task_id")
        if not task_id:
            raise RuntimeError(
                f"Task '{task.task_id}' has no native PiAPI 'task_id' recorded."
            )

        async with http_client() as client:
            response = await client.get(
                f"{settings.pyapi_base_url}/{task_id}",
                headers={"x-api-key": settings.pyapi_api_key},
            )
            if not response.is_success:
                raise RuntimeError(
                    f"PiAPI status request failed: {response.status_code} {response.text[:500]}"
                )
            body = response.json()

        data = body.get("data") or {}
        raw_status = str(data.get("status", "")).lower()
        state = _STATUS_MAP.get(raw_status, "running")

        error = None
        if state == "failed":
            error_field = data.get("error")
            if isinstance(error_field, dict):
                error = error_field.get("message") or str(error_field)
            elif error_field:
                error = str(error_field)
            else:
                error = data.get("err_msg") or "PiAPI reported the failure without additional detail."

        return StatusResult(state=state, progress=None, error=error, raw=body)

    async def result(self, task: Any, dest_dir: Path) -> ResultPayload:
        task_id = (task.native or {}).get("task_id")
        if not task_id:
            raise RuntimeError(
                f"Task '{task.task_id}' has no native PiAPI 'task_id' recorded."
            )

        async with http_client() as client:
            response = await client.get(
                f"{settings.pyapi_base_url}/{task_id}",
                headers={"x-api-key": settings.pyapi_api_key},
            )
            if not response.is_success:
                raise RuntimeError(
                    f"PiAPI status request (for result) failed: {response.status_code} "
                    f"{response.text[:500]}"
                )
            body = response.json()

        data = body.get("data") or {}
        output = data.get("output") if isinstance(data.get("output"), dict) else {}
        video_url = output.get("video")
        if not isinstance(video_url, str) or not video_url:
            raise RuntimeError(f"PiAPI did not return 'output.video' in the response: {body}")

        dest = _dest_path(task, dest_dir)
        await download_to(video_url, dest)

        return ResultPayload(
            video_path=dest,
            video_url=video_url,
            cost_actual=_extract_cost_actual(data),
            raw=body,
        )

    def estimate_cost(
        self, model: str, duration: int, resolution: str, audio: bool
    ) -> dict[str, Any]:
        return estimate_video_cost("piapi", model, duration, resolution, audio)
