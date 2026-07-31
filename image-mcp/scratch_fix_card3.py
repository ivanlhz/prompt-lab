"""Regenera solo la tarjeta 03 (consentimiento) del hilo MCP: el rotulo salio
duplicado y entrecomillado. Refuerzo: una sola linea, sin comillas."""

import asyncio

from image_mcp.providers import generate_gemini
from image_mcp.server import _save_image, _log_generation
from image_mcp.pricing import estimate_cost

MODEL = "gemini-3-pro-image-preview"

PROMPT = (
    "Editorial conceptual photograph-illustration, cinematic, premium, moody, NOT a UI "
    "infographic slide, NOT a diagram. Deep near-black background, near-monochrome dark "
    "palette with a SINGLE acid lime-green accent color (#c6f24e) as the only vivid color. "
    "Strong directional studio lighting, shallow depth of field, lots of negative space. "
    "Vertical composition. "
    "A human hand emerging from darkness about to press one of two large physical "
    "brushed-metal buttons on a pedestal: the left button is unlit dark glass, the right "
    "one glows warm acid lime-green. Above them floats a translucent glass card with a "
    "clean permissions list etched into it, unreadable small text. Cinematic tension of "
    "an explicit choice. At the very bottom there is EXACTLY ONE single line of bold clean "
    "sans-serif white text that reads exactly: AUTORIZAR O DENEGAR — written WITHOUT "
    "quotation marks, appearing exactly once in the whole image, no other text anywhere. "
    "Spelling must be exact."
)


async def main() -> None:
    res = await generate_gemini(
        prompt=PROMPT, model=MODEL, aspect_ratio="4:5", image_size="2K"
    )
    cost = estimate_cost("gemini", MODEL, res.meta)
    path = _save_image(
        res.image_data, res.image_format, "03-consentimiento",
        "threads-mcp-tutorial/03-consentimiento-v2",
    )
    _log_generation(
        path, kind="generate", prompt=PROMPT, provider="gemini", model=MODEL,
        params={"aspect_ratio": "4:5", "image_size": "2K"}, meta=res.meta, cost=cost,
    )
    print(f"03-v2 -> {path}  (coste~${cost.get('cost_usd')})")


if __name__ == "__main__":
    asyncio.run(main())
