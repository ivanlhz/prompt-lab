# PLAN: Seccion de generacion de video en Prompt Lab

> Autor: techlead (Opus 5), 2026-07-31. Orquestacion: Fable 5. Features: F-018..F-021 en
> agent-os\features.json. Este fichero es la fuente de verdad del contrato API y del reparto
> de tareas. Los devs NO se desvian de aqui sin apuntarlo en su informe para el techlead.

## 0. Hallazgos verificados por el techlead (cambian decisiones del dossier previo)

| Incognita | Resultado verificado | Fuente |
|---|---|---|
| fal LTX-2.3 `end_image_url` | CONFIRMADO. El schema `Ltx23ImageToVideoFastInput` expone `image_url`, `end_image_url`, `prompt`, `duration`, `resolution`, `aspect_ratio`, `fps`, `generate_audio`. `end_image_url` es opcional, acepta data URI: "generates a transition video between start and end frames" | OpenAPI de fal: https://fal.ai/api/openapi/queue/openapi.json?endpoint_id=fal-ai/ltx-2.3/image-to-video/fast |
| PiAPI `mode` (gap: el adaptador no lo envia) | CONFIRMADO el gap y su arreglo. `input.mode` admite exactamente `text_to_video`, `first_last_frames`, `omni_reference`. i2v con 1 imagen es `first_last_frames` con `image_urls` de 1 elemento; first+last es el mismo modo con 2 | https://piapi.ai/docs/seedance-api/seedance-2 |
| Discrepancia de precio LTX ($0.04 vs $0.06) | La tabla local es correcta. $0.04/s era la tarifa anterior al 2026-04-01; la vigente para LTX-2.3 fast 1080p es $0.06/s (1440p $0.12, 2160p $0.24). No se toca `video_pricing.json`, solo se añade la nota de fecha | tarifas fal jul-2026 |
| SDK google-genai y `last_frame` | Sin riesgo. `types.GenerateVideosConfig` YA tiene `last_frame` en google-genai 1.63.0 (la que declara backend/pyproject.toml). No hace falta bump | introspeccion local del venv |
| Veo: que modelos aceptan `last_frame` | Solo `veo-3.1-generate-preview` y `veo-3.1-fast-generate-preview`. Lite NO (doc oficial; los resellers dicen lo contrario y mienten). Se codifica en los specs y se rechaza en backend antes de llamar | docs Gemini API |

Consecuencia: ninguna verificacion pagada bloquea la implementacion. Las llamadas reales son gate de merge (las hace Fable o Ivan, nunca los devs).

## 1. Decision arquitectonica

### 1.1 Portar, no importar (decidido: PORTAR a `backend/app/video/`)

1. `image_mcp/config.py` es una clase evaluada en import time que carga su propio `.env`; el backend tiene un singleton `settings` que `/api/settings` recarga in-place. Con path dependency, una `FAL_KEY` guardada desde la UI no llegaria nunca a los adaptadores sin reiniciar el proceso. Portando, los adaptadores leen `app.config.settings` EN CADA LLAMADA y la clave entra en caliente.
2. `VideoTask` (filesystem) esta en la firma de los tres adaptadores (`status(task)`, `result(task, dest)`). Portando se sustituye por la fila SQLAlchemy con los mismos nombres de atributo.
3. `image_mcp` ejecuta `truststore.inject_into_ssl()` y `load_dotenv` en import time, y `video_tools.py` arrastra `mcp`. Nada de eso debe entrar en un proceso FastAPI.
4. Precedente del repo: los providers de imagen del backend ya duplican image-mcp en lugar de importarlo.
5. Coste acotado: ~800 lineas ya testeadas y sus tests vienen con ellas.

Deuda aceptada y mitigada: dos copias de la tabla de precios y de los specs. Mitigacion obligatoria: cabecera en `backend/app/video/pricing.py` y en `image-mcp/image_mcp/video_pricing.py` apuntandose mutuamente ("si tocas un precio aqui, tocalo tambien en X").

### 1.2 Persistencia: tabla SQLAlchemy `video_tasks` (se descarta el filesystem store)

`VideoTask` de image-mcp usado como ESQUEMA DE DATOS, no como almacenamiento. Tabla creada con `Base.metadata.create_all` (sin Alembic, como el resto). F-018 crea el juego COMPLETO de columnas (incluidas `source_image_path` y `last_image_path`, que solo usan F-020/F-021) para que las features siguientes no necesiten migraciones ni toquen `database.py`.

