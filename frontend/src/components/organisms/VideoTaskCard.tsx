import { useEffect, useRef, useState } from "react";
import { videoClient } from "../../api/videoClient";
import { formatElapsedMs, formatUsd, parseIsoUtcMs } from "../../lib/utils";
import { videoErrorMessage } from "../../lib/videoMicrocopy";
import type { VideoTaskRead } from "../../types/video";
import VideoStatusBadge, { MockBadge } from "../molecules/VideoStatusBadge";

interface Props {
  task: VideoTaskRead;
  elapsedMs: number;
  /** typical_wait del spec del modelo usado por esta task, literal del contrato. */
  typicalWait: string | null;
  onCancel: (taskId: string) => void;
  onDelete: (taskId: string) => void;
  onReuseSettings: (task: VideoTaskRead) => void;
}

const EMPTY_SLOT_CLASS =
  "flex h-full w-full items-center justify-center border border-dashed border-app-border bg-app-bg/40 text-center";

function ActionButton({ children, onClick }: { children: React.ReactNode; onClick: () => void }) {
  return (
    <button
      type="button"
      onClick={onClick}
      className="rounded-md px-2 py-1 text-[11px] font-medium text-app-subtext transition-colors hover:text-app-text focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-app-accent"
    >
      {children}
    </button>
  );
}

function ActionLink({ href, download, children }: { href: string; download?: boolean; children: React.ReactNode }) {
  return (
    <a
      href={href}
      download={download}
      target={download ? undefined : "_blank"}
      rel={download ? undefined : "noreferrer"}
      className="rounded-md px-2 py-1 text-[11px] font-medium text-app-subtext transition-colors hover:text-app-text focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-app-accent"
    >
      {children}
    </a>
  );
}

