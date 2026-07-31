import { formatUsd } from "../../lib/utils";
import { costGuardBlockedMessage, dailyBudgetBlockedMessage, videoErrorMessage } from "../../lib/videoMicrocopy";
import type { VideoEstimateResponse } from "../../types/video";

export type CostEstimateVisualState = "idle" | "estimating" | "ok" | "warning" | "blocked";

interface Props {
  state: CostEstimateVisualState;
  /** Ultima estimacion correcta conocida. Se mantiene visible (con opacidad reducida)
   * mientras `state === "estimating"`, para no borrar el precio bajo el cursor del usuario. */
  estimate: VideoEstimateResponse | null;
  /** Motivo textual cuando `state === "blocked"` por un fallo de la peticion de estimate
   * (en vez de por cost_guard/budget, que ya traen sus propios numeros). */
  errorMessage: string | null;
}

export default function CostEstimate({ state, estimate, errorMessage }: Props) {
  const cost = estimate?.cost_estimate ?? null;
  const guard = estimate?.cost_guard ?? null;
  const budget = estimate?.budget ?? null;

  const containerClass =
    state === "blocked"
      ? "border-red-700/50 bg-red-900/20"
      : state === "warning"
        ? "border-amber-700/50 bg-amber-900/20"
        : "border-app-border bg-app-bg/40";

  const blockedMessages: string[] = [];
  if (guard?.would_block) {
    // Sin tarifa (cost_usd null) el guardarrail bloquea igual (contrato 1.6.3) pero no hay
    // cifra real que citar: se reutiliza el mismo texto que el aviso no_pricing.
    blockedMessages.push(
      cost?.cost_usd != null
        ? costGuardBlockedMessage(cost.cost_usd, guard.effective_ceiling_usd)
        : videoErrorMessage("no_pricing")
    );
  }
  if (budget?.would_exceed) {
    blockedMessages.push(dailyBudgetBlockedMessage(budget.budget_usd, budget.remaining_usd));
  }
  if (blockedMessages.length === 0 && errorMessage) {
    blockedMessages.push(errorMessage);
  }

  const showBudgetLine =
    budget != null &&
    !budget.would_exceed &&
    cost?.cost_usd != null &&
    budget.remaining_usd > 0 &&
    cost.cost_usd / budget.remaining_usd > 0.25;

  return (
    <div className={`rounded-lg border p-3 ${containerClass}`} role="status">
      <div className="flex items-baseline gap-2">
        <span
          className={`text-3xl font-semibold tabular-nums ${
            cost?.cost_usd == null ? "text-app-subtext" : "text-app-text"
          } ${state === "estimating" ? "opacity-60" : ""}`}
        >
          {cost?.cost_usd != null ? formatUsd(cost.cost_usd) : "$--.--"}
        </span>
        {state === "estimating" ? (
          <span
            className="size-1.5 rounded-full bg-app-accent animate-pulse motion-reduce:animate-none"
            aria-hidden="true"
          />
        ) : null}
        {cost?.is_estimate ? <span className="text-xs text-app-subtext">estimated</span> : null}
      </div>

      {cost ? (
        <p className="mt-1 text-xs tabular-nums text-app-subtext">
          {cost.price_per_second != null
            ? `${formatUsd(cost.price_per_second)}/s x ${cost.duration_seconds}s`
            : "no rate"}{" "}
          &middot; {cost.resolution} &middot; {cost.audio ? "audio on" : "no audio"}
        </p>
      ) : (
        <p className="mt-1 text-xs text-app-subtext">Pick a model to see the price.</p>
      )}

      {estimate && estimate.normalization_notes.length > 0 ? (
        <div className="mt-2 space-y-1">
          <p className="text-xs text-amber-300">Adjusted for this model:</p>
          {estimate.normalization_notes.map((note, i) => (
            <p key={i} className="text-xs text-amber-300">
              ^ {note}
            </p>
          ))}
        </div>
      ) : null}

      {state === "warning" && guard?.warning ? (
        <p className="mt-2 text-xs text-amber-200">{guard.warning}</p>
      ) : null}

      {state === "blocked" && blockedMessages.length > 0 ? (
        <div className="mt-2 space-y-1">
          {blockedMessages.map((msg, i) => (
            <p key={i} className="text-sm text-red-300">
              {msg}
            </p>
          ))}
        </div>
      ) : null}

      {showBudgetLine && budget && cost?.cost_usd != null ? (
        <p className="mt-2 text-xs tabular-nums text-app-subtext">
          Uses {formatUsd(cost.cost_usd)} of the {formatUsd(budget.remaining_usd)} left today.
        </p>
      ) : null}
    </div>
  );
}