Columnas: `task_id` (PK, `vid_YYYYMMDD-HHMMSS_6hex`), `mode`, `provider`, `model`, `status`, `title`, `prompt`, `negative_prompt`, `params` (JSON), `normalization_notes` (JSON), `native` (JSON), `cost_estimate` (JSON), `cost_actual` (JSON), `source_image_path`, `last_image_path`, `source_image_public_url`, `video_path`, `provider_video_url`, `error`, `error_code`, `poll_count`, `next_poll_at`, `submitted_at`, `created_at`, `updated_at`, `completed_at`, `expires_at_hint`, `duration_ms`, `is_mock`.

### 1.3 Durabilidad: submit inline, polling en worker de fondo

- `POST /api/video/tasks` valida, normaliza, estima, aplica guardarrail, persiste la fila y HACE EL SUBMIT DENTRO DEL REQUEST (1 a 3 segundos). El usuario ve el error de clave o parametros al instante y nunca hay doble submit.
- El polling vive en `video_worker.py`, arrancado en el `lifespan`. El estado esta en SQLite: el reinicio de uvicorn no pierde nada; al arrancar, el worker recoge las tasks no terminales y sigue.
- Reconciliacion al arrancar: fila en `queued` SIN `native` y con mas de 5 minutos de antiguedad se marca `failed` con `error_code=submit_interrupted`. NUNCA se reintenta un submit automaticamente (riesgo de doble cobro).
- Backoff por task: 5s los primeros 60s, luego 15s hasta 10 min, luego 30s, tope 60s. Timeout duro `VIDEO_TASK_TIMEOUT_MINUTES` (default 180) a `failed`.

### 1.4 Donde viven los MP4 y como se sirven

- `DATA_DIR/videos/<task_id>/result.mp4`. `data/` ya esta en `.gitignore`.
- Imagenes de entrada: `DATA_DIR/videos/uploads/<image_id>.<ext>`.
- Ruta unica `GET /api/video/file/{path:path}` con `FileResponse` (soporta Range, imprescindible para `<video>` con seek). Rooteada en `settings.videos_dir` con validacion anti path traversal (`Path.resolve().is_relative_to(videos_dir)`).

### 1.5 FAL_KEY en settings

`FAL_KEY` se añade a `config.py`, `_SECRET_FIELDS`, `_EXPOSED_FIELDS`, `SettingsResponse`, `SettingsUpdate` y `backend/.env.example`. Los adaptadores leen `settings.FAL_KEY` en el momento de la llamada, no en import: un PATCH de settings surte efecto sin reiniciar (`build_adapter(provider)` construye por nombre bajo demanda).

### 1.6 Guardarrail de coste (obligatorio, dos niveles)

1. Por generacion: `VIDEO_MAX_COST_USD` (default 2.0). El `max_cost_usd` del body solo puede ENDURECER el techo. Si la estimacion lo supera: 400 `cost_guard_exceeded` sin llamar a la API y sin crear la fila.
2. Presupuesto diario: `VIDEO_DAILY_BUDGET_USD` (default 10.0). Suma de `cost_estimate.cost_usd` de las tasks creadas en las ultimas 24 h. Si se supera: 400 `daily_budget_exceeded`. Expuesto en `GET /api/video/budget`.
3. Sin tarifa registrada: si el cliente mando `max_cost_usd`, se aborta; si no, se permite con `cost_guard.warning` visible en la UI.

## 2. Features, ramas y orden de merge

Cuatro features. Todas salen de `cursor/openai-gpt-image-2-frontend`. Entradas completas con criterios de aceptacion en agent-os\features.json.

| # | Rama | Rol(es) | Depende de |
|---|---|---|---|
| F-018 | `feature/video-backend-core` | backend dev | ninguna |
| F-019 | `feature/video-ui-t2v` | diseñador (spec) + frontend dev | F-018 (solo contrato) |
| F-020 | `feature/video-image-to-video` | backend dev, luego frontend dev | F-018, F-019 |
| F-021 | `feature/video-first-last-frame` | backend dev, luego frontend dev | F-020 |

ORDEN DE MERGE ESTRICTO: F-018 -> F-019 -> F-020 -> F-021 (F-020 y F-021 tocan los mismos ficheros entre si).

