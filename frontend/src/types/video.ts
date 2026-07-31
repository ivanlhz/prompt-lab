/**
 * Tipos TS espejo del contrato backend <-> frontend de video.
 * Fuente de verdad: docs/VIDEO_TEAM_PLAN.md seccion 3. Nombres de campo literales.
 */

export type VideoMode = "t2v" | "i2v" | "first_last";

export type VideoTaskStatus =
  | "queued"
  | "running"
  | "completed"
  | "failed"
  | "expired"
  | "cancelled";

export interface VideoModelSpec {
  id: string;
  label: string;
  durations: number[] | null;
  duration_range: [number, number] | null;
  resolutions: string[];
  aspect_ratios: string[];
  default_duration: number;
  default_resolution: string;
  default_aspect_ratio: string;
  /** "always" fuerza audio on. Cualquier otro valor se trata como opcional. */
  audio_mode: string;
  default_audio: boolean;
  supports_t2v: boolean;
  supports_i2v: boolean;
  supports_first_last: boolean;
  first_last_forces_duration: number | null;
  accepts_local_image: boolean;
  forces_max_duration_at: string[];
  forced_duration_value: number | null;
  fps_options: number[];
  default_fps: number | null;
  supports_negative_prompt: boolean;
  typical_wait: string;
  deprecated_on: string | null;
  notes: string | null;
  price_per_second: Record<string, number>;
  unpriced_resolutions: string[];
}

export interface VideoProviderInfo {
  name: string;
  label: string;
  key_env: string;
  key_configured: boolean;
  is_mock: boolean;
  notes: string | null;
  models: VideoModelSpec[];
}

export interface VideoModelsResponse {
  pricing_updated: string;
  currency: string;
  mock_enabled: boolean;
  max_cost_usd: number;
  providers: VideoProviderInfo[];
}

export interface VideoEstimateRequest {
  mode: VideoMode;
  provider: string;
  model: string;
  prompt: string;
  negative_prompt: string | null;
  duration: number;
  resolution: string;
  aspect_ratio: string;
  audio: boolean;
  fps: number | null;
  image_id: string | null;
  last_image_id: string | null;
  max_cost_usd: number | null;
}

/**
 * `params` tiene dos formas distintas en el contrato (medido en vivo contra el
 * backend real): el estimate devuelve `negative_prompt` dentro de `params`,
 * pero VideoTaskRead (POST /tasks y GET /tasks) lo manda como campo de primer
 * nivel y `params` NO lo incluye. VideoTaskParams es la forma comun.
 */
export interface VideoTaskParams {
  duration: number;
  resolution: string;
  aspect_ratio: string;
  audio: boolean;
  fps: number | null;
}

export interface VideoEstimateParams extends VideoTaskParams {
  negative_prompt: string | null;
}

export interface VideoCostEstimate {
  /** Null cuando la resolucion no tiene tarifa publicada (unpriced_resolutions, code no_pricing). */
  cost_usd: number | null;
  currency: string;
  is_estimate: boolean;
  price_per_second: number | null;
  duration_seconds: number;
  resolution: string;
  audio: boolean;
  pricing_updated: string;
  note: string | null;
}

export interface VideoCostGuard {
  max_cost_usd: number;
  effective_ceiling_usd: number;
  would_block: boolean;
  block_code: string | null;
  warning: string | null;
}

export interface VideoBudget {
  window_hours: number;
  budget_usd: number;
  spent_usd: number;
  remaining_usd: number;
  would_exceed: boolean;
}

export interface VideoEstimateResponse {
  provider: string;
  model: string;
  mode: VideoMode;
  params: VideoEstimateParams;
  normalization_notes: string[];
  cost_estimate: VideoCostEstimate;
  cost_guard: VideoCostGuard;
  budget: VideoBudget;
}

export interface VideoTaskCreate extends VideoEstimateRequest {
  title: string | null;
}

export interface VideoCostActual {
  cost_usd: number | null;
  is_estimate: boolean;
  source: string;
  points?: number;
}

export interface VideoTaskRead {
  task_id: string;
  mode: VideoMode;
  provider: string;
  model: string;
  model_label: string;
  status: VideoTaskStatus;
  title: string | null;
  prompt: string;
  negative_prompt: string | null;
  params: VideoTaskParams;
  normalization_notes: string[];
  cost_estimate: VideoCostEstimate;
  cost_actual: VideoCostActual | null;
  video_url: string | null;
  provider_video_url: string | null;
  source_image_url: string | null;
  last_image_url: string | null;
  error: string | null;
  error_code: string | null;
  progress: number | null;
  poll_count: number;
  is_mock: boolean;
  created_at: string;
  updated_at: string;
  completed_at: string | null;
  expires_at_hint: string | null;
  duration_ms: number | null;
}

export interface VideoTaskStatusRead {
  task_id: string;
  status: VideoTaskStatus;
  progress: number | null;
  poll_count: number;
  updated_at: string;
  completed_at: string | null;
  video_url: string | null;
  cost_actual_usd: number | null;
  duration_ms: number | null;
  error: string | null;
  error_code: string | null;
}

export interface VideoTaskListResponse {
  items: VideoTaskRead[];
  total: number;
  limit: number;
  offset: number;
}

export interface VideoUploadResponse {
  image_id: string;
  image_url: string;
  filename: string;
  content_type: string;
  width: number;
  height: number;
  bytes: number;
}

export interface VideoBudgetResponse {
  window_hours: number;
  budget_usd: number;
  spent_usd: number;
  remaining_usd: number;
  task_count: number;
}
