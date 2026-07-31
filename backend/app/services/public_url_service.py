"""Shared public-URL hosting for local files that a provider's API cannot
accept directly.

Extracted from app/providers/pyapi.py (image generation) so the video
subsystem's PiAPI i2v flow (app/services/video_service.py,
app/video/adapters/piapi.py) reuses the same Cloudinary upload instead of
duplicating it. pyapi.py now calls upload_to_cloudinary() from here.

Only Cloudinary is wired today.
"""

from __future__ import annotations

import hashlib
import mimetypes
import time
from pathlib import Path

import httpx

from app.config import settings


async def upload_to_cloudinary(file_path: Path) -> str:
    """Uploads `file_path` to Cloudinary and returns its public secure_url.

    Raises RuntimeError if Cloudinary credentials are not configured or the
    upload fails.
    """
    cloud_name = settings.CLOUDINARY_CLOUD_NAME
    api_key = settings.CLOUDINARY_API_KEY
    api_secret = settings.CLOUDINARY_API_SECRET
    folder = settings.CLOUDINARY_FOLDER.strip()

    if not (cloud_name and api_key and api_secret):
        raise RuntimeError("Cloudinary credentials are not configured")

    timestamp = str(int(time.time()))
    signature_params = {"timestamp": timestamp}
    if folder:
        signature_params["folder"] = folder
    sign_payload = "&".join(
        f"{k}={signature_params[k]}" for k in sorted(signature_params.keys())
    )
    signature = hashlib.sha1(f"{sign_payload}{api_secret}".encode("utf-8")).hexdigest()

    mime_type = mimetypes.guess_type(file_path.name)[0] or "application/octet-stream"
    upload_url = f"https://api.cloudinary.com/v1_1/{cloud_name}/image/upload"
    with file_path.open("rb") as file_obj:
        files = {"file": (file_path.name, file_obj, mime_type)}
        data = {
            "api_key": api_key,
            "timestamp": timestamp,
            "signature": signature,
        }
        if folder:
            data["folder"] = folder

        async with httpx.AsyncClient(timeout=60.0) as client:
            resp = await client.post(upload_url, data=data, files=files)
            if not resp.is_success:
                raise RuntimeError(
                    f"Cloudinary upload failed: {resp.status_code} {resp.text[:500]}"
                )
            payload = resp.json()
            secure_url = payload.get("secure_url")
            if not secure_url:
                raise RuntimeError("Cloudinary upload returned no secure_url")
            return secure_url


async def get_public_url(file_path: Path) -> str:
    """Resolves a local file to a public URL for providers that cannot accept
    a local path or a data URI (PiAPI i2v).

    Raises RuntimeError if no public image host is configured or the upload
    fails; callers translate that into a domain-specific error (see
    video_service.create_task, code 'public_url_unavailable').
    """
    if not settings.cloudinary_enabled:
        raise RuntimeError(
            "No public image host is configured. Set CLOUDINARY_CLOUD_NAME, "
            "CLOUDINARY_API_KEY and CLOUDINARY_API_SECRET in Settings, or use "
            "the gemini or fal provider to animate a local image instead."
        )
    return await upload_to_cloudinary(file_path)