export default function VideoTaskCard({
  task,
  elapsedMs,
  typicalWait,
  onCancel,
  onDelete,
  onReuseSettings,
}: Props) {
  const [promptOpen, setPromptOpen] = useState(false);
  const [confirmDelete, setConfirmDelete] = useState(false);
  const confirmTimerRef = useRef<ReturnType<typeof setTimeout> | null>(null);
  const deleteFocusedRef = useRef(false);

  const clearConfirmTimer = () => {
    if (confirmTimerRef.current) {
      clearTimeout(confirmTimerRef.current);
      confirmTimerRef.current = null;
    }
  };

  // El estado "Confirm?" no expira mientras el boton tenga el foco (9.7 del design spec):
  // un usuario de teclado o lector de pantalla puede tardar mas de 3s en confirmar.
  const scheduleConfirmExpiry = () => {
    clearConfirmTimer();
    if (deleteFocusedRef.current) return;
    confirmTimerRef.current = setTimeout(() => setConfirmDelete(false), 3000);
  };

  useEffect(() => () => clearConfirmTimer(), []);

  const handleDeleteClick = () => {
    if (!confirmDelete) {
      setConfirmDelete(true);
      scheduleConfirmExpiry();
      return;
    }
    clearConfirmTimer();
    setConfirmDelete(false);
    onDelete(task.task_id);
  };

  const displayTitle = task.title || task.prompt;
  const videoSrc = task.video_url ? videoClient.videoFileUrl(task.video_url) : null;

  const expiresSoon =
    task.status === "completed" && task.expires_at_hint
      ? parseIsoUtcMs(task.expires_at_hint) - Date.now()
      : null;
  const expiresWithin24h = expiresSoon != null && expiresSoon > 0 && expiresSoon < 24 * 3600 * 1000;

  return (
    <div className="rounded-xl border border-app-border bg-app-card p-4">
      <div className="mb-2 flex items-start justify-between gap-2">
        <div className="flex items-center gap-1.5">
          <VideoStatusBadge status={task.status} />
          {task.is_mock ? <MockBadge /> : null}
        </div>
        <button
          type="button"
          onClick={handleDeleteClick}
          onFocus={() => {
            deleteFocusedRef.current = true;
            clearConfirmTimer();
          }}
          onBlur={() => {
            deleteFocusedRef.current = false;
            if (confirmDelete) scheduleConfirmExpiry();
          }}
          className={`shrink-0 text-xs transition-colors focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-app-accent ${
            confirmDelete ? "font-medium text-red-400" : "text-app-subtext hover:text-red-400"
          }`}
        >
          {confirmDelete ? "Confirm?" : "Delete"}
        </button>
      </div>

      <button
        type="button"
        onClick={() => setPromptOpen((v) => !v)}
        title="View full prompt"
        className="line-clamp-1 w-full text-left text-sm font-medium text-app-text focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-app-accent"
      >
        {displayTitle}
      </button>
      {promptOpen ? (
        <p className="mt-1 whitespace-pre-wrap text-xs text-app-subtext">{task.prompt}</p>
      ) : null}

      <div className="relative my-2 aspect-video w-full overflow-hidden rounded-lg">
        {task.source_image_url ? (
          <img
            src={task.source_image_url}
            alt={task.last_image_url ? "First frame" : "Source image"}
            className="absolute left-2 top-2 z-[2] size-10 rounded-md border border-app-border object-cover"
          />
        ) : null}
        {task.last_image_url ? (
          <img
            src={task.last_image_url}
            alt="Last frame"
            className="absolute right-2 top-2 z-[2] size-10 rounded-md border border-app-border object-cover"
          />
        ) : null}

        {task.status === "queued" ? (
          <div className={EMPTY_SLOT_CLASS}>
            <div>
              <p className="text-xs text-app-subtext">Waiting for the provider</p>
              <p className="mt-1 text-[11px] tabular-nums text-app-subtext">{formatElapsedMs(elapsedMs)}</p>
            </div>
          </div>
        ) : null}

        {task.status === "running" ? (
          <div className="relative flex h-full w-full items-center justify-center overflow-hidden border border-dashed border-app-border bg-app-bg/40">
            <div
              className="absolute inset-0 animate-pulse bg-app-input/60 motion-reduce:animate-none"
              aria-hidden="true"
            />
            <div className="relative z-[1] text-center">
              <p className="text-sm tabular-nums text-app-text">{formatElapsedMs(elapsedMs)}</p>
              <p className="mt-1 text-[11px] text-app-subtext">
                Typical wait: {typicalWait ?? "varies"}
              </p>
              <p className="mt-2 text-[11px] text-app-subtext">
                Safe to close this page. Generation continues on the server.
              </p>
              {elapsedMs > 15 * 60 * 1000 ? (
                <p className="mt-1 text-[11px] text-app-subtext">
                  Still working. Long queues are normal for this provider.
                </p>
              ) : null}
            </div>
          </div>
        ) : null}

        {task.status === "completed" ? (
          videoSrc ? (
            <video
              controls
              preload="metadata"
              playsInline
              className="h-full w-full bg-black object-contain transition-opacity duration-200"
              src={videoSrc}
              aria-label={`Generated video: ${displayTitle.slice(0, 60)}`}
            />
          ) : (
            <div className={EMPTY_SLOT_CLASS}>
              <p className="text-xs text-app-subtext">This generation has no file yet.</p>
            </div>
          )
        ) : null}

        {task.status === "failed" ? (
          <div className="flex h-full w-full flex-col items-center justify-center gap-2 border border-red-700/50 bg-red-900/20 p-3 text-center">
            <p className="text-sm text-red-300">{videoErrorMessage(task.error_code)}</p>
            <details className="w-full text-left">
              <summary className="cursor-pointer text-[11px] text-app-subtext hover:text-app-text">
                Details
              </summary>
              <p className="mt-1 whitespace-pre-wrap text-[11px] text-app-subtext">
                code: {task.error_code ?? "unknown"}
                {task.error ? `\n${task.error}` : ""}
              </p>
            </details>
          </div>
        ) : null}

        {task.status === "expired" ? (
          <div className={EMPTY_SLOT_CLASS}>
            <p className="text-xs text-app-subtext">The provider no longer hosts this file.</p>
          </div>
        ) : null}

        {task.status === "cancelled" ? (
          <div className={`${EMPTY_SLOT_CLASS} opacity-80`}>
            <p className="text-xs text-app-subtext">Cancelled before it finished.</p>
          </div>
        ) : null}
      </div>

      <p className="truncate text-[11px] text-app-subtext">
        {task.provider}/{task.model} &middot; {task.params.duration}s &middot; {task.params.resolution}{" "}
        &middot; {task.params.audio ? "audio" : "no audio"}
      </p>

      <p className="mt-1 text-xs tabular-nums">
        {task.is_mock ? (
          <span className="text-app-subtext">$0.00 (mock)</span>
        ) : task.cost_actual ? (
          <>
            <span
              className={
                task.cost_actual.cost_usd != null &&
                task.cost_estimate.cost_usd != null &&
                task.cost_actual.cost_usd > task.cost_estimate.cost_usd
                  ? "font-medium text-amber-300"
                  : "font-medium text-app-text"
              }
            >
              {task.cost_actual.cost_usd != null ? formatUsd(task.cost_actual.cost_usd) : "--"}
            </span>{" "}
            <span className="text-app-subtext">
              est. {task.cost_estimate.cost_usd != null ? formatUsd(task.cost_estimate.cost_usd) : "--"}
            </span>
          </>
        ) : (
          <span className="text-app-subtext">
            Est. {task.cost_estimate.cost_usd != null ? formatUsd(task.cost_estimate.cost_usd) : "--"}
          </span>
        )}
      </p>
      {task.cost_actual &&
      task.cost_actual.cost_usd != null &&
      task.cost_estimate.cost_usd != null &&
      task.cost_actual.cost_usd > task.cost_estimate.cost_usd ? (
        <p className="text-[11px] text-amber-300">The provider billed more than the estimate.</p>
      ) : null}

      {task.status === "cancelled" && task.error ? (
        <p className="mt-1 text-[11px] text-amber-300">
          Cancelling only stops polling here. The provider may still bill this generation.
        </p>
      ) : null}

      {expiresWithin24h ? (
        <p className="mt-1 text-[11px] text-amber-300">
          The provider copy expires in {formatElapsedMs(expiresSoon as number)}. Download it if you want
          to keep it.
        </p>
      ) : null}

      <div className="mt-1.5 flex items-center justify-between">
        <span className="text-[10px] text-app-subtext">
          {new Date(parseIsoUtcMs(task.created_at)).toLocaleTimeString([], {
            hour: "2-digit",
            minute: "2-digit",
          })}
          {task.duration_ms != null ? ` · ${formatElapsedMs(task.duration_ms)}` : ""}
        </span>
        <div className="flex items-center gap-1">
          {task.status === "queued" || task.status === "running" ? (
            <ActionButton onClick={() => onCancel(task.task_id)}>Cancel</ActionButton>
          ) : null}
          {task.status === "completed" && videoSrc ? (
            <>
              <ActionLink href={videoSrc} download>
                Download
              </ActionLink>
              <ActionLink href={videoSrc}>Open</ActionLink>
            </>
          ) : null}
          {task.status !== "queued" && task.status !== "running" ? (
            <ActionButton onClick={() => onReuseSettings(task)}>Reuse settings</ActionButton>
          ) : null}
        </div>
      </div>
    </div>
  );
}
