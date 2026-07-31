import {
  videoModelsResponseSchema,
  videoEstimateResponseSchema,
  videoTaskReadSchema,
  videoTaskStatusReadSchema,
  videoTaskListResponseSchema,
  videoUploadResponseSchema,
  videoBudgetResponseSchema,
} from "../schemas/video";
import type {
  VideoModelsResponse,
  VideoEstimateRequest,
  VideoEstimateResponse,
  VideoTaskCreate,
  VideoTaskRead,
  VideoTaskStatusRead,
  VideoTaskListResponse,
  VideoUploadResponse,
  VideoBudgetResponse,
  VideoTaskStatus,
} from "../types/video";

const BASE = "/api/video";

/**
 * Cliente HTTP dedicado a video. A proposito NO reutiliza el Set global de
 * AbortControllers de api/client.ts (activeControllers / cancelAllRequests):
 * el boton "Stop active requests" de la pantalla de experimentos llama a
 * api.cancelAllRequests(), y si el polling de tasks de video compartiera ese
 * registro, un Stop en Experiments cortaria en seco la cola de video sin
 * relacion alguna con esa pantalla. Cada metodo de aqui recibe su propio
 * AbortSignal explicito, gestionado por quien lo invoca (useVideoStudio).
 */

export class VideoApiError extends Error {
  code: string;
  context?: Record<string, unknown>;

  constructor(code: string, message: string, context?: Record<string, unknown>) {
    super(message);
    this.name = "VideoApiError";
    this.code = code;
    this.context = context;
  }
}

/** Parsea el envelope {detail:{code,message,context}} o el array de FastAPI a partir de un body ya parseado. */
function errorFromBody(status: number, body: unknown): VideoApiError {
  const detail = (body as { detail?: unknown } | null)?.detail;
  if (detail && typeof detail === "object" && !Array.isArray(detail) && "code" in detail) {
    const d = detail as { code: string; message?: string; context?: Record<string, unknown> };
    return new VideoApiError(d.code, d.message ?? "Request failed.", d.context);
  }
  if (Array.isArray(detail) && detail.length > 0) {
    const first = detail[0] as { msg?: string };
    const firstMessage = first.msg ?? "Invalid request.";
    return new VideoApiError("validation_error", firstMessage, { firstMessage });
  }
  return new VideoApiError("unknown_error", `Request failed with status ${status}.`);
}

async function errorFromResponse(res: Response): Promise<VideoApiError> {
  let body: unknown = null;
  try {
    body = await res.json();
  } catch {
    return new VideoApiError("unknown_error", `Request failed with status ${res.status}.`);
  }
  return errorFromBody(res.status, body);
}

const NETWORK_ERROR_MESSAGE =
  "Cannot reach the server. Your generations keep running, this page will catch up when the connection returns.";

async function request<T>(
  path: string,
  init: RequestInit | undefined,
  parse: (data: unknown) => T
): Promise<T> {
  let res: Response;
  try {
    res = await fetch(`${BASE}${path}`, init);
  } catch (err) {
    if (err instanceof DOMException && err.name === "AbortError") throw err;
    throw new VideoApiError("network_error", NETWORK_ERROR_MESSAGE);
  }
  if (!res.ok) {
    throw await errorFromResponse(res);
  }
  if (res.status === 204) return undefined as T;
  const data = await res.json();
  try {
    return parse(data);
  } catch {
    throw new VideoApiError("unknown_error", "Unexpected response from the server.");
  }
}

function buildQuery(params: Record<string, string | number | undefined>): string {
  const search = new URLSearchParams();
  for (const [key, value] of Object.entries(params)) {
    if (value !== undefined) search.set(key, String(value));
  }
  const qs = search.toString();
  return qs ? `?${qs}` : "";
}

