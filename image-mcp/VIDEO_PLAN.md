# Plan: generación de vídeo en image-mcp (jul-2026)

> Estado: PROPUESTA, pendiente de OK de Iván. Redactado por Opus 5 (planificador) sobre
> datos de API verificados el 2026-07-31 (docs oficiales + navegador real), revisado por
> Fable 5 (orquestador). La implementación la ejecutará Sonnet por fases; verificación
> final de Fable con pruebas reales y Codex como segunda opinión.

## Revisión del orquestador (cambios sobre el borrador del planificador)

1. Corrección aritmética: el clip de validación de Veo Lite 4s 720p cuesta $0.20, no $0.25.
2. El criterio de aceptación de Iván pide "una generación de prueba de 5s por proveedor".
   Veo solo admite 4/6/8s y LTX 6-20s, así que el script de integración pedirá `duration=5`
   NOMINAL en los tres providers y dejará que la normalización actúe: Veo 6s ($0.30),
   LTX-2.3 Fast 6s 1080p ($0.36), Seedance Fast 5s 480p ($0.40). Total ≈ $1.06 y de paso
   se demuestra la normalización D5 en real.

## Hallazgos del repo que corrigen el enunciado original

1. `PIAPI_KEY` NO existe en `backend/.env`. La clave real presente es `PYAPI_API_KEY`.
   `backend/app/config.py` la resuelve con `pyapi_api_key = PYAPI_API_KEY or PIAPI_KEY`.
   El MCP debe replicar ese fallback o PiAPI no funcionará al heredar el .env.
2. `image-mcp/` está sin trackear en git. Para que la tabla de precios sea "versionada"
   hay que añadir el directorio al índice en el primer commit. Su `.gitignore` excluye
   `output/`, `.env`, `.venv/` y también `uv.lock`.
3. No hay pytest ni configuración de tests. `tests/mcp_client_test.py` es un script manual
   cuyo nombre encaja con el patrón `*_test.py` de pytest: fijar `python_files = ["test_*.py"]`
   para que no se recolecte.

## Decisiones de diseño (con su porqué)

| # | Decisión | Porqué |
|---|---|---|
| D1 | Task store: un JSON por task en `output/video-tasks/<task_id>.json`, reescritura atómica (`.tmp` + `os.replace`) | `video_status` necesita lectura y mutación O(1) por id; un JSONL append-only obligaría a releer y reproducir todo el fichero |
| D2 | task_id propio del MCP: `vid_<YYYYMMDD-HHMMSS>_<6 hex>` | Los ids nativos son heterogéneos (el `operation.name` de Gemini lleva barras y no vale como nombre de fichero) |
| D3 | `VideoProvider` como `typing.Protocol` + 3 clases adaptadoras | Encaja con el estilo duck-typed actual, evita boilerplate de ABC y permite mocks triviales en tests |
| D4 | Precios en `image_mcp/data/video_pricing.json`; límites y enums de cada modelo en código (`VideoModelSpec`) | Iván exige precios fuera del código, pero los enums son contrato de validación y deben versionarse junto al código que valida |
| D5 | `duration` no permitida: redondeo hacia arriba al valor válido más cercano (clamp a [min, max]) con nota explícita en la respuesta | Nunca entregar menos vídeo del pedido; el sobrecoste es acotado, visible y queda sujeto a `max_cost` |
| D6 | `resolution` no permitida: error explícito con la lista de valores válidos | La resolución multiplica el precio x2 a x4; normalizarla en silencio es una sorpresa de coste o de calidad |
| D7 | fal por httpx contra la cola REST, no `fal-client` | httpx entra igualmente por PiAPI y por las descargas, así que `fal-client` sería una dependencia extra (y síncrona) para tres endpoints REST triviales |
| D8 | Default de Seedance Fast: 480p | El criterio "defaults baratos" resuelve al mínimo del modelo y 720p cuesta exactamente el doble; se documenta que el render final debe pedir `resolution="720p"` explícito |
| D9 | i2v fase 1: `image_url` acepta URL pública en los 3 providers y ruta local solo en Gemini (bytes) y fal (data URI); PiAPI con ruta local devuelve error explicativo | Cubre el caso real (i2v desde una imagen generada por el propio MCP) sin traer Cloudinary al MCP |
| D10 | Techo de coste global por env `IMAGE_MCP_VIDEO_MAX_COST` (default `2.0`), además del `max_cost` por llamada | Un agente con la tool en la mano puede pedir Veo 3.1 8s 4K ($4.80) sin querer; `max_cost` solo puede endurecer el techo, nunca superarlo |
| D11 | Cuarta tool opcional `video_list_tasks` | Si el proceso MCP se reinicia y el agente pierde el `task_id`, sin ella no hay forma de recuperar la generación pagada |

