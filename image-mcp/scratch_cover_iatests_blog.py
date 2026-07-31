"""Cover 16:9 para el post del blog claude-vs-gpt-coste-real (ivanlopezdev.es).

Nano Banana Pro (gemini-3-pro-image-preview). Editorial, texto minimo y exacto.
Estetica del experimento: near-black #0C0C0C, trail naranja (directo) vs trail
azul acero (con desvios), mismo destino. Dos candidatas, se elige una.
"""

import asyncio

from image_mcp.providers import generate_gemini
from image_mcp.server import _save_image, _log_generation
from image_mcp.pricing import estimate_cost
from image_mcp.config import config

MODEL = "gemini-3-pro-image-preview"
OUT = "cover-iatests-blog"

CONCEPTS = [
    (
        "cover-a-two-roads",
        "Editorial conceptual illustration, cinematic, premium, minimal. Deep near-black "
        "background (#0C0C0C). Wide horizontal composition. Two glowing light trails start "
        "from the same single point on the LEFT edge and travel horizontally to the SAME "
        "glowing minimalist website wireframe on the RIGHT side: the upper trail is warm "
        "burnt-orange and goes straight and clean; the lower trail is steel-blue and takes "
        "two visible zigzag detours before arriving. Both trails end at the identical "
        "destination. Elegant long-exposure light-painting look, subtle depth of field, "
        "near-monochrome except the two accent colors. One short bold clean sans-serif "
        "headline in the upper area reads exactly: 'MISMO PROMPT, DOS CAMINOS'. Spelling "
        "must be exact, Spanish text with no accent marks needed. Generous negative space, "
        "no other text anywhere.",
    ),
    (
        "cover-b-price-tags",
        "Editorial still-life photograph, dramatic studio lighting, premium, minimal, deep "
        "near-black background (#0C0C0C). Wide horizontal composition. Two elegant paper "
        "price tags hanging from thin strings, side by side under a single spotlight on a "
        "dark matte surface: the left tag is large and lit with cold steel-blue light, the "
        "right tag is clearly smaller and lit with warm burnt-orange light. High-end "
        "product-photography look, cinematic shallow depth of field, near-monochrome with "
        "only the two accent colors. The large left tag shows exactly the text '10x'. The "
        "small right tag shows exactly the text '1,8x'. Spelling and digits must be exact, "
        "decimal comma exactly as written. No other text anywhere. Generous negative space.",
    ),
]


async def one(name: str, prompt: str) -> str:
    res = await generate_gemini(
        prompt=prompt,
        model=MODEL,
        aspect_ratio="16:9",
        image_size="2K",
    )
    cost = estimate_cost("gemini", MODEL, res.meta)
    path = _save_image(res.image_data, res.image_format, name, f"{OUT}/{name}")
    _log_generation(
        path, kind="generate", prompt=prompt, provider="gemini", model=MODEL,
        params={"aspect_ratio": "16:9", "image_size": "2K"}, meta=res.meta, cost=cost,
    )
    return f"{name} -> {path}  (coste~${cost.get('cost_usd')})"


async def main() -> None:
    (config.OUTPUT_DIR / OUT).mkdir(parents=True, exist_ok=True)
    results = await asyncio.gather(*(one(n, p) for n, p in CONCEPTS))
    for r in results:
        print(r)


if __name__ == "__main__":
    asyncio.run(main())
