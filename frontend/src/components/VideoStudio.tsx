import { formatUsd } from "../lib/utils";
import VideoGenerateForm from "./organisms/VideoGenerateForm";
import VideoTaskList from "./organisms/VideoTaskList";
import PageHeader from "./organisms/PageHeader";
import { useVideoStudio } from "./useVideoStudio";

export default function VideoStudio() {
  const {
    models,
    form,
    setField,
    provider,
    spec,
    durationForced,
    forcedDurationValue,
    durationForcedByMode,
    costState,
    estimate,
    estimateErrorMessage,
    ctaDisabled,
    ctaLabel,
    ctaReason,
    submitTask,
    confirmation,
    tasks,
    tasksTotal,
    tasksStatus,
    tasksError,
    statusFilter,
    changeStatusFilter,
    page,
    totalPages,
    setPage,
    refreshTasks,
    activeCount,
    elapsedMsForTask,
    cancelTask,
    deleteTask,
    reuseSettings,
    announcement,
    budget,
    firstImageInput,
    lastImageInput,
  } = useVideoStudio();

  const durationChoice = models.durationOptions(spec);
  const resolutionChoices = models.resolutionOptions(spec);

  return (
    <div className="flex flex-1 flex-col overflow-hidden">
      <PageHeader.Root>
        <PageHeader.Title title="Video Studio" description="Text to video. Billed per second of output." />
        <PageHeader.Actions>
          <div className="flex items-center gap-2 rounded-lg border border-app-border bg-app-card px-3 py-1.5">
            {budget ? (
              budget.remaining_usd <= 0 ? (
                <span className="text-sm font-medium tabular-nums text-app-text">Daily budget spent</span>
              ) : (
                <>
                  <span className="text-sm font-medium tabular-nums text-app-text">
                    {formatUsd(budget.remaining_usd)} left today
                  </span>
                  <span className="text-xs text-app-subtext">of {formatUsd(budget.budget_usd)}</span>
                </>
              )
            ) : (
              <span className="text-sm text-app-subtext">Loading budget...</span>
            )}
          </div>
        </PageHeader.Actions>
      </PageHeader.Root>

      <div className="flex-1 overflow-auto p-6">
        {confirmation ? (
          <div className="mb-4 rounded-lg border border-app-border bg-app-card px-4 py-2 text-sm text-app-text">
            {confirmation}
          </div>
        ) : null}

        <div className="grid gap-6 xl:grid-cols-[minmax(360px,400px)_1fr]">
          <div className="xl:sticky xl:top-0">
            <VideoGenerateForm
              providers={models.data?.providers ?? []}
              modelsStatus={models.status}
              modelsError={models.error}
              maxCostUsdGlobal={models.data?.max_cost_usd ?? 2}
              form={form}
              setField={setField}
              provider={provider}
              spec={spec}
              durationChoice={durationChoice}
              resolutionChoices={resolutionChoices}
              durationForced={durationForced}
              forcedDurationValue={forcedDurationValue}
              durationForcedByMode={durationForcedByMode}
              costState={costState}
              estimate={estimate}
              estimateErrorMessage={estimateErrorMessage}
              ctaDisabled={ctaDisabled}
              ctaLabel={ctaLabel}
              ctaReason={ctaReason}
              firstImageInput={firstImageInput}
              lastImageInput={lastImageInput}
              onSubmit={submitTask}
            />
          </div>

          <VideoTaskList
            tasks={tasks}
            total={tasksTotal}
            tasksStatus={tasksStatus}
            tasksError={tasksError}
            page={page}
            totalPages={totalPages}
            statusFilter={statusFilter}
            activeCount={activeCount}
            modelSpec={models.modelSpec}
            elapsedMsForTask={elapsedMsForTask}
            onStatusFilterChange={changeStatusFilter}
            onRefresh={refreshTasks}
            onPageChange={setPage}
            onCancel={cancelTask}
            onDelete={deleteTask}
            onReuseSettings={reuseSettings}
          />
        </div>
      </div>

      <p role="status" aria-live="polite" className="sr-only">
        {announcement}
      </p>
    </div>
  );
}
