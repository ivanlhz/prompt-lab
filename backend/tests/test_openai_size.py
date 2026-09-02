"""Normalizacion de `size` del provider OpenAI.

gpt-image-2 admite resoluciones arbitrarias (lados multiplos de 16, aspecto
entre 1:3 y 3:1); gpt-image-1 solo las tres medidas estandar.
"""

from __future__ import annotations

import pytest

from app.providers.openai import (
    _normalize_size,
    _size_from_aspect_ratio,
    supports_custom_size,
)


def test_standard_sizes_survive_for_both_models():
    for model in ("gpt-image-1", "gpt-image-2"):
        assert _normalize_size("1024x1024", model) == "1024x1024"
        assert _normalize_size("1536x1024", model) == "1536x1024"
        assert _normalize_size("1024x1536", model) == "1024x1536"
        assert _normalize_size("auto", model) == "auto"


def test_presets_are_still_tolerated():
    assert _normalize_size("1K", "gpt-image-2") == "1024x1024"
    assert _normalize_size("portrait", "gpt-image-2") == "1024x1536"
    assert _normalize_size(None, "gpt-image-2") == "auto"


def test_gpt_image_2_accepts_2048x2560():
    assert _normalize_size("2048x2560", "gpt-image-2") == "2048x2560"
    assert _normalize_size("2048X2560", "gpt-image-2") == "2048x2560"


def test_gpt_image_2_maps_4_5_aspect_ratio():
    assert _size_from_aspect_ratio("4:5", "gpt-image-2") == "2048x2560"
    assert _normalize_size("4:5", "gpt-image-2") == "2048x2560"


def test_gpt_image_1_does_not_get_4_5():
    assert _size_from_aspect_ratio("4:5", "gpt-image-1") is None
    assert _normalize_size("4:5", "gpt-image-1") == "auto"


def test_gpt_image_1_rejects_custom_size():
    with pytest.raises(RuntimeError, match="solo admite"):
        _normalize_size("2048x2560", "gpt-image-1")


@pytest.mark.parametrize(
    ("size", "error"),
    [
        ("2049x2560", "multiplos de 16"),  # lado no divisible por 16
        ("512x2048", "1:3 y 3:1"),  # aspecto 1:4, fuera de rango
        ("3856x2160", "excede el limite"),  # lado > 3840
        ("3840x2560", "excede el limite"),  # pixeles > 3840x2160
    ],
)
def test_invalid_custom_sizes_raise(size: str, error: str):
    with pytest.raises(RuntimeError, match=error):
        _normalize_size(size, "gpt-image-2")


def test_supports_custom_size_covers_snapshots():
    assert supports_custom_size("gpt-image-2")
    assert supports_custom_size("gpt-image-2-2026-04-21")
    assert not supports_custom_size("gpt-image-1")
    assert not supports_custom_size(None)