Pipeline de paralelismo (worktrees):
- Fase 1: backend dev en F-018; diseñador entrega el design spec; frontend dev empieza F-019 contra el contrato de la seccion 3 (sin backend levantado). Cero solape: `backend/**` vs `frontend/**`.
- Fase 2: merge de F-018. Backend dev arranca la parte backend de F-020; frontend dev termina F-019 contra el backend real.
- Fase 3: merge de F-019. Frontend dev entra en F-020 (parte UI, sobre la rama que ya trae la parte backend); backend dev arranca la parte backend de F-021.
- Fase 4: merge de F-020. Frontend dev cierra F-021.

Regla de oro: NUNCA dos worktrees editando el mismo fichero a la vez. Dentro de F-020 y F-021 el handoff es secuencial (backend termina y commitea, luego entra frontend en la misma rama).

t2v SI entra en F-019: es el unico modo que los tres providers soportan sin plumbing extra y la vertical slice mas barata que valida toda la maquinaria compartida.

## 3. Contrato API backend <-> frontend

Prefijo `/api/video`. Errores de dominio: HTTP 400 con cuerpo `{"detail": {"code": "<codigo>", "message": "<texto para el usuario>", "context": {...}}}`. Codigos: `unknown_provider`, `unknown_model`, `invalid_resolution`, `invalid_duration`, `unsupported_mode`, `missing_image`, `provider_key_missing`, `cost_guard_exceeded`, `daily_budget_exceeded`, `no_pricing`, `submit_failed`, `public_url_unavailable`, `unsupported_image_format`, `upload_too_large`, `task_not_found`, `mock_fixture_missing`, `submit_interrupted`.

El frontend debe tolerar ademas el formato de FastAPI para errores de validacion (`detail` como array).

Timestamps: ISO-8601 sin zona, en UTC (mismo formato que `Trial.created_at`).

### 3.1 `GET /api/video/models`

```json
{
  "pricing_updated": "2026-07",
  "currency": "USD",
  "mock_enabled": true,
  "max_cost_usd": 2.0,
  "providers": [
    {
      "name": "gemini",
      "label": "Google Veo",
      "key_env": "GEMINI_API_KEY",
      "key_configured": true,
      "is_mock": false,
      "notes": "Veo 3.1 via Gemini API. Retencion estimada 2 dias.",
      "models": [
        {
          "id": "veo-3.1-lite-generate-preview",
          "label": "Veo 3.1 Lite",
          "durations": [4, 6, 8],
          "duration_range": null,
          "resolutions": ["720p", "1080p"],
          "aspect_ratios": ["16:9"],
          "default_duration": 4,
          "default_resolution": "720p",
          "default_aspect_ratio": "16:9",
          "audio_mode": "always",
          "default_audio": true,
          "supports_t2v": true,
          "supports_i2v": true,
          "supports_first_last": false,
          "first_last_forces_duration": null,
          "accepts_local_image": true,
          "forces_max_duration_at": ["1080p"],
          "forced_duration_value": 8,
          "fps_options": [],
          "default_fps": null,
          "supports_negative_prompt": true,
          "typical_wait": "segundos a pocos minutos",
          "deprecated_on": null,
          "notes": "Modelo mas barato de la familia Veo 3.1.",
          "price_per_second": { "720p": 0.05, "1080p": 0.08 },
          "unpriced_resolutions": []
        }
      ]
    }
  ]
}
```

- `duration_range` es `[min, max]` (PiAPI: `[4, 15]`) y entonces `durations` es `null`. Exactamente uno de los dos es no nulo.
- `forced_duration_value` (8 en Veo) es la duracion a la que se fuerza si `resolution` esta en `forces_max_duration_at`.
- `price_per_second` no incluye recargo de audio (hoy todos son 0.0); una resolucion sin tarifa aparece en `unpriced_resolutions` y no en `price_per_second`.
- Provider mock (solo si `mock_enabled`): `name: "mock"`, `is_mock: true`, `key_configured: true`, modelos `mock-fast` (completa en ~5s), `mock-slow` (~30s) y `mock-fail` (falla a los ~5s), todos con `price_per_second` a 0.0 y `supports_t2v/i2v/first_last: true`.

### 3.2 `POST /api/video/estimate`

Request (mismo cuerpo que el submit, sin efectos):

```json
{
  "mode": "t2v",
  "provider": "gemini",
  "model": "veo-3.1-lite-generate-preview",
  "prompt": "a red paper boat sailing across a puddle",
  "negative_prompt": null,
  "duration": 4,
  "resolution": "1080p",
  "aspect_ratio": "16:9",
  "audio": true,
  "fps": null,
  "image_id": null,
  "last_image_id": null,
  "max_cost_usd": null
}
```

