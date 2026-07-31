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
"""

from __future__ import annotations

import re
from pathlib import Path
from typing import Any

import httpx

from app.config import settings
from app.video.adapters._http import download_to, http_client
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
                    "PiAPI rechazo la URL de la imagen de referencia. Este endpoint "
                    "exige URLs PUBLICAS en input.image_urls; no admite ficheros "
                    "locales ni data URIs."
                )

    return f"PiAPI submit fallo: {response.status_code} {response.text[:500]}"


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
            raise RuntimeError(
                "PIAPI_KEY no esta configurada (o su alias PYAPI_API_KEY en backend/.env)."
            )

        image_url = params.get("image_url")
        if image_url and _is_local_path(image_url):
            raise RuntimeError(
                "PiAPI exige una URL publica en image_url para animar una imagen "
                "(i2v); las rutas locales no estan soportadas. Usa el provider "
                "'gemini' o 'fal' para partir de una imagen local."
            )

        input_payload: dict[str, Any] = {
            "prompt": prompt,
            "duration": params["duration"],
            "resolution": params["resolution"],
            "aspect_ratio": params["aspect_ratio"],
            "audio": params["audio"],
        }
        if image_url:
            input_payload["image_urls"] = [image_url]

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
            raise RuntimeError(f"PiAPI no devolvio task_id en la respuesta de submit: {body}")

        return SubmitResult(native={"task_id": task_id}, raw=body)

    async def status(self, task: Any) -> StatusResult:
        task_id = (task.native or {}).get("task_id")
        if not task_id:
            raise RuntimeError(
                f"El task '{task.task_id}' no tiene 'task_id' nativo de PiAPI registrado."
            )

        async with http_client() as client:
            response = await client.get(
                f"{settings.pyapi_base_url}/{task_id}",
                headers={"x-api-key": settings.pyapi_api_key},
            )
            if not response.is_success:
                raise RuntimeError(
                    f"PiAPI status fallo: {response.status_code} {response.text[:500]}"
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
                error = data.get("err_msg") or "PiAPI reporto el fallo sin detalle adicional."

        return StatusResult(state=state, progress=None, error=error, raw=body)

    async def result(self, task: Any, dest_dir: Path) -> ResultPayload:
        task_id = (task.native or {}).get("task_id")
        if not task_id:
            raise RuntimeError(
                f"El task '{task.task_id}' no tiene 'task_id' nativo de PiAPI registrado."
            )

        async with http_client() as client:
            response = await client.get(
                f"{settings.pyapi_base_url}/{task_id}",
                headers={"x-api-key": settings.pyapi_api_key},
            )
            if not response.is_success:
                raise RuntimeError(
                    f"PiAPI status (para result) fallo: {response.status_code} "
                    f"{response.text[:500]}"
                )
            body = response.json()

        data = body.get("data") or {}
        output = data.get("output") if isinstance(data.get("output"), dict) else {}
        video_url = output.get("video")
        if not isinstance(video_url, str) or not video_url:
            raise RuntimeError(f"PiAPI no devolvio 'output.video' en la respuesta: {body}")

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
