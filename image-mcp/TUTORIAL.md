# 🎨 image-mcp — Tutorial de instalación y uso en Claude Code

Un **servidor MCP** que da a Claude Code acceso directo a la creación y edición de
imágenes con **Gemini (Nano Banana)** y **OpenAI (gpt-image)**. Pídele a Claude una
imagen en lenguaje natural y él la genera, la guarda en disco y te la enseña.

Es **standalone**: no necesitas arrancar el backend de `prompt-lab`. El MCP llama
directamente a las APIs de Gemini y OpenAI.

---

## 1. Requisitos

| Requisito | Cómo comprobarlo |
|-----------|------------------|
| [uv](https://docs.astral.sh/uv/) (gestor de Python) | `uv --version` |
| Python ≥ 3.10 (lo instala uv si falta) | `uv python list` |
| Claude Code CLI | `claude --version` |
| Una API key de Gemini y/o OpenAI | ver paso 3 |

---

## 2. Instalar las dependencias

Desde la carpeta del MCP:

```bash
cd image-mcp
uv sync --native-tls
```

> **¿Por qué `--native-tls`?** En redes con proxy/antivirus que interceptan TLS
> (muy común en Windows corporativo), uv necesita usar los certificados del
> sistema para descargar paquetes. Si tu red es "normal", `uv sync` a secas
> también vale.
>
> El propio servidor ya usa [`truststore`](https://pypi.org/project/truststore/)
> en tiempo de ejecución para confiar en la CA del sistema, así que las llamadas
> a Gemini/OpenAI funcionan aunque haya un proxy MITM. Si te diera problemas,
> puedes desactivarlo con `IMAGE_MCP_DISABLE_TRUSTSTORE=1`.

---

## 3. Configurar las API keys

Tienes **dos opciones** (elige una):

**Opción A — Reutilizar las claves del backend (recomendado en este repo).**
Si ya tienes `../backend/.env` con `GEMINI_API_KEY` / `OPENAI_API_KEY`, no hace
falta nada más: el MCP lo detecta y lo usa automáticamente.

**Opción B — .env propio del MCP.**

```bash
cp .env.example .env
# edita .env y pega tus claves
```

Orden de búsqueda de claves: variables de entorno del sistema → `IMAGE_MCP_ENV_FILE`
→ `image-mcp/.env` → `../backend/.env`.

Consigue las claves en:
- **Gemini:** <https://aistudio.google.com/apikey>
- **OpenAI:** <https://platform.openai.com/api-keys>

---

## 4. Registrar el MCP en Claude Code

Un único comando (ajusta la ruta absoluta a tu máquina):

```bash
claude mcp add image-mcp -s local -- uv run --native-tls --directory "C:/Users/ivanl/develop/2026/prompt-lab/image-mcp" image-mcp
```

- `-s local` → disponible solo en este proyecto. Usa `-s user` para tenerlo en
  **todos** tus proyectos.
- Todo lo que va tras `--` es el comando que arranca el servidor.

Comprueba que conecta:

```bash
claude mcp list
```

Debe aparecer:

```
image-mcp: uv run --native-tls --directory .../image-mcp image-mcp - ✔ Connected
```

> Reinicia la sesión de Claude Code (o ábrela de nuevo) para que cargue las
> herramientas del MCP.

### Alternativa: registro por archivo `.mcp.json`

Si prefieres versionar la config en el repo, crea `.mcp.json` en la raíz del
proyecto:

```json
{
  "mcpServers": {
    "image-mcp": {
      "command": "uv",
      "args": [
        "run", "--native-tls",
        "--directory", "C:/Users/ivanl/develop/2026/prompt-lab/image-mcp",
        "image-mcp"
      ]
    }
  }
}
```

---

## 5. Usarlo

Habla con Claude Code en lenguaje natural. Ejemplos:

> **«Crea una imagen de una mujer de unos 25 años, pelirroja, hiperrealista y sin
> pecas, en formato vertical.»**

> **«Genera con OpenAI en 1024x1536 y calidad alta un retrato de un gato astronauta.»**

> **«Edita `output/redhead.png` para que lleve una chaqueta de cuero.»**

Claude elegirá la herramienta adecuada. Las imágenes se guardan en
`image-mcp/output/` (o en `IMAGE_MCP_OUTPUT_DIR`) y Claude te devuelve la ruta.

### Herramientas expuestas

| Herramienta | Qué hace |
|-------------|----------|
| `list_image_providers` | Lista providers, modelos, parámetros y si tienen la API key configurada. |
| `generate_image` | Text-to-image. |
| `edit_image` | Transforma/edita una o varias imágenes de referencia según un prompt. |
| `list_generations` | Muestra el historial de imágenes generadas (prompt, provider, modelo, ruta). |

### Parámetros principales de `generate_image` / `edit_image`

| Parámetro | Providers | Valores | Default |
|-----------|-----------|---------|---------|
| `prompt` | ambos | Descripción de la imagen (obligatorio). | — |
| `provider` | ambos | `gemini` · `openai`. | `gemini` |
| `model` | ambos | Ver "Modelos" abajo. Si se omite → **modelo recomendado (el mejor)**. | mejor del provider |
| `aspect_ratio` | ambos | `1:1`, `4:5`, `16:9`, `9:16`… | gemini `1:1` |
| `image_size` | ambos | Gemini: `1K`/`2K`/`4K`. OpenAI: `1024x1024`/`1536x1024`/`1024x1536`/`auto`; `gpt-image-2` acepta además cualquier `ANCHOxALTO` con lados múltiplos de 16 y aspecto 1:3–3:1, p.ej. `2048x2560` (4:5). | gemini `2K`, openai `1024x1024` |
| `quality` | OpenAI | `low`/`medium`/`high`/`auto`. | `high` |
| `background` | OpenAI | `transparent`/`opaque`/`auto`. | — |
| `output_format` | OpenAI | `png`/`jpeg`/`webp`. | `png` |
| `temperature` | Gemini | `0.0`–`1.0`. | — |
| `filename` | ambos | Nombre de archivo opcional. | autogenerado |
| `image_paths` | ambos (`edit_image`) | Lista de rutas a imágenes de referencia. | — |

### Modelos disponibles (mejor → peor)

- **Gemini:** `gemini-3-pro-image-preview` ⭐ (default, mejor calidad y texto) ·
  `gemini-3.1-flash-image-preview` (equilibrio) · `gemini-2.5-flash-image` (rápido/barato)
- **OpenAI:** `gpt-image-2` ⭐ (default) · `gpt-image-1`

> **Elección de modelo y calidad.** Por defecto el MCP usa el **mejor** modelo y
> **alta resolución/calidad**, no el más barato. Si quieres priorizar velocidad o
> coste, pídelo explícitamente (p.ej. *«usa gemini-2.5-flash-image en 1K»*).
> Para redes sociales, indica el `aspect_ratio` del destino (Threads/Instagram
> suelen ser `4:5` o `9:16`). Un `model` inválido devuelve error con la lista de
> modelos válidos.

---

### Trazabilidad: prompt, parámetros, coste y log

Cada generación queda registrada automáticamente (no se pierde el prompt):

- **Sidecar JSON** junto a cada imagen: `<imagen>.png.json` con el prompt
  completo, provider, modelo, parámetros, imágenes de referencia, **coste estimado**
  y metadatos.
- **Log central append-only**: `output/generations.jsonl` (una línea por imagen,
  incluye `cost_usd`).
- **Herramienta `list_generations`**: pídele a Claude *«enséñame el historial de
  imágenes generadas»* y verás las últimas con su prompt, ruta, **coste** y el
  **coste total acumulado**.

#### 💰 Coste por imagen

Cada resultado incluye el coste estimado, p.ej.:

```
Coste (estimado): $0.1446 USD [tokens in/out: 12/1205]
```

Se calcula a partir de los **tokens de uso** que devuelve cada API por sus tarifas
públicas (jul-2026), no de un precio plano. Órdenes de magnitud típicos por imagen:

| Modelo | Coste aprox. |
|--------|-------------|
| `gemini-2.5-flash-image` | ~$0.039 |
| `gemini-3.1-flash-image-preview` | ~$0.06–0.10 |
| `gemini-3-pro-image-preview` | ~$0.13–0.24 |
| `gpt-image-1` (high, 1024²) | ~$0.19 |
| `gpt-image-2` (high, 1024²) | ~$0.21 |

> ⚠️ Son **estimaciones** y pueden desactualizarse. Para ajustarlas, crea un JSON
> con las tarifas (mismo formato que `image_mcp/pricing.py`) y apunta a él con la
> variable `IMAGE_MCP_PRICING_FILE`. Fuentes:
> [OpenAI](https://developers.openai.com/api/docs/pricing) ·
> [Gemini](https://ai.google.dev/gemini-api/docs/pricing).

```
output/
├── generations.jsonl                 # log central de todas las generaciones
└── carousel/
    ├── slide-1-portada.png
    ├── slide-1-portada.png.json       # prompt + params de esa imagen
    └── ...
```

Así siempre puedes reproducir o retocar un resultado partiendo de su prompt exacto.

### 🎬 Vídeo: generación en dos fases

La generación de vídeo tarda de minutos a horas, así que funciona distinto a las
imágenes: **ninguna tool bloquea esperando el resultado**.

1. `video_generate(...)` valida los parámetros, **estima el coste antes de gastar**
   (con guardarraíl `max_cost` + techo global `IMAGE_MCP_VIDEO_MAX_COST`, default $2)
   y lanza la generación. Devuelve un `task_id` al instante.
2. `video_status(task_id)` consulta el estado (1 request como máximo). Cuando el
   clip está listo lo **descarga automáticamente** a `output/videos/` (importante:
   Gemini borra el vídeo de su servidor a los 2 días) y lo registra en
   `generations.jsonl` con `kind="video"` y su coste.
3. `video_list_models()` lista modelos y precios por segundo (tabla versionada con
   fecha en `image_mcp/data/video_pricing.json`).
4. `video_list_tasks()` recupera task_ids antiguos: el estado persiste en
   `output/video-tasks/` y sobrevive a reinicios del MCP.

Ejemplo de conversación:

> **Tú:** «Genera un vídeo de 5 segundos de un barquito de papel navegando bajo la
> lluvia, con el modelo más barato.»
>
> **Claude:** llama a `video_generate(prompt=..., provider="gemini")` y te responde
> con el task_id y el coste estimado ($0.30, Veo Lite ajusta 5s a 6s).
>
> **Tú (un rato después):** «¿Está ya el vídeo?»
>
> **Claude:** llama a `video_status(task_id="vid_...")`, descarga el MP4 y te da la
> ruta local y el coste.

Providers disponibles (precios jul-2026, ver `video_list_models` para el detalle):

| Provider | Modelo default | Precio | Para qué |
|----------|----------------|--------|----------|
| `gemini` (default) | `veo-3.1-lite-generate-preview` | $0.05/s 720p, audio incluido | borradores con audio, 4/6/8s |
| `fal` | `fal-ai/ltx-2.3/text-to-video/fast` | $0.06/s 1080p | borradores largos (6-20s), model id parametrizable |
| `piapi` | `seedance-2-fast` | $0.08/s 480p ($0.16/s 720p) | render final barato, 4-15s |

> ⚠️ PiAPI/Seedance sufre **colas de horas entre las 09:00 y las 15:00 GMT**: un
> task en `queued` mucho tiempo NO es un error, el task_id aguanta y se puede
> consultar al día siguiente.

### Ejemplo: generar un carrusel para Threads

`scratch_carousel.py` es un ejemplo real que genera un carrusel de 5 slides sobre
"Agentic OS" con estilo consistente. Sirve como plantilla para hacer series de
imágenes por código:

```bash
uv run --native-tls python scratch_carousel.py
```

> Nota sobre el **texto dentro de las imágenes**: los modelos de imagen (Gemini y
> OpenAI) a veces cometen erratas ortográficas. Para textos críticos, revisa cada
> slide y regenera el que falle (el prompt queda guardado en su sidecar).

## 6. Probarlo sin Claude Code (opcional)

Prueba end-to-end del protocolo MCP con el cliente incluido:

```bash
uv run --native-tls python tests/mcp_client_test.py
```

Arranca el servidor por stdio, lista las herramientas y genera una imagen.

---

## 7. Problemas frecuentes

| Síntoma | Solución |
|---------|----------|
| `CERTIFICATE_VERIFY_FAILED` al descargar paquetes | Usa `uv sync --native-tls`. |
| `CERTIFICATE_VERIFY_FAILED` al llamar a la API | El servidor usa `truststore`; asegúrate de tener la CA del proxy en el almacén del sistema. No pongas `IMAGE_MCP_DISABLE_TRUSTSTORE=1`. |
| `⚠️ falta la API key` en `list_image_providers` | Falta `GEMINI_API_KEY` / `OPENAI_API_KEY` en el entorno o en un `.env`. |
| `image-mcp` no aparece en `claude mcp list` | Revisa la ruta absoluta del `--directory` y que `uv` esté en el PATH. |
| Gemini devuelve «no devolvió imagen (finish_reason=...)» | El prompt fue bloqueado por seguridad; reformúlalo. |
| No aparecen las herramientas en el chat | Reinicia la sesión de Claude Code tras registrar el MCP. |

---

## 8. Estructura del proyecto

```
image-mcp/
├── pyproject.toml            # dependencias y entry point `image-mcp`
├── .env.example             # plantilla de claves
├── TUTORIAL.md              # este archivo
├── image_mcp/
│   ├── config.py            # carga de .env + truststore
│   ├── providers.py         # lógica Gemini y OpenAI
│   └── server.py            # servidor MCP (FastMCP) y herramientas
├── tests/
│   └── mcp_client_test.py   # prueba end-to-end del protocolo MCP
└── output/                  # imágenes generadas (se crea sola)
```
