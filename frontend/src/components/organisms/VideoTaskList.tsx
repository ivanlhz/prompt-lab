import Button from "../atoms/Button";
import Select from "../atoms/Select";
import type { VideoModelSpec, VideoTaskRead, VideoTaskStatus } from "../../types/video";
import VideoTaskCard from "./VideoTaskCard";

interface Props {
  tasks: VideoTaskRead[];
  total: number;
  tasksStatus: "idle" | "loading" | "error";
  tasksError: string | null;
  page: number;
  totalPages: number;
  statusFilter: VideoTaskStatus | "all";
  activeCount: number;
  modelSpec: (provider: string, model: string) => VideoModelSpec | undefined;
  elapsedMsForTask: (task: VideoTaskRead) => number;
  onStatusFilterChange: (filter: VideoTaskStatus | "all") => void;
  onRefresh: () => void;
  onPageChange: (page: number) => void;
  onCancel: (taskId: string) => void;
  onDelete: (taskId: string) => void;
  onReuseSettings: (task: VideoTaskRead) => void;
}

const FILTER_OPTIONS: { value: VideoTaskStatus | "all"; label: string }[] = [
  { value: "all", label: "All statuses" },
  { value: "queued", label: "Queued" },
  { value: "running", label: "Running" },
  { value: "completed", label: "Ready" },
  { value: "failed", label: "Failed" },
  { value: "expired", label: "Expired" },
  { value: "cancelled", label: "Cancelled" },
];

export default function VideoTaskList({
  tasks,
  total,
  tasksStatus,
  tasksError,
  page,
  totalPages,
  statusFilter,
  activeCount,
  modelSpec,
  elapsedMsForTask,
  onStatusFilterChange,
  onRefresh,
  onPageChange,
  onCancel,
  onDelete,
  onReuseSettings,
}: Props) {
  return (
    <section>
      <div className="mb-4 flex flex-wrap items-center gap-3">
        <h2 className="text-lg font-semibold text-app-text">Queue ({total})</h2>
        {activeCount > 0 ? (
          <span className="text-xs text-sky-300">{activeCount} running</span>
        ) : null}
        <Select
          options={FILTER_OPTIONS}
          value={statusFilter}
          onChange={(e) => onStatusFilterChange(e.target.value as VideoTaskStatus | "all")}
          aria-label="Filter by status"
          className="w-auto min-w-[140px] px-2 py-1.5 text-xs"
        />
        <Button
          variant="secondary"
          onClick={onRefresh}
          disabled={tasksStatus === "loading"}
          className="ml-auto !px-3 !py-1.5 text-xs"
        >
          Refresh
        </Button>
      </div>

      {tasksStatus === "error" && tasksError ? (
        <p className="mb-4 text-sm text-red-300">{tasksError}</p>
      ) : null}

      {tasks.length === 0 ? (
        <p className="text-sm text-app-subtext">
          {statusFilter === "all" ? "No videos yet. Your first generation will show up here." : "No videos with that status."}
        </p>
      ) : (
        <div className="grid gap-4 [grid-template-columns:repeat(auto-fill,minmax(320px,1fr))]">
          {tasks.map((task) => (
            <VideoTaskCard
              key={task.task_id}
              task={task}
              elapsedMs={elapsedMsForTask(task)}
              typicalWait={modelSpec(task.provider, task.model)?.typical_wait ?? null}
              onCancel={onCancel}
              onDelete={onDelete}
              onReuseSettings={onReuseSettings}
            />
          ))}
        </div>
      )}

      {totalPages > 1 ? (
        <nav className="mt-4 flex items-center justify-center gap-3" aria-label="Queue pagination">
          <Button variant="secondary" onClick={() => onPageChange(Math.max(1, page - 1))} disabled={page <= 1}>
            Previous
          </Button>
          <span className="text-sm text-app-subtext">
            Page {page} of {totalPages}
          </span>
          <Button
            variant="secondary"
            onClick={() => onPageChange(Math.min(totalPages, page + 1))}
            disabled={page >= totalPages}
          >
            Next
          </Button>
        </nav>
      ) : null}
    </section>
  );
}
