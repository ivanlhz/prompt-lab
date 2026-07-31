"""Image upload for i2v (F-020). See section 3.3 / 4.1 point 15 of
docs/VIDEO_TEAM_PLAN.md.

Uploaded images live in DATA_DIR/videos/uploads/<image_id>.<ext> and are
served back through the existing GET /api/video/file/{path:path} route
(rooted at settings.videos_dir, already protects against path traversal), so
no new file-serving code is needed here.
"""

from __future__ import annotations

import io
import re
import secrets
from datetime import datetime, timezone
from pathlib import Path

from fastapi import UploadFile
from PIL import Image

from app.config import settings
from app.schemas.video import VideoUploadResponse
from app.video.errors import VideoError

_ALLOWED_EXTENSIONS = {"png", "jpg", "jpeg", "webp"}
_CONTENT_TYPES = {
    "png": "image/png",
    "jpg": "image/jpeg",
    "jpeg": "image/jpeg",
    "webp": "image/webp",
}
_MAX_UPLOAD_BYTES = 10 * 1024 * 1024  # 10 MB

# Forma exacta acuñada por new_image_id(). resolve_image_path() la exige
# ANTES de tocar disco: sin esto, un image_id como '../canario' llega intacto
# a uploads_dir.glob(f"{image_id}.*"), que SI seria un traversal (Path.glob
# no restringe ".." en el patron), permitiendo leer cualquier fichero fuera
# de uploads/ con extension permitida. Hallazgo de seguridad del techlead,
# explotado en vivo contra la API con image_id/last_image_id.
_IMAGE_ID_RE = re.compile(r"img_\d{8}-\d{6}_[0-9a-f]{6}")


def _ext_from_filename(filename: str) -> str:
    if "." in filename:
        return filename.rsplit(".", 1)[-1].lower()
    return ""


def _uploads_dir() -> Path:
    return settings.videos_dir / "uploads"


def new_image_id() -> str:
    timestamp = datetime.now(timezone.utc).strftime("%Y%m%d-%H%M%S")
    return f"img_{timestamp}_{secrets.token_hex(3)}"


async def save_upload(upload: UploadFile) -> VideoUploadResponse:
    ext = _ext_from_filename(upload.filename or "")
    if ext not in _ALLOWED_EXTENSIONS:
        raise VideoError(
            "unsupported_image_format",
            f"Unsupported image format '{ext or '(none)'}'. Use png, jpg, jpeg or webp.",
            {"filename": upload.filename, "allowed": sorted(_ALLOWED_EXTENSIONS)},
        )

    data = await upload.read()
    if len(data) > _MAX_UPLOAD_BYTES:
        raise VideoError(
            "upload_too_large",
            f"Image is {len(data) / (1024 * 1024):.1f} MB, over the 10 MB limit.",
            {"bytes": len(data), "max_bytes": _MAX_UPLOAD_BYTES},
        )

    try:
        with Image.open(io.BytesIO(data)) as img:
            width, height = img.size
    except Exception as exc:
        raise VideoError(
            "unsupported_image_format",
            "Could not read the uploaded file as an image.",
            {"filename": upload.filename},
        ) from exc

    image_id = new_image_id()
    uploads_dir = _uploads_dir()
    uploads_dir.mkdir(parents=True, exist_ok=True)
    dest = uploads_dir / f"{image_id}.{ext}"
    dest.write_bytes(data)

    return VideoUploadResponse(
        image_id=image_id,
        image_url=f"/api/video/file/uploads/{dest.name}",
        filename=upload.filename or dest.name,
        content_type=_CONTENT_TYPES[ext],
        width=width,
        height=height,
        bytes=len(data),
    )


def resolve_image_path(image_id: str) -> Path | None:
    """Resolves an image_id minted by save_upload() to its local file path.

    Returns None (same as "not found") for a malformed or path-traversal
    image_id, never raises: the caller (video_service.py) already turns a
    None into the missing_image domain error.
    """
    if not _IMAGE_ID_RE.fullmatch(image_id or ""):
        return None

    uploads_dir = _uploads_dir()
    if not uploads_dir.is_dir():
        return None

    resolved_uploads_dir = uploads_dir.resolve()
    matches = sorted(uploads_dir.glob(f"{image_id}.*"))
    for match in matches:
        # Cinturon y tirantes: el regex de arriba ya deberia bastar (no admite
        # "/", "\" ni ".."). Esta capa cubre ademas symlinks y junctions
        # plantados DENTRO de uploads/ con nombre valido (resolve() los sigue).
        # Los hardlinks NO son detectables por ruta: son otra entrada de
        # directorio al mismo fichero, sin origen que resolver.
        if match.resolve().is_relative_to(resolved_uploads_dir):
            return match
    return None