## Fase 0: infraestructura común (commit 1)

### `image_mcp/data/video_pricing.json` (nuevo, versionado)

Estructura anidada por provider (los ids de fal llevan barras, así que nada de claves planas):

```json
{
  "schema_version": 1,
  "updated": "2026-07",
  "currency": "USD",
  "unit": "per_second",
  "source_note": "Precios verificados 2026-07-31 en ai.google.dev/gemini-api/docs/pricing, fal.ai (paginas de modelo) y piapi.ai/docs/seedance-api/seedance-2",
  "piapi_points_per_usd": 10000000,
  "providers": {
    "gemini": {
      "veo-3.1-lite-generate-preview": { "audio_surcharge": 0.0, "by_resolution": {"720p": 0.05, "1080p": 0.08} },
      "veo-3.1-fast-generate-preview": { "audio_surcharge": 0.0, "by_resolution": {"720p": 0.10, "1080p": 0.12, "4k": 0.30} },
      "veo-3.1-generate-preview":      { "audio_surcharge": 0.0, "by_resolution": {"720p": 0.40, "1080p": 0.40, "4k": 0.60} }
    },
    "fal": {
      "fal-ai/ltx-2.3/text-to-video/fast":  { "audio_surcharge": 0.0, "by_resolution": {"1080p": 0.06, "1440p": 0.12, "2160p": 0.24} },
      "fal-ai/ltx-2.3/image-to-video/fast": { "audio_surcharge": 0.0, "by_resolution": {"1080p": 0.06, "1440p": 0.12, "2160p": 0.24} },
      "fal-ai/ltx-2/text-to-video/fast":    { "audio_surcharge": 0.0, "by_resolution": {"1080p": 0.04} }
    },
    "piapi": {
      "seedance-2-fast": { "audio_surcharge": 0.0, "by_resolution": {"480p": 0.08, "720p": 0.16} },
      "seedance-2":      { "audio_surcharge": 0.0, "by_resolution": {"480p": 0.10, "720p": 0.20, "1080p": 0.50} },
      "seedance-2-mini": { "audio_surcharge": 0.0, "by_resolution": {"480p": 0.07, "720p": 0.14} }
    }
  }
}
```

`audio_surcharge` queda a `0.0` en todos: hoy ningún provider cobra extra por audio
(verificado), pero el campo existe para no cambiar el esquema cuando alguno lo haga.

### `image_mcp/video_pricing.py` (nuevo)

```python
VIDEO_PRICING: dict[str, Any]                      # cargado del JSON del paquete al importar
def _load_video_pricing() -> dict                   # lee data/video_pricing.json; luego deep-merge del override
                                                    # env IMAGE_MCP_VIDEO_PRICING_FILE (mismo esquema, gana el override)
def price_per_second(provider, model, resolution, audio: bool) -> float | None
def estimate_video_cost(provider, model, duration, resolution, audio) -> dict
    # -> {cost_usd, currency:"USD", is_estimate:True, price_per_second, duration_seconds,
    #     resolution, audio, pricing_updated:"2026-07", note}
    # cost_usd = None si no hay tarifa para (provider, model, resolution)
def points_to_usd(points: int) -> float             # PiAPI: points / piapi_points_per_usd
```

`pricing.py` (imágenes) no se toca.

### `image_mcp/video_store.py` (nuevo)

```python
@dataclass
class VideoTask:
    schema_version: int      # 1
    task_id: str             # "vid_20260731-153012_a1b2c3"
    provider: str            # "gemini" | "fal" | "piapi"
    model: str
    status: str              # "queued" | "running" | "completed" | "failed" | "expired"
    prompt: str
    params: dict             # duration, resolution, aspect_ratio, audio, fps, negative_prompt, image_url, filename
    normalization_notes: list[str]
    native: dict             # gemini: {"operation_name"}; fal: {"request_id","status_url","response_url"}; piapi: {"task_id"}
    cost_estimate: dict      # salida de estimate_video_cost
    cost_actual: dict | None # {cost_usd, is_estimate, source}
    created_at: str; updated_at: str; completed_at: str | None
    expires_at_hint: str | None   # gemini +2d, fal +7d, piapi +3d (no documentado, asumido)
    video_url: str | None; video_path: str | None
    error: str | None; poll_count: int
    raw_last_status: dict | None  # última respuesta cruda, recortada a ~2 KB

def new_task_id() -> str
def save(task: VideoTask) -> Path        # escritura atómica: .tmp + os.replace
def load(task_id: str) -> VideoTask      # KeyError legible si no existe
def update(task_id: str, **fields) -> VideoTask   # load + set + updated_at + save
def list_tasks(limit: int = 20, status: str | None = None) -> list[VideoTask]  # glob ordenado por created_at desc
```