export const videoClient = {
  listVideoModels: (signal?: AbortSignal) =>
    request("/models", { signal }, (data) => videoModelsResponseSchema.parse(data) as VideoModelsResponse),

  estimateVideo: (payload: VideoEstimateRequest, signal?: AbortSignal) =>
    request(
      "/estimate",
      {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(payload),
        signal,
      },
      (data) => videoEstimateResponseSchema.parse(data) as VideoEstimateResponse
    ),

  createVideoTask: (payload: VideoTaskCreate, signal?: AbortSignal) =>
    request(
      "/tasks",
      {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(payload),
        signal,
      },
      (data) => videoTaskReadSchema.parse(data) as VideoTaskRead
    ),

  getVideoTask: (taskId: string, signal?: AbortSignal) =>
    request(`/tasks/${taskId}`, { signal }, (data) => videoTaskReadSchema.parse(data) as VideoTaskRead),

  getVideoTaskStatus: (taskId: string, signal?: AbortSignal) =>
    request(`/tasks/${taskId}/status`, { signal }, (data) =>
      videoTaskStatusReadSchema.parse(data) as VideoTaskStatusRead
    ),

  listVideoTasks: (
    query: {
      status?: VideoTaskStatus;
      provider?: string;
      mode?: string;
      limit?: number;
      offset?: number;
    },
    signal?: AbortSignal
  ) =>
    request(`/tasks${buildQuery(query)}`, { signal }, (data) =>
      videoTaskListResponseSchema.parse(data) as VideoTaskListResponse
    ),

  cancelVideoTask: (taskId: string, signal?: AbortSignal) =>
    request(`/tasks/${taskId}/cancel`, { method: "POST", signal }, (data) =>
      videoTaskReadSchema.parse(data) as VideoTaskRead
    ),

  deleteVideoTask: (taskId: string, signal?: AbortSignal) =>
    request<void>(`/tasks/${taskId}`, { method: "DELETE", signal }, () => undefined),

  getVideoBudget: (signal?: AbortSignal) =>
    request("/budget", { signal }, (data) => videoBudgetResponseSchema.parse(data) as VideoBudgetResponse),

  /**
   * Sube una imagen con progreso real de subida (design spec 7.4: la barra de
   * "uploading" tiene que ser bytes enviados sobre bytes totales, medible de
   * verdad, a diferencia del progreso de una generacion). `fetch` no expone
   * eventos de progreso de subida, asi que este metodo usa XMLHttpRequest en
   * vez de la funcion `request()` compartida; reutiliza el mismo parseo de
   * error (`errorFromBody`) que el resto del cliente.
   */
  uploadVideoImage: (
    form: FormData,
    options?: { signal?: AbortSignal; onProgress?: (fraction: number) => void }
  ): Promise<VideoUploadResponse> =>
    new Promise((resolve, reject) => {
      const xhr = new XMLHttpRequest();
      xhr.open("POST", `${BASE}/uploads`);
      xhr.responseType = "json";

      xhr.upload.onprogress = (event) => {
        if (event.lengthComputable && options?.onProgress) {
          options.onProgress(event.loaded / event.total);
        }
      };

      xhr.onload = () => {
        if (xhr.status >= 200 && xhr.status < 300) {
          try {
            resolve(videoUploadResponseSchema.parse(xhr.response) as VideoUploadResponse);
          } catch {
            reject(new VideoApiError("unknown_error", "Unexpected response from the server."));
          }
          return;
        }
        reject(errorFromBody(xhr.status, xhr.response));
      };

      xhr.onerror = () => reject(new VideoApiError("network_error", NETWORK_ERROR_MESSAGE));
      xhr.onabort = () => reject(new DOMException("The upload was aborted.", "AbortError"));

      const signal = options?.signal;
      if (signal) {
        if (signal.aborted) {
          xhr.abort();
        } else {
          signal.addEventListener("abort", () => xhr.abort(), { once: true });
        }
      }

      xhr.send(form);
    }),

  /**
   * Normaliza un path de fichero de video a la ruta servida por el backend.
   * `video_url` ya llega desde el contrato como ruta completa
   * ("/api/video/file/<task_id>/result.mp4"): esta funcion es idempotente
   * para ese caso y solo antepone el prefijo cuando falta.
   */
  videoFileUrl: (path: string): string =>
    path.startsWith("/api/video/file/") ? path : `/api/video/file/${path.replace(/^\/+/, "")}`,
};
