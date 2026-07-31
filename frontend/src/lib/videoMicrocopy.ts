import { formatUsd } from "./utils";

/**
 * Microcopy en ingles por cada error_code del contrato de video
 * (frontend/VIDEO-STUDIO-DESIGN.md seccion 8.5). El backend manda su propio
 * detail.message, pero esta pantalla pinta siempre la version fija del spec,
 * no el texto crudo del backend (que queda solo en el panel Details).
 */
const STATIC_MESSAGES: Record<string, string> = {
  unknown_provider:
    "That provider is not available. Reload the page to refresh the model list.",
  unknown_model: "That model is not available anymore. Pick another one from the list.",
  invalid_resolution:
    "This model does not support that resolution. Pick one of the listed options.",
  invalid_duration:
    "This model does not support that duration. Pick one of the listed options.",
  unsupported_mode: "This model cannot do that. Choose a different model or a different mode.",
  missing_image: "This mode needs a source image. Add one before generating.",
  empty_prompt: "Write a prompt to generate a video.",
  provider_key_missing: "No API key for this provider. Add it in Settings and try again.",
  no_pricing:
    "No published rate for this resolution, so the cost cannot be checked against your limit. Remove the cost ceiling to run anyway.",
  submit_failed:
    "The provider rejected the request. Nothing was charged. Check the details below and try again.",
  public_url_unavailable:
    "This provider needs a public image URL and the upload host is not configured. Add Cloudinary credentials in Settings.",
  unsupported_image_format: "That file type is not supported. Use PNG, JPEG or WebP.",
  upload_too_large: "That image is too large. Use a file under the size limit and try again.",
  task_not_found: "This generation is no longer in the queue. It may have been deleted.",
  mock_fixture_missing:
    "Mock mode has no sample files. Point VIDEO_MOCK_FIXTURES_DIR at a folder with at least one MP4.",
  submit_interrupted:
    "The server restarted before this request reached the provider. Nothing was charged. Submit it again.",
  network_error:
    "Cannot reach the server. Your generations keep running, this page will catch up when the connection returns.",
};

export function costGuardBlockedMessage(costUsd: number, ceilingUsd: number): string {
  return `This run would cost ${formatUsd(costUsd)}, over your ${formatUsd(
    ceilingUsd
  )} per run limit. Shorten the clip or lower the resolution.`;
}

export function dailyBudgetBlockedMessage(budgetUsd: number, remainingUsd: number): string {
  return `This run would go over your ${formatUsd(budgetUsd)} daily budget. ${formatUsd(
    remainingUsd
  )} is left in the current 24 hour window.`;
}

export function validationErrorMessage(firstMessage: string): string {
  return `Some values are not valid: ${firstMessage}.`;
}

/** Mapea un error_code del contrato (mas contexto opcional) a la microcopy fija del design spec. */
export function videoErrorMessage(
  code: string | null | undefined,
  context?: Record<string, unknown>
): string {
  if (!code) return "Something went wrong. See the details below.";
  if (code === "cost_guard_exceeded") {
    const cost = typeof context?.cost_usd === "number" ? context.cost_usd : null;
    const ceiling =
      typeof context?.effective_ceiling_usd === "number" ? context.effective_ceiling_usd : null;
    if (cost != null && ceiling != null) return costGuardBlockedMessage(cost, ceiling);
    return "This run is over your cost limit. Shorten the clip or lower the resolution. Nothing was charged.";
  }
  if (code === "daily_budget_exceeded") {
    const budgetUsd = typeof context?.budget_usd === "number" ? context.budget_usd : null;
    const remaining = typeof context?.remaining_usd === "number" ? context.remaining_usd : null;
    if (budgetUsd != null && remaining != null) return dailyBudgetBlockedMessage(budgetUsd, remaining);
    return "This run would go over your daily budget. Nothing was charged.";
  }
  if (code === "validation_error") {
    const firstMessage = typeof context?.firstMessage === "string" ? context.firstMessage : "invalid request";
    return validationErrorMessage(firstMessage);
  }
  return STATIC_MESSAGES[code] ?? "Something went wrong. See the details below.";
}
