import type { ReactNode } from "react";
import Button from "../atoms/Button";
import Input from "../atoms/Input";
import Label from "../atoms/Label";
import Range from "../atoms/Range";
import Select from "../atoms/Select";
import Textarea from "../atoms/Textarea";
import CostEstimate, { type CostEstimateVisualState } from "../molecules/CostEstimate";
import { MockBadge } from "../molecules/VideoStatusBadge";
import VideoImageInput, { type VideoImageInputUploadProps } from "./VideoImageInput";
import type { DurationChoice, ResolutionChoice } from "../../hooks/useVideoModels";
import type { VideoFormState } from "../useVideoStudio";
import type { VideoEstimateResponse, VideoModelSpec, VideoProviderInfo } from "../../types/video";

const MODE_OPTIONS: { value: VideoFormState["mode"]; label: string }[] = [
  { value: "t2v", label: "Text" },
  { value: "i2v", label: "Image" },
  { value: "first_last", label: "First + Last" },
];

interface Props {
  providers: VideoProviderInfo[];
  modelsStatus: "loading" | "success" | "error";
  modelsError: string | null;
  maxCostUsdGlobal: number;
  form: VideoFormState;
  setField: <K extends keyof VideoFormState>(key: K, value: VideoFormState[K]) => void;
  provider: VideoProviderInfo | undefined;
  spec: VideoModelSpec | undefined;
  durationChoice: DurationChoice;
  resolutionChoices: ResolutionChoice[];
  durationForced: boolean;
  forcedDurationValue: number | null;
  durationForcedByMode: boolean;
  costState: CostEstimateVisualState;
  estimate: VideoEstimateResponse | null;
  estimateErrorMessage: string | null;
  ctaDisabled: boolean;
  ctaLabel: string;
  ctaReason: string | null;
  firstImageInput: VideoImageInputUploadProps;
  lastImageInput: VideoImageInputUploadProps & { disabled?: boolean; disabledReason?: string | null };
  onSubmit: () => void;
}

function GroupHeader({ children }: { children: ReactNode }) {
  return (
    <h3 className="mb-3 text-xs font-semibold uppercase tracking-wide text-app-subtext">
      {children}
    </h3>
  );
}

function ReadOnlyChip({ children }: { children: ReactNode }) {
  return (
    <span className="rounded-md bg-app-input px-2 py-1 text-xs text-app-subtext">{children}</span>
  );
}

interface SegmentOption<T extends string | number> {
  value: T;
  label: ReactNode;
  disabled?: boolean;
}

function SegmentedField<T extends string | number>({
  legend,
  name,
  options,
  value,
  onChange,
}: {
  legend: string;
  name: string;
  options: SegmentOption<T>[];
  value: T;
  onChange: (value: T) => void;
}) {
  return (
    <fieldset className="flex flex-wrap gap-2">
      <legend className="sr-only">{legend}</legend>
      {options.map((option) => {
        const selected = option.value === value;
        return (
          <label
            key={String(option.value)}
            className={`min-h-9 cursor-pointer rounded-lg border px-3 py-1.5 text-center text-sm transition-colors has-[:focus-visible]:outline has-[:focus-visible]:outline-2 has-[:focus-visible]:outline-offset-2 has-[:focus-visible]:outline-app-accent ${
              option.disabled
                ? "cursor-not-allowed border-app-border bg-app-input text-app-subtext opacity-50"
                : selected
                  ? "border-app-accent bg-app-accent/15 text-app-text"
                  : "border-app-border bg-app-input text-app-subtext hover:text-app-text"
            }`}
          >
            <input
              type="radio"
              name={name}
              value={String(option.value)}
              checked={selected}
              disabled={option.disabled}
              onChange={() => onChange(option.value)}
              className="sr-only"
            />
            {option.label}
          </label>
        );
      })}
    </fieldset>
  );
}