Directorio: `config.VIDEO_TASKS_DIR`. Sin índice separado (el glob sobre unas decenas de
ficheros es instantáneo y evita un segundo punto de verdad).

### `image_mcp/video_providers.py` (nuevo)

```python
VIDEO_STATES = ("queued", "running", "completed", "failed", "expired")

@dataclass(frozen=True)
class VideoModelSpec:
    provider: str; model_id: str; label: str
    durations: tuple[int, ...] | None       # valores discretos (Veo, fal)
    duration_range: tuple[int, int] | None  # rango entero inclusivo (PiAPI 4..15)
    resolutions: tuple[str, ...]
    aspect_ratios: tuple[str, ...]
    default_duration: int; default_resolution: str; default_aspect_ratio: str
    audio_mode: str            # "always" | "optional"
    default_audio: bool
    supports_i2v: bool
    i2v_model_id: str | None   # fal usa endpoint distinto; None = mismo endpoint
    accepts_local_image: bool
    forces_max_duration_at: tuple[str, ...]  # Veo: ("1080p", "4k") fuerzan 8s
    typical_wait: str; notes: str; deprecated_on: str | None

VIDEO_MODELS: dict[str, dict[str, VideoModelSpec]]   # {provider: {model_id: spec}}
VIDEO_PROVIDERS: dict[str, dict[str, Any]]           # {provider: {default_model, key_env, models, notes}}

class VideoProvider(Protocol):
    name: str
    async def submit(self, spec: VideoModelSpec, prompt: str, params: dict) -> SubmitResult
    async def status(self, task: VideoTask) -> StatusResult
    async def result(self, task: VideoTask, dest_dir: Path) -> ResultPayload
    def estimate_cost(self, model: str, duration: int, resolution: str, audio: bool) -> dict

@dataclass
class SubmitResult:  native: dict; raw: dict
@dataclass
class StatusResult:  state: str; progress: float | None; error: str | None; raw: dict
@dataclass
class ResultPayload: video_path: Path | None; video_url: str | None; cost_actual: dict | None; raw: dict

def resolve_provider_and_model(provider: str | None, model: str | None) -> tuple[str, VideoModelSpec]
def normalize_params(spec, duration, resolution, aspect_ratio, audio, fps, image_url) -> tuple[dict, list[str]]
    # 1. defaults del spec cuando el valor es None
    # 2. resolution inválida -> RuntimeError con la lista de válidas
    # 3. duration inválida -> redondeo hacia arriba al valor válido más cercano, clamp [min,max], nota
    # 4. Veo con resolution in forces_max_duration_at -> duration = 8, nota
    # 5. fal con duration > 10 -> exige fps=25 y resolution="1080p", nota si se ajusta
    # 6. audio_mode == "always" -> audio forzado a True, nota si el caller pidió False
    # 7. image_url presente -> valida que spec.supports_i2v; si es ruta local valida accepts_local_image
```

Contenido exacto del registro `VIDEO_MODELS` (enums verificados el 2026-07-31, no inventar):

| provider | model_id | durations | resolutions | default dur / res / ar | audio | i2v |
|---|---|---|---|---|---|---|
| gemini | `veo-3.1-lite-generate-preview` | 4, 6, 8 | 720p, 1080p | 4 / 720p / 16:9 | always | sí (mismo endpoint, `person_generation="allow_adult"` obligatorio) |
| gemini | `veo-3.1-fast-generate-preview` | 4, 6, 8 | 720p, 1080p, 4k | 4 / 720p / 16:9 | always | sí |
| gemini | `veo-3.1-generate-preview` | 4, 6, 8 | 720p, 1080p, 4k | 4 / 720p / 16:9 | always | sí |
| fal | `fal-ai/ltx-2.3/text-to-video/fast` | 6,8,10,12,14,16,18,20 | 1080p, 1440p, 2160p | 6 / 1080p / 16:9 | optional (default True) | vía `i2v_model_id="fal-ai/ltx-2.3/image-to-video/fast"` |
| fal | `fal-ai/ltx-2/text-to-video/fast` | ídem | 1080p | 6 / 1080p / 16:9 | optional | no (`deprecated_on="2026-08-15"`) |
| piapi | `seedance-2-fast` | rango 4..15 | 480p, 720p | 5 / 480p / 16:9 | optional (default True) | sí (solo URL pública) |
| piapi | `seedance-2` | rango 4..15 | 480p, 720p, 1080p | 5 / 480p / 16:9 | optional | sí |
| piapi | `seedance-2-mini` | rango 4..15 | 480p, 720p | 5 / 480p / 16:9 | optional | sí |