Response 200:

```json
{
  "provider": "gemini",
  "model": "veo-3.1-lite-generate-preview",
  "mode": "t2v",
  "params": {
    "duration": 8,
    "resolution": "1080p",
    "aspect_ratio": "16:9",
    "audio": true,
    "fps": null,
    "negative_prompt": null
  },
  "normalization_notes": [
    "Resolucion '1080p' en veo-3.1-lite-generate-preview requiere 8s: duration 4s -> 8s."
  ],
  "cost_estimate": {
    "cost_usd": 0.64,
    "currency": "USD",
    "is_estimate": true,
    "price_per_second": 0.08,
    "duration_seconds": 8,
    "resolution": "1080p",
    "audio": true,
    "pricing_updated": "2026-07",
    "note": "Estimacion basada en tarifa publica por segundo (2026-07)."
  },
  "cost_guard": {
    "max_cost_usd": 2.0,
    "effective_ceiling_usd": 2.0,
    "would_block": false,
    "block_code": null,
    "warning": null
  },
  "budget": {
    "window_hours": 24,
    "budget_usd": 10.0,
    "spent_usd": 1.24,
    "remaining_usd": 8.76,
    "would_exceed": false
  }
}
```

`prompt` puede ir vacio en el estimate (no afecta al coste). Errores de modelo o resolucion invalidos: 400 con el envelope de la seccion 3.

### 3.3 `POST /api/video/uploads` (implementado en F-020)

`multipart/form-data`, campo `image`. Response 201:

```json
{
  "image_id": "img_20260731-171204_9f2ab1",
  "image_url": "/api/video/file/uploads/img_20260731-171204_9f2ab1.png",
  "filename": "start.png",
  "content_type": "image/png",
  "width": 1920,
  "height": 1080,
  "bytes": 482913
}
```

### 3.4 `POST /api/video/tasks`

Request: igual que 3.2 mas `"title": null` (etiqueta opcional para la lista). `image_id` obligatorio si `mode` es `i2v` o `first_last`; `last_image_id` obligatorio si `mode` es `first_last`.

Response 201: objeto VideoTaskRead completo:

```json
{
  "task_id": "vid_20260731-170302_2c64c1",
  "mode": "t2v",
  "provider": "gemini",
  "model": "veo-3.1-lite-generate-preview",
  "model_label": "Veo 3.1 Lite",
  "status": "queued",
  "title": null,
  "prompt": "a red paper boat sailing across a puddle",
  "negative_prompt": null,
  "params": { "duration": 8, "resolution": "1080p", "aspect_ratio": "16:9", "audio": true, "fps": null },
  "normalization_notes": ["Resolucion '1080p' ... duration 4s -> 8s."],
  "cost_estimate": { "cost_usd": 0.64, "currency": "USD", "is_estimate": true, "price_per_second": 0.08, "duration_seconds": 8, "resolution": "1080p", "audio": true, "pricing_updated": "2026-07", "note": "..." },
  "cost_actual": null,
  "video_url": null,
  "provider_video_url": null,
  "source_image_url": null,
  "last_image_url": null,
  "error": null,
  "error_code": null,
  "progress": null,
  "poll_count": 0,
  "is_mock": false,
  "created_at": "2026-07-31T17:03:02",
  "updated_at": "2026-07-31T17:03:02",
  "completed_at": null,
  "expires_at_hint": "2026-08-02T17:03:02",
  "duration_ms": null
}
```

`status` es uno de `"queued" | "running" | "completed" | "failed" | "expired" | "cancelled"`.
`cost_actual` cuando existe: `{"cost_usd": 0.42, "is_estimate": false, "source": "piapi.meta.usage.consume", "points": 4200000}`.

### 3.5 `GET /api/video/tasks/{task_id}/status` (payload ligero para polling)

```json
{
  "task_id": "vid_20260731-170302_2c64c1",
  "status": "running",
  "progress": null,
  "poll_count": 4,
  "updated_at": "2026-07-31T17:04:12",
  "completed_at": null,
  "video_url": null,
  "cost_actual_usd": null,
  "duration_ms": null,
  "error": null,
  "error_code": null
}
```

Cuando `status` es `completed`: `video_url` es `"/api/video/file/vid_20260731-170302_2c64c1/result.mp4"`. 404 con `task_not_found` si no existe.

