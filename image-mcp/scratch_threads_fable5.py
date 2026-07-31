"""Imagen(es) conceptuales para acompañar el post de Threads sobre Fable 5.

Nano Banana Pro (gemini-3-pro-image-preview). Editorial, no slide de infografia.
Metafora: muro caotico de reglas que se disuelve en una unica tarjeta limpia.
"""

import asyncio

from image_mcp.providers import generate_gemini
from image_mcp.server import _save_image, _log_generation
from image_mcp.pricing import estimate_cost
from image_mcp.config import config

MODEL = "gemini-3-pro-image-preview"

CONCEPTS = [
    (
        "th-a-muro-a-tarjeta",
        "Editorial conceptual illustration, cinematic and premium, NOT a UI infographic "
        "slide. Left two-thirds: a towering, chaotic, overwhelming wall of hundreds of "
        "overlapping paper sticky notes, index cards and torn rulebook pages, pinned with "
        "red string connecting them, cold desaturated blue-gray, cluttered and stressful. "
        "The clutter visually funnels and dissolves toward the right into calm empty dark "
        "space, where a SINGLE clean glowing card floats, warm amber light, crisp and "
        "minimal, with a tiny blinking terminal cursor on it. Strong directional lighting, "
        "shallow depth of field, dramatic contrast between chaos and calm. Near the top, one "
        "short bold clean sans-serif line of text reads exactly: 'MAS CAPAZ, MENOS REGLAS'. "
        "Spelling must be exact. Vertical composition. Deep near-black background, single "
        "warm amber accent, otherwise near-monochrome.",
    ),
    (
        "th-b-manual-vs-chip",
        "Editorial still-life photograph, dramatic studio lighting, premium and minimal, NOT "
        "an infographic. On a dark textured surface: on the left a massive, thick, overstuffed "
        "instruction manual bursting with hundreds of tabbed pages and paperclips, dog-eared "
        "and chaotic, cool gray tones. On the right, alone in negative space, a single small "
        "sleek glowing microchip emitting soft warm amber light, calm and powerful. The "
        "contrast tells the story: less is more. Cinematic shallow depth of field, moody, "
        "high-end. One short bold sans-serif caption at the bottom reads exactly: 'MAS "
        "POTENTE. MENOS INSTRUCCIONES.' Spelling must be exact. Vertical composition, deep "
        "near-black palette with a single amber accent.",
    ),
]


async def one(name: str, prompt: str) -> str:
    res = await generate_gemini(
        prompt=prompt,
        model=MODEL,
        aspect_ratio="4:5",
        image_size="2K",
    )
    cost = estimate_cost("gemini", MODEL, res.meta)
    path = _save_image(res.image_data, res.image_format, name, f"threads-fable5/{name}")
    _log_generation(
        path, kind="generate", prompt=prompt, provider="gemini", model=MODEL,
        params={"aspect_ratio": "4:5", "image_size": "2K"}, meta=res.meta, cost=cost,
    )
    return f"{name} -> {path}  (coste~${cost.get('cost_usd')})"


async def main() -> None:
    (config.OUTPUT_DIR / "threads-fable5").mkdir(parents=True, exist_ok=True)
    results = await asyncio.gather(*(one(n, p) for n, p in CONCEPTS))
    for r in results:
        print(r)


if __name__ == "__main__":
    asyncio.run(main())