Defaults de provider: `gemini` -> `veo-3.1-lite-generate-preview`, `fal` ->
`fal-ai/ltx-2.3/text-to-video/fast`, `piapi` -> `seedance-2-fast`. Default global de
`video_generate`: `provider="gemini"`.

### `image_mcp/config.py` (modificar)

Añadir al final de `class Config` (el cuerpo de clase se evalúa en orden, así que
`OUTPUT_DIR` ya está disponible):

```python
FAL_KEY: str = os.environ.get("FAL_KEY", "")
# Fallback a PYAPI_API_KEY: es el nombre real usado en backend/.env.
PIAPI_KEY: str = os.environ.get("PIAPI_KEY") or os.environ.get("PYAPI_API_KEY", "")
PIAPI_BASE_URL: str = (os.environ.get("PIAPI_BASE_URL") or os.environ.get("PYAPI_BASE_URL")
                       or "https://api.piapi.ai/api/v1/task")
GEMINI_REST_BASE_URL: str = (os.environ.get("GEMINI_API_BASE_URL")
                             or "https://generativelanguage.googleapis.com")
VIDEO_DIR: Path = OUTPUT_DIR / "videos"
VIDEO_TASKS_DIR: Path = OUTPUT_DIR / "video-tasks"
VIDEO_MAX_COST_USD: float = float(os.environ.get("IMAGE_MCP_VIDEO_MAX_COST", "2.0"))
```

### `pyproject.toml` (modificar)

```toml
dependencies = [..., "httpx>=0.27.0"]

[dependency-groups]
dev = ["pytest>=8.0", "pytest-asyncio>=0.24", "respx>=0.21"]

[tool.pytest.ini_options]
asyncio_mode = "auto"
testpaths = ["tests"]
python_files = ["test_*.py"]     # excluye el script manual mcp_client_test.py
```

Hecho cuando: `uv run --native-tls pytest -q` pasa los tests de precios, normalización y
task store; `uv run --native-tls python -c "import image_mcp.video_providers"` no falla.

## Fase 1: adaptador Gemini/Veo (commit 2)

### `image_mcp/video_adapters/_http.py` (nuevo)

```python
def http_client(timeout: float = 60.0) -> httpx.AsyncClient   # AsyncClient con follow_redirects=True
async def download_to(url: str, dest: Path, headers: dict | None = None, timeout: float = 300.0) -> Path
    # stream a disco, mkdir del padre, valida content-type de video/* o extensión .mp4,
    # escribe a .part y renombra al terminar
```

### `image_mcp/video_adapters/gemini_veo.py` (nuevo)

`class GeminiVeoAdapter` con `name = "gemini"`.

- `submit`: `google.genai` en `asyncio.to_thread`. `client.models.generate_videos(model=spec.model_id,
  prompt=..., image=<types.Image si i2v>, config=types.GenerateVideosConfig(aspect_ratio,
  resolution, duration_seconds, negative_prompt, number_of_videos=1, person_generation=...))`.
  `person_generation` = `"allow_adult"` si hay imagen, `"allow_all"` si no.
  Devuelve `SubmitResult(native={"operation_name": operation.name})`.
- `status`: plan A reconstruir `types.GenerateVideosOperation(name=...)` y
  `client.operations.get(...)`; si lanza cualquier excepción, plan B REST
  `GET {GEMINI_REST_BASE_URL}/v1beta/{operation_name}` con header `x-goog-api-key`.
  Guardar en `task.native["status_via"]` cuál de los dos funcionó, para trazarlo.
  Mapeo: `done == False` -> `running` (o `queued` si `poll_count == 0`); `done == True` sin
  `error` -> `completed`; con `error` -> `failed` con `error.message`.
- `result`: si vino por SDK, `client.files.download(file=op.response.generated_videos[0].video)`
  y `.save(str(dest))`. Si vino por REST, la URI está en
  `response.generateVideoResponse.generatedSamples[0].video.uri`, y se descarga con
  `download_to(uri + "?alt=media", headers={"x-goog-api-key": ...})`. `cost_actual = None`
  (la API no lo expone).
- `estimate_cost`: delega en `estimate_video_cost("gemini", ...)`.
- Sin `GEMINI_API_KEY` -> `RuntimeError` claro (mismo patrón que `generate_gemini`).

Hecho cuando: `tests/test_adapter_gemini.py` (cliente genai monkeypatcheado) cubre submit,
status en curso, status completado por SDK, fallback REST y fallo de operación; y un clip
real de 4s 720p con Veo Lite ($0.20) se descarga a `output/videos/`.

