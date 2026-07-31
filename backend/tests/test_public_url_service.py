"""Tests de app/services/public_url_service.py (F-020, seccion 4.1 punto 16).

Este modulo es el helper compartido extraido de app/providers/pyapi.py: la
prueba de que "no se duplica" es que pyapi.py ya no define su propia
_upload_to_cloudinary (ver test_pyapi_provider_uses_shared_helper).
"""

from __future__ import annotations

import httpx
import pytest
import respx

from app.config import settings
from app.services import public_url_service

_UPLOAD_URL = "https://api.cloudinary.com/v1_1/demo-cloud/image/upload"


@pytest.fixture(autouse=True)
def _cloudinary_config(monkeypatch):
    monkeypatch.setattr(settings, "CLOUDINARY_CLOUD_NAME", "demo-cloud")
    monkeypatch.setattr(settings, "CLOUDINARY_API_KEY", "demo-key")
    monkeypatch.setattr(settings, "CLOUDINARY_API_SECRET", "demo-secret")
    monkeypatch.setattr(settings, "CLOUDINARY_FOLDER", "prompt-lab")


@respx.mock
async def test_upload_to_cloudinary_returns_secure_url(tmp_path):
    respx.post(_UPLOAD_URL).mock(
        return_value=httpx.Response(200, json={"secure_url": "https://res.cloudinary.com/x.png"})
    )
    image_path = tmp_path / "ref.png"
    image_path.write_bytes(b"\x89PNG\r\n\x1a\nfake-bytes")

    url = await public_url_service.upload_to_cloudinary(image_path)

    assert url == "https://res.cloudinary.com/x.png"


@respx.mock
async def test_upload_to_cloudinary_failure_raises_runtimeerror(tmp_path):
    respx.post(_UPLOAD_URL).mock(return_value=httpx.Response(400, text="bad request"))
    image_path = tmp_path / "ref.png"
    image_path.write_bytes(b"\x89PNG\r\n\x1a\nfake-bytes")

    with pytest.raises(RuntimeError, match="Cloudinary upload failed"):
        await public_url_service.upload_to_cloudinary(image_path)


async def test_get_public_url_without_credentials_raises_actionable_error(monkeypatch, tmp_path):
    monkeypatch.setattr(settings, "CLOUDINARY_CLOUD_NAME", "")
    monkeypatch.setattr(settings, "CLOUDINARY_API_KEY", "")
    monkeypatch.setattr(settings, "CLOUDINARY_API_SECRET", "")
    image_path = tmp_path / "ref.png"
    image_path.write_bytes(b"\x89PNG\r\n\x1a\nfake-bytes")

    with pytest.raises(RuntimeError, match="CLOUDINARY_CLOUD_NAME"):
        await public_url_service.get_public_url(image_path)


@respx.mock
async def test_get_public_url_delegates_to_cloudinary_when_configured(tmp_path):
    respx.post(_UPLOAD_URL).mock(
        return_value=httpx.Response(200, json={"secure_url": "https://res.cloudinary.com/y.png"})
    )
    image_path = tmp_path / "ref.png"
    image_path.write_bytes(b"\x89PNG\r\n\x1a\nfake-bytes")

    url = await public_url_service.get_public_url(image_path)

    assert url == "https://res.cloudinary.com/y.png"


def test_pyapi_provider_uses_shared_helper():
    """No duplicacion: app.providers.pyapi ya no define su propio uploader,
    importa el mismo upload_to_cloudinary de este modulo."""
    import app.providers.pyapi as pyapi_module

    assert not hasattr(pyapi_module.PyApiProvider, "_upload_to_cloudinary")
    assert pyapi_module.upload_to_cloudinary is public_url_service.upload_to_cloudinary