### 3.6 `GET /api/video/tasks`

Query: `status` (opcional), `provider` (opcional), `mode` (opcional), `limit` (default 20, max 100), `offset` (default 0).

```json
{ "items": [ { "...VideoTaskRead..." } ], "total": 37, "limit": 20, "offset": 0 }
```

Orden: `created_at` descendente.

### 3.7 Resto

- `GET /api/video/tasks/{task_id}` -> VideoTaskRead. 404 `task_not_found`.
- `POST /api/video/tasks/{task_id}/cancel` -> 200 VideoTaskRead con `status: "cancelled"`. Solo deja de hacer polling en local (ningun provider soporta cancelacion); el aviso va en `error` ("Cancelado en local; el provider puede facturar la generacion igualmente.").
- `DELETE /api/video/tasks/{task_id}` -> 204. Borra fila y el directorio `DATA_DIR/videos/<task_id>`.
- `GET /api/video/file/{path:path}` -> `FileResponse` con soporte Range. 404 si no existe, 400 si la ruta se sale de `videos_dir`.
- `GET /api/video/budget` -> `{"window_hours": 24, "budget_usd": 10.0, "spent_usd": 1.24, "remaining_usd": 8.76, "task_count": 3}`.

### 3.8 Modo mock

Se activa con `VIDEO_MOCK_ENABLED=true` en `backend/.env`. Fixtures: `VIDEO_MOCK_FIXTURES_DIR` (default `../image-mcp/output/videos`), de donde el adaptador copia un MP4 determinista por `task_id`. Si el directorio no existe o esta vacio, la task acaba en `failed` con `error_code: "mock_fixture_missing"` y un mensaje que dice exactamente que configurar. El mock nunca hace red y siempre reporta `cost_usd: 0.0`.

## 4. Tareas por rol

### 4.1 Backend dev (Sonnet)

F-018, rama `feature/video-backend-core`. Ficheros que puede tocar: SOLO `backend/**` (mas la cabecera de dos lineas en `image-mcp/image_mcp/video_pricing.py`, excepcion autorizada).