export default function VideoGenerateForm({
  providers,
  modelsStatus,
  modelsError,
  maxCostUsdGlobal,
  form,
  setField,
  provider,
  spec,
  durationChoice,
  resolutionChoices,
  durationForced,
  forcedDurationValue,
  durationForcedByMode,
  costState,
  estimate,
  estimateErrorMessage,
  ctaDisabled,
  ctaLabel,
  ctaReason,
  firstImageInput,
  lastImageInput,
  onSubmit,
}: Props) {
  const requiresI2v = form.mode === "i2v";
  const requiresFirstLast = form.mode === "first_last";
  const models = (provider?.models ?? []).filter((m) =>
    requiresI2v ? m.supports_i2v : requiresFirstLast ? m.supports_first_last : m.supports_t2v
  );

  return (
    <form
      className="flex h-full flex-col rounded-xl border border-app-border bg-app-card"
      onSubmit={(e) => {
        e.preventDefault();
        onSubmit();
      }}
    >
      <div className="flex-1 space-y-6 overflow-y-auto p-4">
        {modelsStatus === "loading" ? (
          <p className="text-sm text-app-subtext">Loading models...</p>
        ) : modelsStatus === "error" ? (
          <p className="text-sm text-red-300">{modelsError}</p>
        ) : (
          <>
            <div>
              <GroupHeader>Engine</GroupHeader>
              <div className="mb-3">
                <SegmentedField
                  legend="Mode"
                  name="video-mode"
                  value={form.mode}
                  onChange={(v) => setField("mode", v)}
                  options={MODE_OPTIONS}
                />
              </div>
              <div className="grid grid-cols-2 gap-3">
                <div>
                  <Label htmlFor="video-provider">Provider</Label>
                  <Select
                    id="video-provider"
                    options={providers.map((p) => ({ value: p.name, label: p.label }))}
                    value={form.provider}
                    onChange={(e) => setField("provider", e.target.value)}
                  />
                </div>
                <div>
                  <Label htmlFor="video-model">Model</Label>
                  <Select
                    id="video-model"
                    options={models.map((m) => ({ value: m.id, label: m.label }))}
                    value={form.model}
                    onChange={(e) => setField("model", e.target.value)}
                  />
                </div>
              </div>
              {spec ? (
                <div className="mt-2 space-y-1">
                  <div className="flex flex-wrap items-center gap-2 text-xs text-app-subtext">
                    <span>Typical wait: {spec.typical_wait}</span>
                    {provider?.is_mock ? <MockBadge /> : null}
                    {provider && !provider.key_configured ? (
                      <span className="rounded-full bg-amber-400/10 px-2 py-0.5 text-[10px] font-medium text-amber-300">
                        Key required
                      </span>
                    ) : null}
                    {spec.deprecated_on ? (
                      <span className="rounded-full bg-zinc-400/10 px-2 py-0.5 text-[10px] font-medium text-zinc-300">
                        Deprecated on {spec.deprecated_on}
                      </span>
                    ) : null}
                  </div>
                  {spec.notes ? <p className="text-xs text-app-subtext">{spec.notes}</p> : null}
                </div>
              ) : null}
            </div>

            <div>
              <GroupHeader>Shot</GroupHeader>
              {requiresI2v ? (
                <div className="mb-4">
                  <VideoImageInput label="Source image" {...firstImageInput} />
                </div>
              ) : null}
              {requiresFirstLast ? (
                <div className="relative mb-4">
                  <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
                    <VideoImageInput label="First frame" {...firstImageInput} />
                    <VideoImageInput label="Last frame" {...lastImageInput} />
                  </div>
                  <span
                    className="pointer-events-none absolute left-1/2 top-1/2 -translate-x-1/2 -translate-y-1/2 rotate-90 text-app-subtext sm:rotate-0"
                    aria-hidden="true"
                  >
                    &rarr;
                  </span>
                </div>
              ) : null}
              <Label htmlFor="video-prompt">Prompt</Label>
              <Textarea
                id="video-prompt"
                className="min-h-[140px] resize-y"
                placeholder="Describe the shot: subject, action, camera move, lighting."
                value={form.prompt}
                onChange={(e) => setField("prompt", e.target.value)}
                required
              />
            </div>

            {spec ? (
              <div>
                <GroupHeader>Output</GroupHeader>
                <div className="space-y-4">
                  <div>
                    <Label>
                      Duration<span className="font-normal"> (s)</span>
                    </Label>
                    {durationChoice.kind === "discrete" ? (
                      <SegmentedField
                        legend="Duration"
                        name="video-duration"
                        value={durationForced ? (forcedDurationValue ?? form.duration) : form.duration}
                        onChange={(v) => setField("duration", v)}
                        options={durationChoice.values.map((d) => ({
                          value: d,
                          label: `${d}s`,
                          disabled: durationForced && d !== forcedDurationValue,
                        }))}
                      />
                    ) : (
                      <div className="flex items-center gap-3">
                        <Range
                          min={durationChoice.min}
                          max={durationChoice.max}
                          value={form.duration}
                          onChange={(e) => setField("duration", Number(e.target.value))}
                        />
                        <Input
                          type="number"
                          className="w-20 text-center tabular-nums"
                          min={durationChoice.min}
                          max={durationChoice.max}
                          value={form.duration}
                          onChange={(e) => setField("duration", Number(e.target.value))}
                        />
                      </div>
                    )}
                    {durationForced ? (
                      <p className="mt-1.5 text-xs text-amber-300">
                        {durationForcedByMode
                          ? `First and last frame runs are always ${forcedDurationValue}s on this model.`
                          : `${form.resolution} locks duration to ${forcedDurationValue}s on this model. Switch to another resolution to pick another duration.`}
                      </p>
                    ) : null}
                  </div>

                  <div>
                    <Label>Resolution</Label>
                    {resolutionChoices.length === 1 ? (
                      <ReadOnlyChip>{resolutionChoices[0].resolution}</ReadOnlyChip>
                    ) : (
                      <SegmentedField
                        legend="Resolution"
                        name="video-resolution"
                        value={form.resolution}
                        onChange={(v) => setField("resolution", v)}
                        options={resolutionChoices.map((r) => ({
                          value: r.resolution,
                          label: (
                            <span className="flex flex-col leading-tight">
                              <span>{r.resolution}</span>
                              <span
                                className={`text-[10px] tabular-nums ${
                                  r.hasRate ? "text-app-subtext" : "text-amber-300"
                                }`}
                              >
                                {r.hasRate ? `$${(r.pricePerSecond ?? 0).toFixed(2)}/s` : "no rate"}
                              </span>
                            </span>
                          ),
                        }))}
                      />
                    )}
                  </div>

                  <div>
                    <Label>Aspect ratio</Label>
                    {spec.aspect_ratios.length <= 1 ? (
                      <ReadOnlyChip>{spec.aspect_ratios[0]}</ReadOnlyChip>
                    ) : (
                      <SegmentedField
                        legend="Aspect ratio"
                        name="video-aspect-ratio"
                        value={form.aspectRatio}
                        onChange={(v) => setField("aspectRatio", v)}
                        options={spec.aspect_ratios.map((a) => ({ value: a, label: a }))}
                      />
                    )}
                  </div>

                  {spec.audio_mode === "always" ? (
                    <ReadOnlyChip>Audio: always on</ReadOnlyChip>
                  ) : (
                    <label className="inline-flex items-center gap-2 text-sm text-app-text">
                      <input
                        type="checkbox"
                        checked={form.audio}
                        onChange={(e) => setField("audio", e.target.checked)}
                        className="size-4 rounded accent-app-accent"
                      />
                      Generate audio
                    </label>
                  )}

                  {spec.fps_options.length > 0 ? (
                    <div>
                      <Label>Frame rate</Label>
                      <SegmentedField
                        legend="Frame rate"
                        name="video-fps"
                        value={form.fps ?? spec.fps_options[0]}
                        onChange={(v) => setField("fps", v)}
                        options={spec.fps_options.map((f) => ({ value: f, label: String(f) }))}
                      />
                    </div>
                  ) : null}
                </div>
              </div>
            ) : null}

            {spec ? (
              <details className="group">
                <summary className="cursor-pointer list-none text-xs font-semibold uppercase tracking-wide text-app-subtext hover:text-app-text">
                  <span className="inline-block transition-transform group-open:rotate-90">
                    &rsaquo;
                  </span>{" "}
                  Advanced
                </summary>
                <div className="mt-3 space-y-4">
                  {spec.supports_negative_prompt ? (
                    <div>
                      <Label htmlFor="video-negative-prompt">Negative prompt</Label>
                      <Textarea
                        id="video-negative-prompt"
                        className="min-h-[72px]"
                        placeholder="What to keep out of the shot."
                        value={form.negativePrompt}
                        onChange={(e) => setField("negativePrompt", e.target.value)}
                      />
                    </div>
                  ) : null}
                  <div>
                    <Label htmlFor="video-title" optional>
                      Title
                    </Label>
                    <Input
                      id="video-title"
                      placeholder="A short label for the queue"
                      value={form.title}
                      onChange={(e) => setField("title", e.target.value)}
                    />
                  </div>
                  <div>
                    <Label htmlFor="video-max-cost">Cost ceiling for this run</Label>
                    <Input
                      id="video-max-cost"
                      type="number"
                      step="0.25"
                      placeholder={String(maxCostUsdGlobal)}
                      value={form.maxCostUsd ?? ""}
                      onChange={(e) =>
                        setField("maxCostUsd", e.target.value === "" ? null : Number(e.target.value))
                      }
                    />
                    <p className="mt-1 text-xs text-app-subtext">
                      Can only lower the {maxCostUsdGlobal} limit, never raise it.
                    </p>
                  </div>
                </div>
              </details>
            ) : null}
          </>
        )}
      </div>

      <div className="shrink-0 space-y-3 border-t border-app-border p-4">
        <CostEstimate state={costState} estimate={estimate} errorMessage={estimateErrorMessage} />
        {ctaReason ? <p className="text-xs text-amber-300">{ctaReason}</p> : null}
        <Button type="submit" variant="primary" className="w-full" disabled={ctaDisabled}>
          {ctaLabel}
        </Button>
      </div>
    </form>
  );
}
