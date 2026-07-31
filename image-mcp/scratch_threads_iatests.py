"""Imagenes editoriales para el hilo de Threads (EN) del experimento ia-tests:
Fable 5 (Claude Code) vs GPT 5.6 SOL (Codex), mismo prompt, misma landing.

Nano Banana Pro (gemini-3-pro-image-preview). Editorial, texto minimo y exacto.
Estetica: la de la landing del experimento (near-black #0C0C0C, steel-blue ink,
un camino naranja vs un camino azul).
"""

import asyncio

from image_mcp.providers import generate_gemini
from image_mcp.server import _save_image, _log_generation
from image_mcp.pricing import estimate_cost
from image_mcp.config import config

MODEL = "gemini-3-pro-image-preview"
OUT = "threads-iatests"

CONCEPTS = [
    (
        "ia-1-two-roads",
        "Editorial conceptual illustration, cinematic, premium, minimal. Deep near-black "
        "background (#0C0C0C). Two glowing light trails start from the same single point at "
        "the bottom and travel upward to the SAME glowing minimalist website wireframe at the "
        "top: the left trail is warm burnt-orange and goes straight and clean; the right "
        "trail is steel-blue and takes two visible zigzag detours before arriving. Both "
        "trails end at the identical destination. Subtle depth of field, elegant long-exposure "
        "light-painting look, near-monochrome except the two accent colors. At the top, one "
        "short bold clean sans-serif headline reads exactly: 'SAME PROMPT, TWO ROADS'. Below "
        "the wireframe, a small clean caption reads exactly: '24.5 = 24.5'. Spelling must be "
        "exact. Vertical composition, lots of negative space, no other text.",
    ),
    (
        "ia-2-the-difference",
        "Editorial still-life photograph, dramatic studio lighting, premium, minimal, deep "
        "near-black background. Two objects side by side on a dark matte surface: on the "
        "left, a single clean architectural blueprint roll standing upright, lit with a warm "
        "burnt-orange rim light, pristine. On the right, the same kind of blueprint roll but "
        "surrounded by two red correction pens and scattered eraser shavings, lit with a "
        "cooler steel-blue light. The story: one arrived finished, the other needed rework. "
        "Cinematic shallow depth of field, high-end product-photography look. One short bold "
        "sans-serif caption at the bottom reads exactly: 'ZERO FIXES VS TWO FIXES'. Spelling "
        "must be exact. Vertical composition, near-monochrome with the two accent colors only.",
    ),
    (
        "ia-3-the-lesson",
        "Editorial conceptual illustration, cinematic, premium, minimal. Deep near-black "
        "background. Center: an elegant old-fashioned brass balance scale in dramatic "
        "spotlight. On the left pan: a small neat stack of glowing warm-orange tokens or "
        "coins. On the right pan: a glowing steel-blue pocket watch. The scale is perfectly "
        "level, both pans at the same height. Moody rim lighting, shallow depth of field, "
        "near-monochrome with only the orange and blue accents. One short bold clean "
        "sans-serif headline near the top reads exactly: 'TOKENS ARE CHEAP'. A second short "
        "line below it reads exactly: 'YOUR TIME IS NOT'. Spelling must be exact. Vertical "
        "composition, generous negative space, no other text.",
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
    path = _save_image(res.image_data, res.image_format, name, f"{OUT}/{name}")
    _log_generation(
        path, kind="generate", prompt=prompt, provider="gemini", model=MODEL,
        params={"aspect_ratio": "4:5", "image_size": "2K"}, meta=res.meta, cost=cost,
    )
    return f"{name} -> {path}  (coste~${cost.get('cost_usd')})"


async def main() -> None:
    (config.OUTPUT_DIR / OUT).mkdir(parents=True, exist_ok=True)
    results = await asyncio.gather(*(one(n, p) for n, p in CONCEPTS))
    for r in results:
        print(r)


if __name__ == "__main__":
    asyncio.run(main())