1. Portar a `backend/app/video/`: `providers.py` (desde `image_mcp/video_providers.py`), `pricing.py` (desde `video_pricing.py`), `data/video_pricing.json` (copia literal, sin tocar precios) y `adapters/{__init__.py,_http.py,gemini_veo.py,fal.py,piapi.py}`. Sustituir `from image_mcp.config import config` por `from app.config import settings` LEYENDO DENTRO DE LAS FUNCIONES, nunca en import time. Cabecera de duplicacion en ambos pricing.
2. Sustituir el `VideoTask` del filesystem store por el modelo SQLAlchemy nuevo. Los adaptadores solo usan `task.task_id`, `task.provider`, `task.model`, `task.native`, `task.params`, `task.prompt`, `task.poll_count`: mantener esos nombres. NO portar `video_store.py` ni `video_tools.py`.
3. Nuevo `backend/app/video/adapters/mock.py`: `submit` instantaneo, `status` que devuelve `queued`/`running`/`completed` segun el tiempo transcurrido desde `submitted_at` (5s en `mock-fast`, 30s en `mock-slow`, `failed` a los 5s en `mock-fail`), `result` que copia el fixture. Registrado en `build_adapter` solo si `settings.VIDEO_MOCK_ENABLED`.
4. `backend/app/models/video_task.py` con el juego COMPLETO de columnas de 1.2, añadido a `backend/app/models/__init__.py`.
5. `backend/app/schemas/video.py`: modelos pydantic exactos de la seccion 3 (`VideoModelsResponse`, `VideoEstimateRequest`, `VideoEstimateResponse`, `VideoTaskCreate`, `VideoTaskRead`, `VideoTaskStatusRead`, `VideoTaskListResponse`, `VideoUploadResponse`, `VideoBudgetResponse`).
6. `backend/app/services/video_service.py`: `list_models()`, `estimate()`, `create_task()` (validar -> normalizar -> estimar -> guardarrail -> presupuesto diario -> persistir -> submit -> guardar `native`), `get_task()`, `list_tasks()`, `cancel_task()`, `delete_task()`, `budget()`. Lock propio de escritura (`asyncio.Lock` de modulo) siguiendo `trial_service._commit_with_lock`.
7. `backend/app/services/video_worker.py`: bucle de polling con backoff de 1.3, reconciliacion al arranque, semaforo `VIDEO_MAX_CONCURRENT_POLLS` (default 4), descarga del MP4 a `DATA_DIR/videos/<task_id>/result.mp4` al reportar `completed`, calculo de `duration_ms` (submitted_at -> completed_at), timeout duro. Arranque y parada limpia (`asyncio.CancelledError`) desde el `lifespan`.
8. `backend/app/routers/video.py`: todos los endpoints de la seccion 3 excepto `/uploads` (F-020). `POST /api/video/tasks` con `mode != "t2v"` devuelve 400 `unsupported_mode` en esta feature.
9. `backend/app/main.py`: `app.include_router(video.router)` y arranque/parada del worker en el `lifespan`.
10. `backend/app/config.py`: `FAL_KEY`, `VIDEO_MAX_COST_USD=2.0`, `VIDEO_DAILY_BUDGET_USD=10.0`, `VIDEO_MOCK_ENABLED=False`, `VIDEO_MOCK_FIXTURES_DIR`, `VIDEO_POLL_TICK_SECONDS=3`, `VIDEO_MAX_CONCURRENT_POLLS=4`, `VIDEO_TASK_TIMEOUT_MINUTES=180`, y la property `videos_dir` (`DATA_DIR / "videos"`).
11. `backend/app/routers/settings.py`: `FAL_KEY` en `_SECRET_FIELDS`, `_EXPOSED_FIELDS`, `SettingsResponse`, `SettingsUpdate` y `_read_current`.
12. `backend/app/database.py`: añadir `connect_args={"timeout": 30}` a `create_async_engine` (reduce "database is locked" con el worker escribiendo en paralelo). El directorio de videos se crea en el `lifespan`, no aqui.
13. `backend/pyproject.toml`: añadir `openai>=1.0` a `dependencies` (bug latente: hoy solo esta en requirements.txt) y `[dependency-groups] dev = ["pytest>=8.0", "pytest-asyncio>=0.24", "respx>=0.21"]` mas `[tool.pytest.ini_options] asyncio_mode = "auto"`, `testpaths = ["tests"]`. Actualizar `backend/.env.example` con las claves nuevas.
14. `backend/tests/`: `conftest.py` que fija `DATA_DIR` y `DATABASE_URL` a un directorio temporal ANTES de importar `app` (pydantic-settings lee el entorno al construir `Settings`), mas `test_video_normalize.py`, `test_video_pricing.py`, `test_video_cost_guard.py`, `test_adapter_gemini.py`, `test_adapter_fal.py`, `test_adapter_piapi.py` (portados de image-mcp/tests, adaptados a los imports nuevos), `test_video_api.py` (httpx `ASGITransport`), `test_video_worker.py` y `test_mock_provider.py`. `respx` con `assert_all_mocked=True`.

F-020 (parte backend), rama `feature/video-image-to-video`:

15. `backend/app/services/video_upload_service.py` + `POST /api/video/uploads` en `routers/video.py` (validacion de extension y tamaño con el patron de `_ext_from_filename` de `routers/experiments.py`, dimensiones con PIL que ya es dependencia).
16. `mode="i2v"` en `video_service.create_task`: resolver `image_id` a ruta, pasarla a `params["image_url"]` y, si el provider no acepta local (`accepts_local_image=False`, o sea PiAPI), subirla antes a Cloudinary reutilizando la logica de `backend/app/providers/pyapi.py` (extraer a un helper compartido `app/services/public_url_service.py`, sin duplicar).
17. Arreglar `backend/app/video/adapters/piapi.py`: enviar siempre `input.mode` (`text_to_video` sin imagen, `first_last_frames` con 1 imagen). Tests respx del payload literal.

F-021 (parte backend), rama `feature/video-first-last-frame`:

18. Añadir `supports_first_last` y `first_last_forces_duration` a `VideoModelSpec` con los valores verificados (Veo estandar y fast si, Lite no, fal si, seedance si), regla de normalizacion que fuerza 8s en Veo con nota, validacion de `last_image_id`.
19. `gemini_veo.submit`: `types.GenerateVideosConfig(..., last_frame=types.Image(...))` cuando hay imagen final. `fal.submit`: `body["end_image_url"]`. `piapi.submit`: `image_urls` de 2 elementos con `mode="first_last_frames"`.

### 4.2 Frontend dev (Sonnet)

F-019, rama `feature/video-ui-t2v`. Ficheros: SOLO `frontend/**` (y ninguno de los que toca el backend dev).

