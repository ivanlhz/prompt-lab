"""Regen unica: trophy-silver salio en perspectiva 3/4; los otros dos trofeos
son frontales. Se refuerza la frontalidad y simetria."""

import asyncio

from image_mcp.providers import generate_gemini
from image_mcp.server import _save_image, _log_generation
from image_mcp.pricing import estimate_cost

MODEL = "gemini-3-pro-image-preview"

PROMPT = (
    "The entire background is completely uniform pure black (#000000), edge to edge, "
    "dark moody scene. Absolutely no white, no light gray, no checkerboard pattern. "
    "A silver futuristic achievement badge: hexagonal medal of dark silver metal with "
    "glowing cool silver circuit engravings. PERFECTLY FRONTAL straight-on flat view, "
    "the hexagon perfectly symmetrical and centered, absolutely no 3D rotation, no "
    "perspective tilt, no side angle, like a flat icon. Single object, no other "
    "elements, no floor, no text. Dark futuristic videogame UI asset with neon glow."
)


async def main() -> None:
    res = await generate_gemini(prompt=PROMPT, model=MODEL, aspect_ratio="1:1", image_size="1K")
    cost = estimate_cost("gemini", MODEL, res.meta)
    path = _save_image(res.image_data, res.image_format, "trophy-silver", "chronogrid/trophy-silver-v3")
    _log_generation(
        path, kind="generate", prompt=PROMPT, provider="gemini", model=MODEL,
        params={"aspect_ratio": "1:1", "image_size": "1K"}, meta=res.meta, cost=cost,
    )
    print(f"OK trophy-silver -> {path} (~${cost.get('cost_usd')})")


if __name__ == "__main__":
    asyncio.run(main())
