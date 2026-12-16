import asyncio
from types import SimpleNamespace
from unittest.mock import MagicMock

import pytest
from google.genai import types

from app.providers.base import ProviderConfig
from app.providers.gemini import GeminiProvider


@pytest.fixture(autouse=True)
def _clave_ficticia(monkeypatch):
    monkeypatch.setattr("app.providers.gemini.settings.GEMINI_API_KEY", "clave-ficticia")


def _config(model: str, params: dict) -> ProviderConfig:
    return ProviderConfig(model=model, normalized_params=params, extra_params={})


def test_available_models_incluye_nano_banana_3_y_los_previos():
    models = GeminiProvider().available_models
    assert "gemini-nano-banana-3" in models
    assert "gemini-2.5-flash-image" in models
    assert "gemini-3-pro-image-preview" in models
    assert "gemini-3.1-flash-image-preview" in models


def test_cliente_usa_v1beta_y_timeout_de_300s(monkeypatch):
    monkeypatch.setattr("app.providers.gemini.settings.GEMINI_API_BASE_URL", "")
    options = GeminiProvider()._client._api_client._http_options
    assert options.api_version == "v1beta"
    assert options.timeout >= 300000


def test_cliente_conserva_base_url_personalizada(monkeypatch):
    monkeypatch.setattr(
        "app.providers.gemini.settings.GEMINI_API_BASE_URL", "https://proxy.example.com"
    )
    options = GeminiProvider()._client._api_client._http_options
    assert options.base_url.startswith("https://proxy.example.com")
    assert options.api_version == "v1beta"
    assert options.timeout >= 300000


def test_image_size_8k_llega_a_image_config():
    provider = GeminiProvider()
    inline = SimpleNamespace(data=b"img", mime_type="image/png")
    response = SimpleNamespace(
        candidates=[
            SimpleNamespace(
                content=SimpleNamespace(parts=[SimpleNamespace(inline_data=inline)]),
                finish_reason=None,
            )
        ],
        usage_metadata=None,
    )
    provider._client = MagicMock()
    provider._client.models.generate_content.return_value = response

    asyncio.run(
        provider.process(
            None,
            "un gato",
            _config("gemini-nano-banana-3", {"image_size": "8K", "aspect_ratio": "1:8"}),
        )
    )

    sent = provider._client.models.generate_content.call_args.kwargs["config"]
    assert isinstance(sent.image_config, types.ImageConfig)
    assert sent.image_config.image_size == "8K"
    assert sent.image_config.aspect_ratio == "1:8"