## Fase 2: adaptador fal (commit 3)

### `image_mcp/video_adapters/fal.py` (nuevo)

`class FalAdapter` con `name = "fal"`. Auth: header `Authorization: Key {config.FAL_KEY}`.

- `submit`: elige `spec.i2v_model_id` si hay `image_url`, si no `spec.model_id`.
  `POST https://queue.fal.run/{model_id}` con body `{prompt, duration, resolution,
  aspect_ratio, fps, generate_audio}` (+ `image_url` en i2v). Guarda `status_url` y
  `response_url` tal cual vienen en la respuesta, además del `request_id`.
  Esto elimina de raíz la ambigüedad del subpath del queue (para
  `fal-ai/ltx-2.3/text-to-video/fast` la base de status es `fal-ai/ltx-2.3`). Solo si la
  respuesta no trae esas URLs se reconstruye con las dos primeras partes del id, y se deja
  constancia en `raw_last_status`.
- Ruta local en `image_url`: convertir a data URI base64 (`data:image/png;base64,...`),
  con guarda de tamaño (rechazar por encima de 10 MB con mensaje explicativo).
- `status`: `GET status_url`. Mapeo `IN_QUEUE` -> `queued`, `IN_PROGRESS` -> `running`,
  `COMPLETED` -> `completed`, HTTP 4xx distinto de 404 -> `failed`, HTTP 404 -> `expired`.
- `result`: `GET response_url` -> `{"video": {"url", "file_name", "duration", ...}}` ->
  `download_to(url, dest)`. `cost_actual = None`.

Hecho cuando: `tests/test_adapter_fal.py` con respx cubre submit t2v, submit i2v (endpoint
distinto), los tres estados, el parseo del output y el 404 expirado; y un clip real de 6s
1080p en LTX-2.3 Fast ($0.36) se descarga.

## Fase 3: adaptador PiAPI (commit 4)

### `image_mcp/video_adapters/piapi.py` (nuevo)

`class PiapiAdapter` con `name = "piapi"`. Auth: header `x-api-key: {config.PIAPI_KEY}`.
Base: `config.PIAPI_BASE_URL`.

- `submit`: `POST {base}` con `{"model": "seedance", "task_type": spec.model_id,
  "input": {prompt, duration, resolution, aspect_ratio, audio, image_urls?}}`.
  Sin `config.webhook_config` (el MCP no expone endpoint público). Respuesta -> `data.task_id`.
  `image_url` local -> `RuntimeError` explícito: PiAPI exige URL pública; sugerir Gemini o
  fal para i2v desde fichero local. Reutilizar el manejo de error del wrapper del backend:
  si `data.logs` contiene `"invalid image url"`, mensaje específico sobre URLs públicas.
- `status`: `GET {base}/{task_id}` -> `data.status` en minúsculas. Mapeo:
  `pending`/`staged` -> `queued`; `processing` -> `running`;
  `completed`/`success`/`succeed` -> `completed`; `failed`/`error` -> `failed`.
  Cualquier otro valor -> `running` con el literal registrado en `raw_last_status`
  (defensivo ante estados no documentados).
- `result`: URL en `data.output.video` (string, NO `works`).
  `cost_actual = {"cost_usd": points_to_usd(data.meta.usage.consume), "is_estimate": False,
  "source": "piapi.meta.usage.consume", "points": consume}`.
- `spec.typical_wait` documenta el aviso oficial: de 09:00 a 15:00 GMT las colas pueden
  ser de horas.

Hecho cuando: `tests/test_adapter_piapi.py` con respx cubre submit, pending, completed con
`output.video` y conversión de puntos a USD, failed y rechazo de ruta local; y un clip real
de 5s 480p con `seedance-2-fast` ($0.40) se descarga con su coste real.

## Fase 4: tools MCP (commit 5)

### `image_mcp/video_adapters/__init__.py` (nuevo)

```python
def build_adapter(provider: str) -> VideoProvider   # "gemini"|"fal"|"piapi", RuntimeError si desconocido
```

### `image_mcp/video_tools.py` (nuevo)

Implementaciones puras (importables por tests y por el CLI de integración) y wrappers
finos registrados en el server:

```python
async def _video_generate_impl(...) -> str
async def _video_status_impl(task_id: str, download: bool = True) -> str
def     _video_list_models_impl(provider: str | None = None) -> str
def     _video_list_tasks_impl(limit: int = 10, status: str | None = None) -> str
def register_video_tools(mcp: FastMCP) -> None      # aplica @mcp.tool() a wrappers que delegan
```

