"""Carrusel 'Agentic OS' con gpt-image-2, formato vertical, estilo neón rosa/púrpura."""

import asyncio

from image_mcp.providers import generate_openai
from image_mcp.server import _save_image, _log_generation
from image_mcp.pricing import estimate_cost
from image_mcp.config import config

# Sistema de diseño extraído de la imagen de referencia del usuario.
STYLE = (
    "Vertical portrait infographic slide for a social media carousel, modern tech style. "
    "Near-black background (#08060c). Neon accent palette: hot magenta-pink (#ff2d78) and "
    "electric purple/violet (#a855f7), with subtle cyan-blue glow on card borders. "
    "Top-left a small rounded pill badge with a pink outline and a sparkle icon reading "
    "'CARRUSEL PRACTICO' in pink. Bold rounded sans-serif typography; some words in white "
    "and key words highlighted in pink. Rounded glassmorphic cards with softly glowing "
    "purple/blue borders and drop shadow. Checklist bullets use small filled purple circles "
    "with a white check. Generous spacing, premium neon dark UI, clean and legible. "
    "A bottom rounded pill banner with a pink glowing border and a shield icon. "
    "Bottom-left a small pill page indicator and a row of progress dots with the active ones "
    "in pink. Spelling MUST be exact. Text in Spanish. "
)

SLIDES = [
    (
        "g2-slide-1-portada",
        STYLE
        + "COVER slide. Top pill badge 'CARRUSEL PRACTICO'. Big title on two lines: first line "
        "white 'Que es un' and second line pink 'Agentic OS'. Below a subtitle in light gray "
        "reading 'El sistema operativo de los agentes de IA'. A central rounded card with a "
        "glowing purple brain-chip icon. Bottom-left page indicator pill '1/5' and 5 progress "
        "dots with the first in pink.",
    ),
    (
        "g2-slide-2-vs",
        STYLE
        + "Numbered title: pink '1.' then white 'App tradicional vs Agentic OS'. Two rounded "
        "glassmorphic cards side by side. LEFT card header 'APP TRADICIONAL' with a small app "
        "icon; checklist: 'Tu haces cada paso', 'Clic a clic', 'Sin memoria'. RIGHT card header "
        "'AGENTIC OS' with a spark icon; checklist: 'Planifica solo', 'Usa tus herramientas', "
        "'Recuerda el contexto'. Bottom pink pill banner with shield icon reading 'Delegas el "
        "objetivo, no los pasos.' Bottom-left '2/5' with progress dots, second in pink.",
    ),
    (
        "g2-slide-3-bucle",
        STYLE
        + "Numbered title: pink '2.' then white 'El bucle agentico'. One wide rounded "
        "glassmorphic card containing a horizontal 4-step flow with arrows between steps, each "
        "step a small purple circle icon with a label below, labeled exactly: 'PERCIBIR', "
        "'RAZONAR', 'ACTUAR', 'APRENDER'. Bottom pink pill banner with shield icon reading "
        "'Repite el ciclo hasta cumplir el objetivo.' Bottom-left '3/5' with progress dots, "
        "third in pink.",
    ),
    (
        "g2-slide-4-piezas",
        STYLE
        + "Numbered title: pink '3.' then white 'Las 4 piezas clave'. Two rounded glassmorphic "
        "cards side by side. LEFT card header 'CEREBRO' with a brain icon; checklist: 'Modelo "
        "LLM', 'Memoria'. RIGHT card header 'MANOS' with a gear icon; checklist: 'Herramientas "
        "(MCP)', 'Orquestacion'. Bottom pink pill banner with shield icon reading 'Sin "
        "herramientas, un agente solo habla.' Bottom-left '4/5' with progress dots, fourth in "
        "pink.",
    ),
    (
        "g2-slide-5-cierre",
        STYLE
        + "CLOSING slide. Big bold centered statement, white with the last two words in pink: "
        "'El futuro no se usa. Se delega.' Below, a rounded card with smaller text 'Guarda este "
        "carrusel y sigueme para mas sobre IA y agentes.' A bottom pink pill banner with a "
        "bookmark icon reading 'GUARDAR  ·  SEGUIR'. Bottom-left page indicator '5/5' and 5 "
        "progress dots all in pink.",
    ),
]


async def one(name: str, prompt: str) -> str:
    res = await generate_openai(
        prompt=prompt,
        model="gpt-image-2",
        image_size="1024x1536",  # vertical
        quality="high",
        output_format="png",
    )
    cost = estimate_cost("openai", "gpt-image-2", res.meta)
    path = _save_image(res.image_data, res.image_format, name, f"carousel-gpt2/{name}")
    _log_generation(
        path, kind="generate", prompt=prompt, provider="openai",
        model="gpt-image-2",
        params={"image_size": "1024x1536", "quality": "high", "output_format": "png"},
        meta=res.meta, cost=cost,
    )
    return f"{name} -> {path}  (coste≈${cost.get('cost_usd')})"


async def main() -> None:
    (config.OUTPUT_DIR / "carousel-gpt2").mkdir(parents=True, exist_ok=True)
    results = await asyncio.gather(*(one(n, p) for n, p in SLIDES))
    for r in results:
        print(r)


if __name__ == "__main__":
    asyncio.run(main())
