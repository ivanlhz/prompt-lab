# Investigación: APIs de generación de vídeo IA (jul-2026)

> Objetivo: sustituir/complementar Higgsfield (caro, suscripción, sin API self-serve)
> por APIs más baratas, integrándolas en este MCP como `generate_video`.
> Estado: **IMPLEMENTADO el 2026-07-31** (tools `video_generate`/`video_status`/
> `video_list_models`/`video_list_tasks`; plan ejecutado: `VIDEO_PLAN.md`).
>
> ⚠️ CORRECCIONES sobre esta investigación, verificadas el 2026-07-31 en la implementación:
> - Los model IDs de Veo llevan sufijo: es `veo-3.1-lite-generate-preview`, no `veo-3.1-lite`.
> - fal: LTX-2 Fast ($0.04/s) se depreca el 2026-08-15; el default implementado es
>   LTX-2.3 Fast a $0.06/s en 1080p (LTX no tiene 720p; duración mínima 6s).
> - Seedance: se implementó vía PiAPI (decisión de Iván, jul-2026), no BytePlus;
>   `seedance-2-fast` cuesta $0.08/s en 480p y $0.16/s en 720p, coste real expuesto
>   en puntos (10M puntos = $1). Colas de horas de 09:00 a 15:00 GMT (doc oficial).
> - Sora/OpenAI descartado: la API se discontinúa el 2026-09-24.
> Los precios vigentes viven en `image_mcp/data/video_pricing.json` (con fecha).

## Conclusión ejecutiva

- **Caballo de batalla recomendado: Veo 3.1 Lite vía Gemini API** — $0.05/s 720p
  ($0.25 el clip de 5s), CON audio nativo, calidad ELO 1091 (casi-Veo). Ventaja
  clave: este MCP ya usa `google-genai` y ya hay `GEMINI_API_KEY` → cero
  dependencias nuevas para la Fase 1.
- **Calidad top (Seedance 2.0, nº1 del arena ELO 1224): ir a la API oficial de
  ByteDance (BytePlus ModelArk)**, no a fal — cuesta ~la mitad en 720p/1080p.
- **Higgsfield no tiene modelos propios**: revende Kling/Veo/Seedance con
  suscripción y créditos que caducan (~90 días). Solo es competitivo en 4K nativo
  con el plan Ultra Y quemando todos los créditos.
- **4K nativo es caro en todas partes** ($8.60–15.55 el clip de 10s). Estrategia:
  generar 1080p + upscaler de vídeo.

## Precios verificados (páginas oficiales, jul-2026)

### Genéricos (clip 5s 720p, text-to-video)

| Modelo/API | $/s | Clip 5s | Audio | ELO arena | Fuente |
|---|---|---|---|---|---|
| Veo 3.1 Lite (Gemini API) | 0.05 (0.08 en 1080p) | **$0.25** | Sí | 1091 | ai.google.dev/gemini-api/docs/pricing |
| Veo 3.1 Fast | 0.10 | $0.50 | Sí | — | ídem |
| Veo 3.1 | 0.40 | $2.00 | Sí | 1096 | ídem |
| Sora 2 (OpenAI) | 0.10 (batch 0.05) | $0.50 | Sí | — | developers.openai.com/api/docs/pricing |
| Runway gen4_turbo | 0.05 | $0.25 | No | — | docs.dev.runwayml.com/guides/pricing |
| Wan 2.5 (fal) | 0.05 | $0.25 | No | ~1104 (2.7) | fal.ai/pricing |
| LTX-2 Fast (fal) | 0.04 (1080p) | $0.20 | — | — | fal.ai (semi-verificado) |
| Kling 2.5 Turbo Pro (fal) | — | $0.35 | — | — | fal.ai/models/fal-ai/kling-video/v2.5-turbo/pro |
| Kling 3.0 Pro (fal) | 0.112 (0.168 con audio) | $0.56 | Opcional | 1110 | fal.ai/models/fal-ai/kling-video/v3/pro |
| Luma Ray3.2 | — | $0.30 | — | — | lumalabs.ai/api/pricing |

### Seedance 2.0 en detalle (facturación por tokens: tokens = ancho×alto×fps24×seg/1024)