1. `frontend/src/types/video.ts`: tipos TS espejo del contrato de la seccion 3 (nombres literales).
2. `frontend/src/schemas/video.ts`: esquemas zod para validar las respuestas de `models`, `estimate`, `task` y `status`, siguiendo `src/schemas/experiment.ts`.
3. `frontend/src/api/videoClient.ts`: cliente propio. NO registrar los AbortControllers en el Set global de `api/client.ts`, con comentario explicando por que (el boton Stop llama a `cancelAllRequests()` y mataria el polling). Metodos: `listVideoModels`, `estimateVideo`, `createVideoTask`, `getVideoTask`, `getVideoTaskStatus`, `listVideoTasks`, `cancelVideoTask`, `deleteVideoTask`, `getVideoBudget`, `uploadVideoImage` (F-020) y `videoFileUrl(path)`. Parser de errores que entiende el envelope `{detail:{code,message}}` y el array de FastAPI.
4. `frontend/src/hooks/useVideoModels.ts`: carga y cachea `GET /api/video/models`, expone `modelSpec(provider, model)`, `durationOptions(spec)`, `resolutionOptions(spec)`.
5. `frontend/src/components/useVideoStudio.ts` (hook gordo, patron de `useExperimentDetail.ts`): estado del formulario, estimate con debounce de 400 ms, submit optimista, lista de tasks, polling POR TASK con backoff (2s durante 30s, 5s hasta 2 min, 10s hasta 10 min, 30s despues), pausa con `visibilitychange`, un solo request en vuelo por task, limpieza en unmount.
6. `frontend/src/components/VideoStudio.tsx`: pagina tonta que consume el hook.
7. Organismos nuevos: `organisms/VideoGenerateForm.tsx`, `organisms/VideoTaskCard.tsx` (estado, coste, `<video controls>`, descarga, borrar), `organisms/VideoTaskList.tsx` con paginacion al estilo `TRIALS_PAGE_SIZE`. Molecula `molecules/CostEstimate.tsx` (coste, desglose, notas de normalizacion, aviso de guardarrail) y `molecules/VideoStatusBadge.tsx`.
8. `frontend/src/App.tsx` (ruta `/video`), `frontend/src/components/organisms/Sidebar.tsx` (nav item "Video") y `frontend/src/components/atoms/Icons.tsx` (`IconVideo`, mismo formato: viewBox 256, `fill="currentColor"`, `aria-hidden`).
9. `frontend/src/types/index.ts` (campo `FAL_KEY` en `AppSettings`) y `frontend/src/components/Settings.tsx` (un campo de clave mas en la seccion de claves).
10. PROHIBIDO propagar la deuda de `TrialCard.tsx` e `ImageUploader.tsx`: nada de `bg-gray-*`, solo tokens `app-*`.

F-020 (parte UI): `organisms/VideoImageInput.tsx` (drag & drop con preview y borrar, tokens `app-*`, no reutilizar `ImageUploader.tsx` tal cual), selector de modo en `VideoGenerateForm.tsx`, filtrado de modelos por `supports_i2v`, miniatura en `VideoTaskCard.tsx`.

F-021 (parte UI): tercer modo "First + Last", dos `VideoImageInput` etiquetados, validacion de ambos obligatorios, aviso de los 8 segundos forzados en Veo, dos miniaturas en la tarjeta.

### 4.3 Diseñador (Opus)

Entrega UN SOLO fichero markdown, sin codigo: `frontend/VIDEO-STUDIO-DESIGN.md`, commiteado en `feature/video-ui-t2v` ANTES de que el frontend dev empiece a maquetar. Unico propietario del fichero.