`video_generate(prompt, provider=None, model=None, image_url=None, duration=None,
resolution=None, aspect_ratio=None, audio=None, negative_prompt=None, fps=None,
max_cost=None, filename=None) -> str`

Secuencia estricta, el submit es lo último:
1. `resolve_provider_and_model` -> `(provider, spec)`; error si el modelo no pertenece al provider.
2. Verificar que la clave del provider está configurada (mensaje con el nombre exacto de la env var).
3. `normalize_params` -> `(params, notes)`.
4. `estimate_video_cost(...)`.
5. Guardarraíl: techo efectivo = `min(max_cost, config.VIDEO_MAX_COST_USD)` si `max_cost`
   viene, si no `config.VIDEO_MAX_COST_USD`. Si `cost_usd > techo` -> `RuntimeError` con
   estimación, techo, y sugerencia concreta (bajar duración o resolución, o subir `max_cost`).
   Si `cost_usd is None` y `max_cost` viene informado -> abortar (no se puede garantizar el
   coste); si `cost_usd is None` sin `max_cost` -> continuar con aviso en la respuesta.
6. `new_task_id()`, `save()` del task en estado `queued` ANTES del submit (así un fallo del
   submit deja rastro).
7. `adapter.submit(...)`; guardar `native`, `expires_at_hint`; en excepción ->
   `update(status="failed", error=...)` y relanzar.
8. Devolver texto inmediato: `task_id`, provider/modelo, parámetros normalizados, `notes`
   de normalización, coste estimado con precio por segundo y fecha de la tabla, espera
   típica, y la llamada literal sugerida `video_status(task_id="vid_...")`.

Nunca hace polling. La tool tarda lo que tarde el submit (un request HTTP).

`video_status(task_id, download=True) -> str`

1. `load(task_id)`; si no existe, error que sugiere `video_list_tasks`.
2. Si el estado es terminal y ya hay `video_path` en disco -> devolver cacheado sin
   request de red.
3. Si no: UN SOLO `adapter.status(task)` (un request como máximo).
4. Si pasa a `completed` y `download=True`: `adapter.result(task, config.VIDEO_DIR)` ->
   MP4 en `output/videos/<task_id>-<slug>.mp4` (o `filename` si se indicó), `cost_actual`
   (real de PiAPI, o el estimado con `is_estimate: True` en Gemini y fal), y
   `_log_generation(path, kind="video", ...)` -> sidecar `<mp4>.json` + línea en
   `generations.jsonl`.
5. Si `failed`: guardar `error`, devolver el motivo crudo del provider.
6. Si `expired` (404 del provider, o `expires_at_hint` superado sin fichero local):
   mensaje explícito de que el vídeo ya no es recuperable, con el coste ya incurrido.
7. `poll_count += 1` y `updated_at` en cada llamada.

`video_list_models(provider=None) -> str`: recorre `VIDEO_MODELS`, y por cada modelo
imprime provider, id, duraciones y resoluciones válidas, defaults, audio, i2v, precio por
segundo por resolución leído de la tabla, coste del clip por defecto, espera típica, notas
y `deprecated_on`. Cabecera con `updated` de la tabla ("2026-07") y estado de la clave de
cada provider (igual que `list_image_providers`).

`video_list_tasks(limit=10, status=None) -> str` (opcional recomendado): id, estado,
provider/modelo, coste estimado y real, ruta local, timestamps.

### `image_mcp/server.py` (modificar, cambios mínimos)

1. `from image_mcp.video_tools import register_video_tools` y `register_video_tools(mcp)`
   tras crear el `FastMCP`.
2. `_log_generation`: añadir parámetro `extra: dict[str, Any] | None = None` que se
   fusiona en `entry`, y escribir también `entry["media_path"] = str(path)` y
   `entry["media_type"] = "video" if kind == "video" else "image"`. `image_path` se sigue
   escribiendo (con la ruta del MP4 en vídeo) para no romper `list_generations` ni los
   sidecars existentes.
3. `list_generations`: mostrar `🎬` y la duración cuando `kind == "video"`. Nada más.

Las 4 tools de imagen no se tocan.

Hecho cuando: `claude mcp list` muestra `image-mcp ✔ Connected` con 7 u 8 tools;
`video_list_models` imprime precios; los tres providers completan un clip end-to-end.

## Fase 5: tests y documentación (commit 5, mismo PR)

### Tests unitarios (`image-mcp/tests/`)

