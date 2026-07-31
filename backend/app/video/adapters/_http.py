"""Utilidades HTTP compartidas por los adaptadores de video (fal, PiAPI, Gemini REST).

Portado sin cambios de image-mcp/image_mcp/video_adapters/_http.py: no depende
de configuracion, solo de httpx/pathlib.
"""

from __future__ import annotations

import os
from pathlib import Path

import httpx


def http_client(timeout: float = 60.0) -> httpx.AsyncClient:
    """Cliente httpx async con redirecciones seguidas, para peticiones cortas (submit/status)."""
    return httpx.AsyncClient(timeout=timeout, follow_redirects=True)


async def download_to(
    url: str,
    dest: Path,
    headers: dict[str, str] | None = None,
    timeout: float = 300.0,
) -> Path:
    """Descarga `url` a `dest` en streaming, con escritura atomica (`.part` + rename).

    Valida que la respuesta sea un video: content-type que empiece por 'video/'
    o, si el servidor no lo declara con precision, extension '.mp4' en `dest`.
    """
    dest.parent.mkdir(parents=True, exist_ok=True)
    part_path = dest.with_suffix(dest.suffix + ".part")

    async with httpx.AsyncClient(timeout=timeout, follow_redirects=True) as client:
        async with client.stream("GET", url, headers=headers) as response:
            response.raise_for_status()
            content_type = response.headers.get("content-type", "")
            if not content_type.startswith("video/") and dest.suffix.lower() != ".mp4":
                raise RuntimeError(
                    f"La respuesta de '{url}' no parece un video "
                    f"(content-type='{content_type}', destino='{dest.name}')."
                )
            with part_path.open("wb") as f:
                async for chunk in response.aiter_bytes():
                    f.write(chunk)

    os.replace(part_path, dest)
    return dest