Contenido obligatorio:
1. Layout de `/video`: formulario y lista (propuesta de partida: columna izquierda fija con el formulario, derecha con la galeria de tasks), responsive por debajo de 1280 px, uso de `PageHeader.Root/Title/Actions`.
2. Anatomia del formulario: orden y agrupacion de controles (provider, modelo, prompt, modo, duracion, resolucion, audio, fps, negative prompt, avanzados colapsables), que se oculta y que se deshabilita cuando el spec no lo permite, y como se comunica el motivo.
3. Bloque de coste: coste estimado, desglose (precio/segundo x segundos), `normalization_notes`, presupuesto restante del dia y estado bloqueado por guardarrail. Es el elemento con mas peso despues del prompt.
4. Tarjeta de task en sus 6 estados (`queued`, `running`, `completed`, `failed`, `expired`, `cancelled`): que se ve en cada uno, donde va el badge de mock, donde el coste real frente al estimado, y el placeholder mientras no hay video (sin saltos de layout al aparecer el `<video>`).
5. Espera larga: la generacion puede tardar horas en PiAPI. Lenguaje visual de la espera (indeterminada, no una barra falsa), que se le dice al usuario y como se le indica que puede irse de la pantalla.
6. Tokens y clases exactas: mapa de cada elemento a los tokens `app-*` existentes (`bg-app-card`, `border-app-border`, `text-app-subtext`, acento violeta `#a855f7`), radios (`rounded-xl` en tarjetas), espaciados y tamaños tipograficos. Token nuevo solo si se declara como entrada de `@theme` en `index.css` y se justifica.
7. Estados de imagen (F-020 y F-021): uno y dos uploaders, relacion visual "primera -> ultima" y estado de error de subida.
8. Microcopy EN INGLES (el resto de la UI esta en ingles): etiquetas, placeholders, textos de error por cada `code` del contrato, textos de avisos de normalizacion.
9. Accesibilidad: foco visible, `aria-label` de los controles del reproductor, contraste minimo AA sobre `#0f0f12`.

No entrega componentes ni CSS. Desviaciones del frontend dev: se apuntan en el informe y el techlead decide.

## 5. Checklist de review del techlead (gate de cada merge)

Comun: entrada de features.json cubierta criterio a criterio con evidencia; diff acotado a los ficheros asignados; cero guiones largos; sin secretos en el diff; nada de print/console.log de depuracion.

Backend: pytest en verde y cero red (assert_all_mocked); guardarrail ANTES del submit (orden validar -> estimar -> guardarrail -> persistir -> submit demostrado con test); reinicio con task mock en curso llega a completed sola; ningun adaptador lee claves en import time; Range 206 con curl; path traversal bloqueado; PATCH de FAL_KEY surte efecto sin reiniciar; la app de imagenes sigue viva; pyproject declara openai y grupo dev; payloads literales verificados contra la doc citada (PiAPI mode, fal end_image_url, Veo last_frame).

Frontend: `pnpm run build` limpio; grep de `bg-gray-|text-gray-|border-gray-` en ficheros nuevos = cero; el polling sobrevive a `api.cancelAllRequests()`; backoff real visible en Network y parada en estado terminal; `document.hidden` pausa y reanuda; sin fugas de timers al salir de `/video` (StrictMode monta y desmonta sin duplicar polls); coste visible antes de generar y boton deshabilitado con motivo cuando `would_block`; flujo E2E con mock capturado; fidelidad al design spec con desviaciones apuntadas; sin `any` ni `@ts-ignore` nuevos.

## 6. Verificaciones reales de Fable (gate de merge, nunca de los devs)

| # | Riesgo | Verificacion | Cuando | Coste |
|---|---|---|---|---|
| 1 | PiAPI i2v con mode | 1 clip seedance-2-mini 480p 4s i2v | Review de F-020 | ~$0.28 |
| 2 | fal end_image_url real | 1 clip LTX-2.3 fast i2v 1080p 6s con end_image_url | Review de F-021 | ~$0.36 |
| 3 | Veo Lite + last_frame (documentar el 400) | opcional | Review de F-021 | $0.40 opcional |
| 4 | Veo first+last exige 8s | 1 clip veo-3.1-fast 720p 8s con last_frame | Review de F-021 | ~$0.80 |
| 7 | t2v real tras el port | 1 clip veo-3.1-lite 720p 4s desde la UI | Review de F-018/F-019 | ~$0.20 |
| 8 | person_generation EU con imagen | cubierto por el clip i2v de gemini | Review de F-020 | ~$0.20 |
| 9 | Colas PiAPI 09:00-15:00 GMT | lanzar pruebas fuera de esa franja | siempre | $0 |
| 10 | Doble worker con --workers>1 | documentar en README que el worker asume un solo proceso | F-018 | $0 |

Presupuesto total de verificacion real: menos de $2.50.

Fuera de alcance (candidatos a F-022): aspect ratio 9:16, extension de video, galeria /assets unificada, unificacion de la tabla de precios entre backend e image-mcp.

Fallback decidido: si una verificacion real falla, se cambia el flag del spec (`supports_i2v` o `supports_first_last` a false para ese modelo), no se reescribe el adaptador. La feature se mergea con ese provider deshabilitado y se abre una entrada nueva en features.json con el hallazgo.