| Fichero | Cubre |
|---|---|
| `test_video_pricing.py` | Carga del JSON, `price_per_second` por resolución, tarifa ausente -> `None`, override por `IMAGE_MCP_VIDEO_PRICING_FILE` (monkeypatch de env + `tmp_path`), `points_to_usd(10_000_000) == 1.0` |
| `test_video_normalize.py` | Duración 5 en Veo -> 6 con nota; 5 en fal -> 6; 5 en PiAPI -> 5 sin nota; 1080p en Veo -> duración forzada a 8; 720p en fal -> error con lista de válidas; `audio=False` en Veo -> forzado a True con nota; defaults por modelo |
| `test_video_store.py` | Round-trip save/load, `update` parcial, `list_tasks` ordenado y filtrado, atomicidad (no queda `.tmp`), task inexistente |
| `test_video_cost_guard.py` | `max_cost` por debajo del estimado aborta antes del submit (adaptador falso que registra si fue llamado: debe seguir sin llamar), techo global env, `cost_usd is None` con y sin `max_cost` |
| `test_adapter_gemini.py` | monkeypatch de `google.genai`: submit, running, completed por SDK, fallback REST (respx), operación con error |
| `test_adapter_fal.py` | respx: submit t2v, submit i2v con endpoint distinto, uso de `status_url` devuelto, los tres estados, parseo de `video.url`, 404 -> expired, data URI desde ruta local |
| `test_adapter_piapi.py` | respx: submit con body exacto, `pending`, `completed` con `output.video`, `meta.usage.consume` -> USD, `failed`, ruta local rechazada |
| `test_video_tools.py` | `video_generate` con adaptador falso: crea el task antes del submit, texto de respuesta con task_id y coste; `video_status` en terminal no hace request; ciclo completo hasta `generations.jsonl` con `kind="video"` |

Regla para todos: NINGÚN test hace red real; respx para httpx y monkeypatch para el SDK
de Google.

### `image-mcp/tests/video_cli.py` (nuevo, dev)

Wrapper `argparse` de ~60 líneas sobre `_video_generate_impl` / `_video_status_impl` /
`_video_list_models_impl`, para disparar el flujo desde PowerShell sin hablar el protocolo
MCP. Subcomandos `models`, `submit`, `status`.

### `image-mcp/tests/test-video-integration.ps1` (nuevo)

Todo en PowerShell, separadores `;`, nada de `&&`:

```powershell
param(
  [ValidateSet('gemini','fal','piapi','all')] [string]$Provider = 'all',
  [int]$PollSeconds = 20,
  [int]$MaxPolls = 60
)
# 1. Muestra el catálogo con precios:      uv run --native-tls python tests/video_cli.py models
# 2. Por cada provider: submit con duration=5 NOMINAL (la normalización D5 hace el resto:
#    gemini 6s 720p $0.30, fal 6s 1080p $0.36, piapi 5s 480p $0.40),
#    captura el task_id con una regex sobre la salida y lo imprime.
# 3. Bucle: while ($i -lt $MaxPolls) { status; if (completed|failed|expired) { break }; Start-Sleep -Seconds $PollSeconds }
# 4. Imprime tabla final: provider, modelo, segundos, coste estimado, coste real, ruta del MP4.
```

Aviso en la cabecera: PiAPI puede tardar horas entre las 09:00 y las 15:00 GMT; ahí
conviene subir `-MaxPolls` o relanzar el `status` más tarde (el `task_id` persiste en
disco entre reinicios del MCP).

### Documentación a modificar

- `image-mcp/README.md`: sección "🎬 Vídeo" con las 4 tools, tabla de precios por segundo
  con fecha "jul-2026", las envs nuevas (`FAL_KEY`, `PIAPI_KEY` con nota del fallback a
  `PYAPI_API_KEY`, `IMAGE_MCP_VIDEO_PRICING_FILE`, `IMAGE_MCP_VIDEO_MAX_COST`), y el flujo
  recomendado: borradores en LTX-2.3 Fast ($0.06/s) o Veo 3.1 Lite ($0.05/s 720p, con
  audio), render final en Seedance vía PiAPI pasando `resolution="720p"` explícito.
  Avisos de retención (Gemini 2 días, PiAPI no documentado, fal 7 días o más) y de la
  deprecación de LTX-2 el 2026-08-15.
- `image-mcp/.env.example`: bloque `# --- Vídeo ---` con `FAL_KEY=`, `PIAPI_KEY=`,
  `IMAGE_MCP_VIDEO_PRICING_FILE=`, `IMAGE_MCP_VIDEO_MAX_COST=`.
- `image-mcp/TUTORIAL.md`: sección de vídeo tras "Trazabilidad", con el patrón de dos
  fases y un ejemplo de conversación.
