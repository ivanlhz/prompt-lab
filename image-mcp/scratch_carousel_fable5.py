"""Carrusel 'Prompting Claude Fable 5' con gpt-image-2.

Identidad visual: 'manual de operación / panel de instrumentos'.
Fondo tinta casi negro, acento ambar-senal, tarjetas tipo panel con borde hairline.
Basado en la guia de Anthropic 'Prompting Claude Fable 5'.
"""

import asyncio

from image_mcp.providers import generate_openai
from image_mcp.server import _save_image, _log_generation
from image_mcp.pricing import estimate_cost
from image_mcp.config import config

STYLE = (
    "Vertical portrait infographic slide for a technical social media carousel, "
    "'operating manual / instrument panel' aesthetic. Deep near-black ink background "
    "(#0E1117) with a faint control-panel grid. Warm off-white text (#ECE7DE). "
    "Single accent color: signal amber-orange (#F2A44B) used sparingly for key words, "
    "a small glowing status dot, and progress dots; a muted sage green (#7FB88A) only "
    "for check/verify marks. Bold rounded grotesque sans-serif headline typography, "
    "most words off-white and one or two key words in amber. A rounded rectangular "
    "panel card with a thin hairline border (subtle amber glow on the left edge). "
    "Top-left a small rounded pill badge with an amber outline and a tiny signal-dot "
    "icon reading 'FABLE 5  ·  FIELD MANUAL'. Generous spacing, premium, calm, highly "
    "legible dark technical UI. Bottom-left a small pill page indicator and a row of 9 "
    "progress dots with the active ones in amber. Spelling MUST be exact. Text in Spanish. "
)

SLIDES = [
    (
        "f5-1-portada",
        STYLE
        + "COVER slide. Top pill badge 'FABLE 5  ·  FIELD MANUAL'. Big title on two lines: "
        "first line off-white 'Como pedirle a', second line amber 'Claude Fable 5'. Below, "
        "a subtitle in light gray: '7 patrones de la guia oficial de Anthropic'. A central "
        "rounded panel card containing a small glowing amber terminal/chip icon. Bottom-left "
        "page indicator pill '1 / 9' and 9 progress dots with the first in amber.",
    ),
    (
        "f5-2-actua",
        STYLE
        + "Numbered label small amber '01' then off-white eyebrow 'TURNOS MAS LARGOS'. Big "
        "headline off-white with one amber word: 'Actua cuando puedas actuar'. A rounded panel "
        "card with short body text: 'Las tareas dificiles corren durante minutos. Evita que el "
        "modelo sobre-planifique.' Below, a small dark terminal chip with amber monospace text "
        "'da una recomendacion, no un catalogo'. Bottom-left '2 / 9' with 9 progress dots, "
        "second in amber.",
    ),
    (
        "f5-3-esfuerzo",
        STYLE
        + "Numbered label small amber '02' then off-white eyebrow 'NIVELES DE ESFUERZO'. Big "
        "headline off-white with amber word: 'El esfuerzo es el dial principal'. A rounded panel "
        "card with three rows, each a small amber monospace tag and a label: row 1 tag 'high' "
        "text 'por defecto'; row 2 tag 'xhigh' text 'lo mas exigente'; row 3 tag 'low' text "
        "'trabajo rutinario'. Bottom-left '3 / 9' with 9 progress dots, third in amber.",
    ),
    (
        "f5-4-instruccion",
        STYLE
        + "Numbered label small amber '03' then off-white eyebrow 'SEGUIMIENTO DE INSTRUCCIONES'. "
        "Big headline off-white with amber words: 'Una regla breve gana a una lista'. A rounded "
        "panel card with short body text: 'Ya no enumeras cada comportamiento. Una sola "
        "instruccion corta basta para dirigirlo.' Bottom-left '4 / 9' with 9 progress dots, "
        "fourth in amber.",
    ),
    (
        "f5-5-evidencia",
        STYLE
        + "Numbered label small amber '04' then off-white eyebrow 'FUNDAMENTA EL PROGRESO'. Big "
        "headline off-white with amber word: 'Sin evidencia no hay avance'. A rounded panel card "
        "with short body text: 'En tareas largas, que contraste cada afirmacion con un resultado "
        "real de herramienta.' A small sage-green check mark icon. Bottom-left '5 / 9' with 9 "
        "progress dots, fifth in amber.",
    ),
    (
        "f5-6-subagentes",
        STYLE
        + "Numbered label small amber '05' then off-white eyebrow 'SUBAGENTES EN PARALELO'. Big "
        "headline off-white with amber word: 'Delega y sigue trabajando'. A rounded panel card "
        "showing a simple diagram: one central amber node with three thin lines branching to "
        "three smaller purple-gray circle nodes. Short caption below: 'Comunicacion asincrona, "
        "no bloqueante.' Bottom-left '6 / 9' with 9 progress dots, sixth in amber.",
    ),
    (
        "f5-7-memoria",
        STYLE
        + "Numbered label small amber '06' then off-white eyebrow 'SISTEMA DE MEMORIA'. Big "
        "headline off-white with amber word: 'Deja que anote sus lecciones'. A rounded panel "
        "card styled like a small markdown note with a title line and two bullet lines; short "
        "caption: 'Una leccion por archivo, con un resumen de una linea arriba.' Bottom-left "
        "'7 / 9' with 9 progress dots, seventh in amber.",
    ),
    (
        "f5-8-promesa",
        STYLE
        + "Numbered label small amber '07' then off-white eyebrow 'NO PARES EN UNA PROMESA'. Big "
        "headline off-white with amber words: 'Haz el trabajo, no lo anuncies'. A rounded panel "
        "card with short body text: 'Si tu ultimo parrafo es un plan o un ''ya lo hago'', "
        "ejecutalo ahora con herramientas.' Bottom-left '8 / 9' with 9 progress dots, eighth "
        "in amber.",
    ),
    (
        "f5-9-cierre",
        STYLE
        + "CLOSING slide. Big bold centered statement, off-white with the last two words in "
        "amber: 'Un modelo mas fuerte pide menos instrucciones'. Below, a rounded panel card "
        "with smaller text: 'Empieza por tu tarea mas dificil. Verifica con subagentes de "
        "contexto fresco.' A bottom amber pill banner with a small bookmark icon reading "
        "'GUARDAR  ·  SEGUIR'. Small gray source line 'Fuente: Anthropic — Prompting Claude "
        "Fable 5'. Bottom-left page indicator '9 / 9' and 9 progress dots all in amber.",
    ),
]


async def one(name: str, prompt: str) -> str:
    res = await generate_openai(
        prompt=prompt,
        model="gpt-image-2",
        image_size="1024x1536",
        quality="high",
        output_format="png",
    )
    cost = estimate_cost("openai", "gpt-image-2", res.meta)
    path = _save_image(res.image_data, res.image_format, name, f"carousel-fable5/{name}")
    _log_generation(
        path, kind="generate", prompt=prompt, provider="openai",
        model="gpt-image-2",
        params={"image_size": "1024x1536", "quality": "high", "output_format": "png"},
        meta=res.meta, cost=cost,
    )
    return f"{name} -> {path}  (coste~${cost.get('cost_usd')})"


async def main() -> None:
    (config.OUTPUT_DIR / "carousel-fable5").mkdir(parents=True, exist_ok=True)
    results = await asyncio.gather(*(one(n, p) for n, p in SLIDES))
    for r in results:
        print(r)


if __name__ == "__main__":
    asyncio.run(main())
