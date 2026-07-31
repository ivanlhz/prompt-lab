import { z } from "zod";

/**
 * Esquemas zod para validar en runtime las respuestas de video del backend
 * (models, estimate, task y status), siguiendo el patron de schemas/experiment.ts.
 */

export const videoModeSchema = z.enum(["t2v", "i2v", "first_last"]);

export const videoTaskStatusSchema = z.enum([
  "queued",
  "running",
  "completed",
  "failed",
  "expired",
  "cancelled",
]);

export const videoModelSpecSchema = z.object({
  id: z.string(),
  label: z.string(),
  durations: z.array(z.number()).nullable(),
  duration_range: z.tuple([z.number(), z.number()]).nullable(),
  resolutions: z.array(z.string()),
  aspect_ratios: z.array(z.string()),
  default_duration: z.number(),
  default_resolution: z.string(),
  default_aspect_ratio: z.string(),
  audio_mode: z.string(),
  default_audio: z.boolean(),
  supports_t2v: z.boolean(),
  supports_i2v: z.boolean(),
  supports_first_last: z.boolean(),
  first_last_forces_duration: z.number().nullable(),
  accepts_local_image: z.boolean(),
  forces_max_duration_at: z.array(z.string()),
  forced_duration_value: z.number().nullable(),
  fps_options: z.array(z.number()),
  default_fps: z.number().nullable(),
  supports_negative_prompt: z.boolean(),
  typical_wait: z.string(),
  deprecated_on: z.string().nullable(),
  notes: z.string().nullable(),
  price_per_second: z.record(z.string(), z.number()),
  unpriced_resolutions: z.array(z.string()),
});

export const videoProviderInfoSchema = z.object({
  name: z.string(),
  label: z.string(),
  key_env: z.string(),
  key_configured: z.boolean(),
  is_mock: z.boolean(),
  notes: z.string().nullable(),
  models: z.array(videoModelSpecSchema),
});

export const videoModelsResponseSchema = z.object({
  pricing_updated: z.string(),
  currency: z.string(),
  mock_enabled: z.boolean(),
  max_cost_usd: z.number(),
  providers: z.array(videoProviderInfoSchema),
});

/**
 * `params` tiene dos formas distintas en el contrato (medido en vivo contra el
 * backend real): el estimate devuelve `negative_prompt` dentro de `params`,
 * pero VideoTaskRead (POST /tasks y GET /tasks) lo manda como campo de primer
 * nivel y `params` NO lo incluye. videoTaskParamsSchema es la forma comun
 * (duration/resolution/aspect_ratio/audio/fps); videoEstimateParamsSchema la
 * extiende solo para el estimate.
 */
export const videoTaskParamsSchema = z.object({
  duration: z.number(),
  resolution: z.string(),
  aspect_ratio: z.string(),
  audio: z.boolean(),
  fps: z.number().nullable(),
});

export const videoEstimateParamsSchema = videoTaskParamsSchema.extend({
  negative_prompt: z.string().nullable(),
});

export const videoCostEstimateSchema = z.object({
  // Null cuando la resolucion no tiene tarifa publicada (unpriced_resolutions,
  // code no_pricing): contrato seccion 3.2.
  cost_usd: z.number().nullable(),
  currency: z.string(),
  is_estimate: z.boolean(),
  price_per_second: z.number().nullable(),
  duration_seconds: z.number(),
  resolution: z.string(),
  audio: z.boolean(),
  pricing_updated: z.string(),
  note: z.string().nullable(),
});

export const videoCostGuardSchema = z.object({
  max_cost_usd: z.number(),
  effective_ceiling_usd: z.number(),
  would_block: z.boolean(),
  block_code: z.string().nullable(),
  warning: z.string().nullable(),
});

export const videoBudgetSchema = z.object({
  window_hours: z.number(),
  budget_usd: z.number(),
  spent_usd: z.number(),
  remaining_usd: z.number(),
  would_exceed: z.boolean(),
});

export const videoEstimateResponseSchema = z.object({
  provider: z.string(),
  model: z.string(),
  mode: videoModeSchema,
  params: videoEstimateParamsSchema,
  normalization_notes: z.array(z.string()),
  cost_estimate: videoCostEstimateSchema,
  cost_guard: videoCostGuardSchema,
  budget: videoBudgetSchema,
});

export const videoCostActualSchema = z.object({
  cost_usd: z.number().nullable(),
  is_estimate: z.boolean(),
  source: z.string(),
  points: z.number().optional(),
});

export const videoTaskReadSchema = z.object({
  task_id: z.string(),
  mode: videoModeSchema,
  provider: z.string(),
  model: z.string(),
  model_label: z.string(),
  status: videoTaskStatusSchema,
  title: z.string().nullable(),
  prompt: z.string(),
  negative_prompt: z.string().nullable(),
  params: videoTaskParamsSchema,
  normalization_notes: z.array(z.string()),
  cost_estimate: videoCostEstimateSchema,
  cost_actual: videoCostActualSchema.nullable(),
  video_url: z.string().nullable(),
  provider_video_url: z.string().nullable(),
  source_image_url: z.string().nullable(),
  last_image_url: z.string().nullable(),
  error: z.string().nullable(),
  error_code: z.string().nullable(),
  progress: z.number().nullable(),
  poll_count: z.number(),
  is_mock: z.boolean(),
  created_at: z.string(),
  updated_at: z.string(),
  completed_at: z.string().nullable(),
  expires_at_hint: z.string().nullable(),
  duration_ms: z.number().nullable(),
});

export const videoTaskStatusReadSchema = z.object({
  task_id: z.string(),
  status: videoTaskStatusSchema,
  progress: z.number().nullable(),
  poll_count: z.number(),
  updated_at: z.string(),
  completed_at: z.string().nullable(),
  video_url: z.string().nullable(),
  cost_actual_usd: z.number().nullable(),
  duration_ms: z.number().nullable(),
  error: z.string().nullable(),
  error_code: z.string().nullable(),
});

export const videoTaskListResponseSchema = z.object({
  items: z.array(videoTaskReadSchema),
  total: z.number(),
  limit: z.number(),
  offset: z.number(),
});

export const videoUploadResponseSchema = z.object({
  image_id: z.string(),
  image_url: z.string(),
  filename: z.string(),
  content_type: z.string(),
  width: z.number(),
  height: z.number(),
  bytes: z.number(),
});

export const videoBudgetResponseSchema = z.object({
  window_hours: z.number(),
  budget_usd: z.number(),
  spent_usd: z.number(),
  remaining_usd: z.number(),
  task_count: z.number(),
});