- `image-mcp/VIDEO_RESEARCH.md`: marcar el plan de integración como ejecutado y corregir
  los datos obsoletos (ids reales con sufijo `-generate-preview`, LTX-2.3 en vez de LTX-2,
  PiAPI en vez de BytePlus, Sora descartado).
- `C:\Users\ivanl\develop\agent-os\features.json`: añadir `F-017 "Video en PromptLab-MCP"`
  con los criterios de aceptación de Iván literales (fichero fuera de este repo, paso aparte
  previo a implementar, gate SDD).

## Riesgos y mitigaciones que el implementador debe respetar

1. Retención: `video_status` descarga el MP4 en cuanto detecta `completed`, siempre, sin
   esperar a que nadie lo pida. `expires_at_hint` en el store (gemini +2d, fal +7d, piapi
   +3d asumido) y aviso en la respuesta si se supera sin fichero local.
2. Colas de horas en PiAPI: reflejado en la descripción de la tool y en `spec.typical_wait`,
   para que el agente que la use no interprete `queued` como un fallo.
3. Operation de Gemini desde otro proceso: plan A SDK, plan B REST, y `native["status_via"]`
   registrando cuál funcionó. Si el plan A falla siempre en la práctica, se borra sin tocar
   el resto.
4. Subpath del queue de fal: persistir `status_url`/`response_url` de la respuesta del
   submit en vez de reconstruirlos.
5. Deprecación de LTX-2 (2026-08-15): default `ltx-2.3`, `deprecated_on` en el spec y
   aviso al usarlo.
6. Coste real solo en PiAPI: en Gemini y fal el `cost_actual` es el estimado con
   `is_estimate: True` y `source: "estimate"`. Nunca presentarlo como real.
7. `git add image-mcp` en el primer commit, o el `video_pricing.json` no queda versionado.

## Criterios de verificación (los usará el orquestador para validar)

1. `uv sync --native-tls` instala `httpx` y el grupo `dev`; `uv run --native-tls pytest -q`
   pasa en verde y sin tocar la red (todo por respx/monkeypatch).
2. `git ls-files image-mcp/image_mcp/data/video_pricing.json` devuelve el fichero (está
   versionado) y contiene `"updated": "2026-07"` y los 8 modelos con los precios verificados.
3. `grep -rn "0\.05\|0\.08\|0\.16" image-mcp/image_mcp/*.py` no encuentra precios de vídeo
   hardcodeados en código.
4. `video_list_models()` desde Claude lista los 3 providers, sus modelos con ids exactos
   (`veo-3.1-lite-generate-preview`, `fal-ai/ltx-2.3/text-to-video/fast`, `seedance-2-fast`),
   precio por segundo por resolución y estado de la clave.
5. `video_generate` con cada provider devuelve en menos de ~10 segundos un `task_id` y un
   coste estimado, y NO bloquea esperando el vídeo.
6. `video_generate(provider="gemini", duration=5)` responde con `duration=6` y una nota de
   normalización; `video_generate(provider="fal", resolution="720p")` devuelve error
   explícito listando 1080p/1440p/2160p.
7. `video_generate(..., max_cost=0.01)` aborta sin llamar a la API (no se crea recurso
   remoto) y el mensaje indica estimación, techo y cómo ajustar.
8. `video_status(task_id)` hace como máximo un request por llamada, y al completarse deja
   el MP4 en `image-mcp/output/videos/`, un sidecar `<mp4>.json` y una línea en
   `output/generations.jsonl` con `kind="video"`, `provider`, `model`, `duration_seconds`,
   `cost_estimate` y `cost_actual`.
9. En PiAPI, `cost_actual.is_estimate == false` y el valor sale de
   `meta.usage.consume / 10_000_000`; en Gemini y fal, `is_estimate == true`.
10. Matar y relanzar el proceso MCP entre `video_generate` y `video_status` NO rompe nada:
    el task se resuelve desde `output/video-tasks/<task_id>.json`.
11. Las 4 tools de imagen siguen funcionando idénticas y `list_generations` sigue leyendo
    entradas antiguas sin error.
12. `tests/test-video-integration.ps1` corre entero en PowerShell (sin `&&`), produce un
    clip por provider y una tabla final con coste; los tres MP4 se reproducen.
13. `README.md` de image-mcp incluye tabla de precios fechada, `FAL_KEY`, la nota del
    fallback `PYAPI_API_KEY`, el flujo borrador -> final y los avisos de retención y de
    deprecación de LTX-2.
14. Coste total documentado de la validación (3 clips de 5s nominales): $0.30 (Veo Lite
    6s 720p) + $0.36 (LTX-2.3 Fast 6s 1080p) + $0.40 (Seedance Fast 5s 480p) ≈ $1.06.
