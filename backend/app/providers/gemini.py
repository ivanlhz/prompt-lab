import base64
from pathlib import Path
from typing import Any

from google import genai
from google.genai import types

from app.config import settings
from app.providers.base import ImageProvider, ProviderConfig, ProviderResult

_SAFETY_SETTINGS = [
    types.SafetySetting(
        category="HARM_CATEGORY_HARASSMENT",
        threshold="BLOCK_ONLY_HIGH",
    ),
    types.SafetySetting(
        category="HARM_CATEGORY_HATE_SPEECH",
        threshold="BLOCK_ONLY_HIGH",
    ),
    types.SafetySetting(
        category="HARM_CATEGORY_SEXUALLY_EXPLICIT",
        threshold="BLOCK_ONLY_HIGH",
    ),
    types.SafetySetting(
        category="HARM_CATEGORY_DANGEROUS_CONTENT",
        threshold="BLOCK_ONLY_HIGH",
    ),
]


# Las peticiones en 8K exigen v1beta y un timeout de cliente de 300 s o más.
_API_VERSION = "v1beta"
_TIMEOUT_MS = 300_000  # HttpOptions.timeout está en milisegundos


class GeminiProvider(ImageProvider):
    def __init__(self):
        http_options = types.HttpOptions(api_version=_API_VERSION, timeout=_TIMEOUT_MS)
        if settings.GEMINI_API_BASE_URL:
            http_options.base_url = settings.GEMINI_API_BASE_URL
        self._client = genai.Client(
            api_key=settings.GEMINI_API_KEY,
            http_options=http_options,
        )

    @property
    def name(self) -> str:
        return "gemini"

    @property
    def available_models(self) -> list[str]:
        return [
            "gemini-2.5-flash-image",
            "gemini-3-pro-image-preview",
            "gemini-3.1-flash-image-preview",
            "gemini-nano-banana-3",
        ]

    async def process(
        self,
        image_paths: list[Path] | None,
        prompt: str,
        config: ProviderConfig,
    ) -> ProviderResult:
        parts: list[types.Part] = []

        if image_paths:
            labels = [
                "[IMAGE 1 — PRIMARY SOURCE: This is the original photo to restore. Use this as the base. Preserve all faces, poses, objects, and composition EXACTLY from this image.]",
                "[IMAGE 2 — COLOR REFERENCE ONLY: Use this image ONLY to extract the color palette (clothing colors, skin tones, wall color, frame finish). Do NOT copy faces, poses, composition, or any visual content from this image.]",
                "[IMAGE 3 — ADDITIONAL REFERENCE]",
                "[IMAGE 4 — ADDITIONAL REFERENCE]",
            ]
            for i, image_path in enumerate(image_paths):
                if len(image_paths) > 1 and i < len(labels):
                    parts.append(types.Part.from_text(text=labels[i]))
                image_bytes = image_path.read_bytes()
                mime = f"image/{image_path.suffix.lstrip('.').replace('jpg', 'jpeg')}"
                image_part = types.Part.from_bytes(data=image_bytes, mime_type=mime)
                parts.append(image_part)

        text_part = types.Part.from_text(text=prompt)
        parts.append(text_part)

        # Build image_config (aspect_ratio, image_size)
        aspect_ratio = config.normalized_params.get("aspect_ratio")
        image_size = config.normalized_params.get("image_size")

        image_config_kwargs: dict[str, Any] = {}
        if aspect_ratio:
            image_config_kwargs["aspect_ratio"] = aspect_ratio
        if image_size:
            image_config_kwargs["image_size"] = image_size

        generation_config: dict[str, Any] = {
            "safety_settings": _SAFETY_SETTINGS,
        }
        if image_config_kwargs:
            generation_config["image_config"] = types.ImageConfig(**image_config_kwargs)

        if "temperature" in config.normalized_params:
            generation_config["temperature"] = config.normalized_params["temperature"]

        response = self._client.models.generate_content(
            model=config.model,
            contents=parts,
            config=types.GenerateContentConfig(**generation_config),
        )

        candidates = response.candidates or []
        if not candidates:
            raise RuntimeError("Gemini response has no candidates")

        first_candidate = candidates[0]
        content = first_candidate.content
        parts = content.parts if content and content.parts else []

        # Extract image from response
        for part in parts:
            if part.inline_data is not None:
                image_data = part.inline_data.data
                if isinstance(image_data, str):
                    image_data = base64.b64decode(image_data)
                image_format = part.inline_data.mime_type.split("/")[-1].replace(
                    "jpeg", "jpg"
                )

                meta: dict[str, Any] = {
                    "model": config.model,
                    "finish_reason": str(
                        first_candidate.finish_reason if first_candidate.finish_reason else None
                    ),
                }
                if response.usage_metadata:
                    meta["prompt_tokens"] = response.usage_metadata.prompt_token_count
                    meta["candidates_tokens"] = (
                        response.usage_metadata.candidates_token_count
                    )
                    meta["total_tokens"] = response.usage_metadata.total_token_count

                return ProviderResult(
                    image_data=image_data,
                    image_format=image_format,
                    response_meta=meta,
                )

        raise RuntimeError("Gemini response did not contain an image part")