| Proveedor | Tarifa | 5s 720p | 10s 720p | 10s 1080p | 10s 4K |
|---|---|---|---|---|---|
| **BytePlus (API oficial)** ⚠️semi-verif. | $7/M tok 720p, $7.7/M 1080p, Fast $5.6/M (con vídeo input: $4.3/$4.7/$3.3) | **$0.76** | **$1.51** | $3.74 | ~$15 (tarifa 4K sin publicar) |
| fal.ai (verificado) | $0.014/1k tok ≤1080p; $0.008/1k 4K → $0.3034/s 720p, $0.682/s 1080p; Fast $0.2419/s | $1.52 | $3.03 | $6.82 | $15.55 |
| Higgsfield ⚠️no verif. (web JS) | créditos: ~25cr/5s 720p, 260cr/10s 4K; Ultra $99/3000cr=$0.033/cr, Plus $34/700cr | $0.83 (Ultra) | $1.98 (Ultra) | — | $8.60 (Ultra) / $12.60 (Plus) |
| Freepik/Magnific (verificado) | cr/segundo: 720p 280, 1080p 700, 4K 1400, Fast720p 235, Mini720p 140; Premium €12/mes anual=240K cr/año → €0.0006/cr. **Créditos duran 1 año** | ~€0.84 | ~€1.68 | ~€4.20 | ~€8.40 |
| OpenArt ⚠️confirmado por Iván (UI: 1200cr/3 gen) | 400 cr por vídeo 5s 720p; Essential $14/4000cr=$0.0035/cr; Wonder $240/106K=$0.0023 | $1.40 (Essential) | $2.80 | — | — |
| Atlas Cloud ⚠️no verif. (blog propio) | $0.081/s fast, $0.10/s estándar | $0.50 | $1.00 | — | — |
| EvoLink / Kie.ai / WaveSpeed / PiAPI | "desde $0.045/s" etc. — resellers descuento, sin verificar, posible enrutado por API china | — | — | — | — |

- Audio incluido sin coste extra en Seedance (fal y oficial).
- Endpoints fal: `bytedance/seedance-2.0/{text-to-video,image-to-video,reference-to-video}` (+`/fast`, +`/mini`).
- BytePlus regala 2M tokens al alta (~1 clip 4K gratis). Doc: docs.byteplus.com/en/docs/ModelArk/2191775 (tabla solo visible en consola/JS).
- Calidad (Artificial Analysis Video Arena T2V): Seedance 2.0 1224 > Wan 2.7 ~1104-1160 > Kling 3.0 Pro 1110 > Veo 3.1 1096 > Veo 3.1 Lite 1091.

## Plan de integración en image-mcp (pendiente; pasar a features.json antes de implementar)

1. **Fase 1 — Veo (Gemini API)**: `video_providers.py` con `generate_video_gemini()`
   usando `client.models.generate_videos()` (operación long-running → polling ~10s,
   timeout ~5min, descargar MP4). Tool `generate_video(prompt, provider, model,
   image_path?, duration_seconds, resolution, aspect_ratio, negative_prompt, filename)`.
   Modelos: `veo-3.1-lite` (default), `veo-3.1-fast`, `veo-3.1`. i2v con imagen
   generada por el propio MCP = patrón Higgsfield a fracción de coste.
2. **Fase 2 — Pricing/logging**: tarifa por segundo en `pricing.py` (nuevo modo junto
   al de tokens); reutilizar `_log_generation` con `kind="video"` (mismo
   generations.jsonl + sidecar junto al .mp4).
3. **Fase 3 — Seedance vía BytePlus ModelArk** (no fal: mitad de precio). Requiere
   alta en BytePlus + API key. Alternativa premium secundaria: Kling 3.0 Pro vía fal
   (`fal-client`, FAL_KEY).
4. **Fase 4 — Verificación**: clip real por provider; criterios: MP4 reproducible,
   i2v funciona, coste estimado ±10% del dashboard, polling con timeout sin colgar el MCP.
   Coste de validar todo: <$2.

## Incógnitas abiertas

- Tarifa 4K oficial de BytePlus (solo visible dentro de la consola ModelArk).
- Precio del endpoint `seedance-2.0/mini` en fal (posible punto dulce barato).
- Precio/modelo de upscalers de vídeo (fal u otros) para la ruta 1080p→4K.
- Higgsfield: créditos exactos por modelo no verificables (web JS; datos de terceros may-2026).
- Magnific/Freepik tiene API propia — ¿expone Seedance vía API? Sin mirar.

## Assets generados con esta investigación

- `output/comparativa-precios-seedance-vertical.jpg` (9:16, Seedance 10s por plataforma)
- `output/carousel-precios-seedance-01.jpg` y `-02.jpg` (4:5, serie de 2: 720p vs 4K)
- Aprendizaje del propio MCP: Gemini image rechaza prompts que contienen la palabra
  "carousel"/"slide" (finish_reason=OTHER); reformular como "two-image series".
