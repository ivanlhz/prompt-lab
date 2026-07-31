"""Tests de POST /api/video/uploads (F-020, criterio 1 y seccion 4.1 punto 15
de docs/VIDEO_TEAM_PLAN.md).
"""

from __future__ import annotations

import io

from PIL import Image


def _png_bytes(size: tuple[int, int] = (8, 4)) -> bytes:
    buf = io.BytesIO()
    Image.new("RGB", size, color=(255, 0, 0)).save(buf, format="PNG")
    return buf.getvalue()


async def test_upload_png_returns_contract_shape(client):
    data = _png_bytes((12, 6))

    resp = await client.post(
        "/api/video/uploads", files={"image": ("start.png", data, "image/png")}
    )

    assert resp.status_code == 201
    body = resp.json()
    assert body["image_id"].startswith("img_")
    assert body["image_url"] == f"/api/video/file/uploads/{body['image_id']}.png"
    assert body["filename"] == "start.png"
    assert body["content_type"] == "image/png"
    assert body["width"] == 12
    assert body["height"] == 6
    assert body["bytes"] == len(data)


async def test_uploaded_image_is_servable_via_file_route(client):
    data = _png_bytes()
    resp = await client.post(
        "/api/video/uploads", files={"image": ("ref.png", data, "image/png")}
    )
    image_url = resp.json()["image_url"]

    file_resp = await client.get(image_url)

    assert file_resp.status_code == 200
    assert file_resp.content == data


async def test_upload_rejects_unsupported_extension(client):
    resp = await client.post(
        "/api/video/uploads",
        files={"image": ("clip.gif", b"GIF89a-not-really-a-gif", "image/gif")},
    )

    assert resp.status_code == 400
    detail = resp.json()["detail"]
    assert detail["code"] == "unsupported_image_format"


async def test_upload_rejects_missing_extension(client):
    resp = await client.post(
        "/api/video/uploads", files={"image": ("noext", _png_bytes(), "image/png")}
    )

    assert resp.status_code == 400
    assert resp.json()["detail"]["code"] == "unsupported_image_format"


async def test_upload_rejects_corrupt_image_data(client):
    resp = await client.post(
        "/api/video/uploads",
        files={"image": ("broken.png", b"not-a-real-png-file", "image/png")},
    )

    assert resp.status_code == 400
    assert resp.json()["detail"]["code"] == "unsupported_image_format"


async def test_upload_rejects_file_over_10mb(client):
    oversized = b"0" * (10 * 1024 * 1024 + 1)

    resp = await client.post(
        "/api/video/uploads", files={"image": ("big.png", oversized, "image/png")}
    )

    assert resp.status_code == 400
    detail = resp.json()["detail"]
    assert detail["code"] == "upload_too_large"


async def test_upload_accepts_jpg_jpeg_and_webp(client):
    for filename, fmt, content_type in [
        ("photo.jpg", "JPEG", "image/jpeg"),
        ("photo.jpeg", "JPEG", "image/jpeg"),
        ("photo.webp", "WEBP", "image/webp"),
    ]:
        buf = io.BytesIO()
        Image.new("RGB", (5, 5), color=(0, 255, 0)).save(buf, format=fmt)
        resp = await client.post(
            "/api/video/uploads", files={"image": (filename, buf.getvalue(), content_type)}
        )
        assert resp.status_code == 201, f"{filename} failed: {resp.text}"
        assert resp.json()["content_type"] == content_type
