import type { VideoTaskStatus } from "../../types/video";

const STATUS_LABEL: Record<VideoTaskStatus, string> = {
  queued: "Queued",
  running: "Running",
  completed: "Ready",
  failed: "Failed",
  expired: "Expired",
  cancelled: "Cancelled",
};

const STATUS_CLASS: Record<VideoTaskStatus, string> = {
  queued: "bg-amber-400/10 text-amber-300",
  running: "bg-sky-400/10 text-sky-300",
  completed: "bg-green-400/10 text-green-300",
  failed: "bg-red-400/10 text-red-300",
  expired: "bg-zinc-400/10 text-zinc-300",
  cancelled: "bg-zinc-400/10 text-zinc-400",
};

interface Props {
  status: VideoTaskStatus;
}

export default function VideoStatusBadge({ status }: Props) {
  return (
    <span
      className={`inline-flex items-center gap-1.5 rounded-full px-2 py-0.5 text-[10px] font-medium ${STATUS_CLASS[status]}`}
    >
      {status === "queued" ? (
        <span className="size-1.5 rounded-full bg-amber-300" aria-hidden="true" />
      ) : null}
      {status === "running" ? (
        <span
          className="size-1.5 rounded-full bg-sky-300 animate-pulse motion-reduce:animate-none"
          aria-hidden="true"
        />
      ) : null}
      {STATUS_LABEL[status]}
    </span>
  );
}

export function MockBadge() {
  return (
    <span className="rounded-full bg-app-accent/10 px-2 py-0.5 text-[10px] font-medium text-purple-300">
      Mock
    </span>
  );
}
