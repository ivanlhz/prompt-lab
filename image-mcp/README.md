# 🎨 image-mcp

Servidor **MCP** para crear y editar imágenes, y generar **vídeo**, con
**Gemini (Nano Banana / Veo)**, **OpenAI (gpt-image)**, **fal.ai** y **PiAPI**
directamente desde **Claude Code**.

- 🖼️ `generate_image` — text-to-image
- ✏️ `edit_image` — edición con imágenes de referencia
- 📋 `list_image_providers` — providers, modelos y parámetros
- 🎬 `video_generate` / `video_status` — vídeo en dos fases (no bloqueante)
- 💲 `video_list_models` — modelos de vídeo con precio por segundo
- 🗂️ `video_list_tasks` — tasks de vídeo registrados (persisten en disco)
- 🔌 Standalone: no necesita el backend de `prompt-lab` corriendo
- 🔐 Reutiliza automáticamente las claves de `../backend/.env`

## 🎬 Vídeo

Generación en dos fases: `video_generate` valida, **estima el coste antes de
gastar** (guardarraíl `max_cost` + techo global `IMAGE_MCP_VIDEO_MAX_COST`,
default $2) y devuelve un `task_id` al instante; `video_status(task_id)` hace
como máximo 1 request y **descarga el MP4 a `output/videos/`** en cuanto está
listo (Gemini borra sus vídeos a los 2 días; fal los retiene 7 o más; PiAPI no
lo documenta). Cada generación queda en `output/generations.jsonl` con
`kind="video"`, coste estimado y coste real (el real solo lo expone PiAPI).

### Precios (jul-2026, USD por segundo de clip)

| Provider | Modelo | 480p | 720p | 1080p | Duraciones | Audio |
|----------|--------|------|------|-------|------------|-------|
| gemini | `veo-3.1-lite-generate-preview` (default) | — | $0.05 | $0.08 | 4/6/8s | siempre |
| gemini | `veo-3.1-fast-generate-preview` | — | $0.10 | $0.12 (4k $0.30) | 4/6/8s | siempre |
| gemini | `veo-3.1-generate-preview` | — | $0.40 | $0.40 (4k $0.60) | 4/6/8s | siempre |
| fal | `fal-ai/ltx-2.3/text-to-video/fast` (default) | — | — | $0.06 (1440p $0.12, 2160p $0.24) | 6-20s | opcional |
| fal | `fal-ai/ltx-2/text-to-video/fast` ⚠️ deprecado 2026-08-15 | — | — | $0.04 | 6-20s | opcional |
| piapi | `seedance-2-fast` (default) | $0.08 | $0.16 | — | 4-15s | opcional |
| piapi | `seedance-2` | $0.10 | $0.20 | $0.50 | 4-15s | opcional |
| piapi | `seedance-2-mini` | $0.07 | $0.14 | — | 4-15s | opcional |

La tabla vive versionada en `image_mcp/data/video_pricing.json` (fecha en
`updated`); se puede sobreescribir sin tocar código con la env
`IMAGE_MCP_VIDEO_PRICING_FILE`. Los precios caducan rápido: re-verifícalos en
las fuentes de `source_note` antes de fiarte.

### Flujo recomendado

1. **Borradores**: Veo 3.1 Lite (`gemini`, $0.05/s 720p con audio nativo) o
   LTX-2.3 Fast (`fal`, $0.06/s 1080p, clips de hasta 20s).
2. **Render final barato**: Seedance 2 vía PiAPI pidiendo `resolution="720p"`
   explícito (el default es 480p por coste). ⚠️ Colas de HORAS entre las 09:00
   y las 15:00 GMT: el task sobrevive, consulta `video_status` más tarde.

### Variables de entorno de vídeo

| Variable | Para qué |
|----------|----------|
| `GEMINI_API_KEY` | Veo (la misma de imágenes) |
| `FAL_KEY` | fal.ai (crear en fal.ai/dashboard/keys) |
| `PIAPI_KEY` | PiAPI; si no existe se usa `PYAPI_API_KEY` (la del backend) |
| `IMAGE_MCP_VIDEO_MAX_COST` | techo de coste por generación en USD (default 2.0) |
| `IMAGE_MCP_VIDEO_PRICING_FILE` | JSON externo que sobreescribe la tabla de precios |

### Prueba de integración manual

```powershell
cd image-mcp
.\tests\test-video-integration.ps1              # los 3 providers, ~1 USD
.\tests\test-video-integration.ps1 -Provider gemini
```

## Instalación rápida

```bash
cd image-mcp
uv sync --native-tls
claude mcp add image-mcp -s local -- uv run --native-tls --directory "$PWD" image-mcp
claude mcp list   # debe mostrar: image-mcp ... ✔ Connected
```

Luego, en Claude Code:

> «Crea una imagen hiperrealista de una mujer de 25 años pelirroja sin pecas.»

👉 **Guía completa paso a paso: [TUTORIAL.md](./TUTORIAL.md)**
