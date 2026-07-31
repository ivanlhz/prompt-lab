import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { videoClient, VideoApiError } from "../api/videoClient";
import { useVideoModels } from "../hooks/useVideoModels";
import { parseIsoUtcMs } from "../lib/utils";
import { videoErrorMessage } from "../lib/videoMicrocopy";
import type {
  VideoBudgetResponse,
  VideoEstimateRequest,
  VideoEstimateResponse,
  VideoMode,
  VideoModelSpec,
  VideoTaskCreate,
  VideoTaskRead,
  VideoTaskStatus,
  VideoTaskStatusRead,
  VideoUploadResponse,
} from "../types/video";
import type { CostEstimateVisualState } from "./molecules/CostEstimate";
import type { VideoImageInputState, VideoImageInputUploadProps } from "./organisms/VideoImageInput";

export interface VideoFormState {
  provider: string;
  model: string;
  mode: VideoMode;
  prompt: string;
  negativePrompt: string;
  duration: number;
  resolution: string;
  aspectRatio: string;
  audio: boolean;
  fps: number | null;
  title: string;
  maxCostUsd: number | null;
}

const EMPTY_FORM: VideoFormState = {
  provider: "",
  model: "",
  mode: "t2v",
  prompt: "",
  negativePrompt: "",
  duration: 0,
  resolution: "",
  aspectRatio: "",
  audio: false,
  fps: null,
  title: "",
  maxCostUsd: null,
};

const ESTIMATE_DEBOUNCE_MS = 400;
const TASKS_PAGE_SIZE = 20;
const CONFIRMATION_TIMEOUT_MS = 6000;
const TERMINAL_STATUSES: VideoTaskStatus[] = ["completed", "failed", "expired", "cancelled"];

function isTerminal(status: VideoTaskStatus): boolean {
  return TERMINAL_STATUSES.includes(status);
}

/** Backoff por task: 2s durante 30s -> 5s hasta 2min -> 10s hasta 10min -> 30s despues. */
function nextPollDelayMs(elapsedMs: number): number {
  if (elapsedMs < 30_000) return 2_000;
  if (elapsedMs < 120_000) return 5_000;
  if (elapsedMs < 600_000) return 10_000;
  return 30_000;
}

/**
 * Un slot de subida de imagen (first frame o last frame). i2v usa una sola
 * instancia; first_last usa dos independientes. No es condicional: se llama
 * siempre el mismo numero de veces por render (regla de los hooks).
 */
function useImageUploadSlot() {
  const [value, setValue] = useState<VideoUploadResponse | null>(null);
  const [status, setStatus] = useState<"idle" | "uploading" | "error">("idle");
  const [progress, setProgress] = useState(0);
  const [error, setError] = useState<VideoApiError | null>(null);
  const [previewUrl, setPreviewUrl] = useState<string | null>(null);
  const [pendingFilename, setPendingFilename] = useState<string | null>(null);
  const abortRef = useRef<AbortController | null>(null);
  const objectUrlRef = useRef<string | null>(null);

  const remove = useCallback(() => {
    abortRef.current?.abort();
    if (objectUrlRef.current) {
      URL.revokeObjectURL(objectUrlRef.current);
      objectUrlRef.current = null;
    }
    setValue(null);
    setStatus("idle");
    setProgress(0);
    setError(null);
    setPreviewUrl(null);
    setPendingFilename(null);
  }, []);

  const upload = useCallback((file: File) => {
    abortRef.current?.abort();
    const controller = new AbortController();
    abortRef.current = controller;

    if (objectUrlRef.current) URL.revokeObjectURL(objectUrlRef.current);
    const localPreview = URL.createObjectURL(file);
    objectUrlRef.current = localPreview;

    setStatus("uploading");
    setProgress(0);
    setError(null);
    setPreviewUrl(localPreview);
    setPendingFilename(file.name);

    const form = new FormData();
    form.append("image", file);

    videoClient
      .uploadVideoImage(form, { signal: controller.signal, onProgress: setProgress })
      .then((response) => {
        setValue(response);
        setStatus("idle");
      })
      .catch((err) => {
        if (err instanceof DOMException && err.name === "AbortError") return;
        setStatus("error");
        setError(err instanceof VideoApiError ? err : new VideoApiError("unknown_error", "Something went wrong."));
      });
  }, []);

  // Limpieza al desmontar: revoca el object URL local y aborta una subida en vuelo.
  useEffect(() => {
    return () => {
      abortRef.current?.abort();
      if (objectUrlRef.current) URL.revokeObjectURL(objectUrlRef.current);
    };
  }, []);

  const state: VideoImageInputState =
    status === "uploading" ? "uploading" : status === "error" ? "error" : value ? "ready" : "empty";
  const errorMessage = error ? videoErrorMessage(error.code, error.context) : null;

  const inputProps: VideoImageInputUploadProps = {
    state,
    previewUrl,
    filename: status === "uploading" ? pendingFilename : (value?.filename ?? null),
    width: value?.width ?? null,
    height: value?.height ?? null,
    bytes: value?.bytes ?? null,
    uploadProgress: progress,
    errorMessage,
    onFileSelected: upload,
    onRemove: remove,
  };

  return { value, remove, inputProps };
}

export function useVideoStudio() {
  const models = useVideoModels();
  const [form, setForm] = useState<VideoFormState>(EMPTY_FORM);
  const initializedRef = useRef(false);

  // --- Estimate (debounced) ---
  const [estimateStatus, setEstimateStatus] = useState<"idle" | "loading" | "success" | "error">(
    "idle"
  );
  const [estimate, setEstimate] = useState<VideoEstimateResponse | null>(null);
  const [estimateError, setEstimateError] = useState<VideoApiError | null>(null);
  const estimateAbortRef = useRef<AbortController | null>(null);
  const estimateTimerRef = useRef<ReturnType<typeof setTimeout> | null>(null);

  // --- Submit ---
  const [submitStatus, setSubmitStatus] = useState<"idle" | "submitting" | "error">("idle");
  const [submitError, setSubmitError] = useState<VideoApiError | null>(null);
  const [confirmation, setConfirmation] = useState<string | null>(null);

  // --- Tasks / queue ---
  const [tasks, setTasks] = useState<VideoTaskRead[]>([]);
  const [tasksTotal, setTasksTotal] = useState(0);
  const [tasksStatus, setTasksStatus] = useState<"idle" | "loading" | "error">("idle");
  const [tasksError, setTasksError] = useState<string | null>(null);
  const [statusFilter, setStatusFilter] = useState<VideoTaskStatus | "all">("all");
  const [page, setPage] = useState(1);

  // --- Budget pill ---
  const [budget, setBudget] = useState<VideoBudgetResponse | null>(null);

  // --- Source images: firstImage sirve de "Source image" en i2v y de "First
  // frame" en first_last (mismo campo image_id en el contrato); lastImage solo
  // se usa en first_last ("Last frame" / last_image_id). ---
  const firstImage = useImageUploadSlot();
  const lastImage = useImageUploadSlot();

  // --- Honest clock: local re-render tick, the elapsed value itself is always derived ---
  const [nowTick, setNowTick] = useState(() => Date.now());
  const [isHidden, setIsHidden] = useState(() => document.hidden);

  // --- sr-only live region, only on terminal transitions ---
  const [announcement, setAnnouncement] = useState("");

  const tasksRef = useRef<VideoTaskRead[]>([]);
  useEffect(() => {
    tasksRef.current = tasks;
  }, [tasks]);

  const pollTimeouts = useRef<Map<string, ReturnType<typeof setTimeout>>>(new Map());
  const pollInFlight = useRef<Set<string>>(new Set());
  const pollAbortControllers = useRef<Map<string, AbortController>>(new Map());

  const clearPollFor = useCallback((taskId: string) => {
    const timeoutId = pollTimeouts.current.get(taskId);
    if (timeoutId) clearTimeout(timeoutId);
    pollTimeouts.current.delete(taskId);
    const controller = pollAbortControllers.current.get(taskId);
    if (controller) controller.abort();
    pollAbortControllers.current.delete(taskId);
  }, []);

  const announceTerminal = useCallback((task: VideoTaskRead, status: VideoTaskStatus) => {
    const label = task.title || task.prompt.slice(0, 60) || task.task_id;
    if (status === "completed") setAnnouncement(`Video ready: ${label}`);
    else if (status === "failed") setAnnouncement(`Generation failed: ${label}`);
    else if (status === "cancelled") setAnnouncement(`Generation cancelled: ${label}`);
  }, []);

  const applyStatusUpdate = useCallback(
    (taskId: string, status: VideoTaskStatusRead) => {
      // La deteccion de la transicion terminal se hace ANTES de setTasks, contra
      // tasksRef (el ultimo estado confirmado), no dentro del updater: un updater
      // de React debe ser puro y StrictMode lo invoca dos veces en desarrollo,
      // lo que duplicaria el anuncio de aria-live si announceTerminal viviera ahi.
      const previousTask = tasksRef.current.find((t) => t.task_id === taskId);
      if (previousTask && !isTerminal(previousTask.status) && isTerminal(status.status)) {
        announceTerminal(previousTask, status.status);
      }
      setTasks((prev) =>
        prev.map((t) => {
          if (t.task_id !== taskId) return t;
          return {
            ...t,
            status: status.status,
            progress: status.progress,
            poll_count: status.poll_count,
            updated_at: status.updated_at,
            completed_at: status.completed_at,
            video_url: status.video_url ?? t.video_url,
            error: status.error,
            error_code: status.error_code,
            duration_ms: status.duration_ms ?? t.duration_ms,
            cost_actual:
              status.cost_actual_usd != null
                ? { cost_usd: status.cost_actual_usd, is_estimate: false, source: "poll" }
                : t.cost_actual,
          };
        })
      );
    },
    [announceTerminal]
  );

  // pollOnce y scheduleNext se llaman mutuamente (cada poll agenda el siguiente).
  // Se rompe el ciclo con un ref: scheduleNext siempre invoca la version mas
  // reciente de pollOnce sin que ninguno de los dos tenga que declararse antes.
  const pollOnceRef = useRef<(taskId: string) => Promise<void>>(async () => {});

  const scheduleNext = useCallback((taskId: string) => {
    if (document.hidden) return;
    const task = tasksRef.current.find((t) => t.task_id === taskId);
    if (!task) return;
    const elapsed = Date.now() - parseIsoUtcMs(task.created_at);
    const delay = nextPollDelayMs(elapsed);
    const timeoutId = setTimeout(() => {
      pollTimeouts.current.delete(taskId);
      void pollOnceRef.current(taskId);
    }, delay);
    pollTimeouts.current.set(taskId, timeoutId);
  }, []);

  const pollOnce = useCallback(
    async (taskId: string) => {
      if (pollInFlight.current.has(taskId)) return;
      pollInFlight.current.add(taskId);
      const controller = new AbortController();
      pollAbortControllers.current.set(taskId, controller);
      try {
        const status = await videoClient.getVideoTaskStatus(taskId, controller.signal);
        applyStatusUpdate(taskId, status);
        pollInFlight.current.delete(taskId);
        pollAbortControllers.current.delete(taskId);
        if (isTerminal(status.status)) {
          clearPollFor(taskId);
        } else {
          scheduleNext(taskId);
        }
      } catch (err) {
        pollInFlight.current.delete(taskId);
        pollAbortControllers.current.delete(taskId);
        if (err instanceof DOMException && err.name === "AbortError") return;
        // Fallo de red puntual: no se detiene el polling, se reintenta con el mismo backoff.
        scheduleNext(taskId);
      }
    },
    [applyStatusUpdate, clearPollFor, scheduleNext]
  );

  useEffect(() => {
    pollOnceRef.current = pollOnce;
  }, [pollOnce]);

  const ensurePolling = useCallback(
    (task: VideoTaskRead) => {
      if (isTerminal(task.status)) {
        clearPollFor(task.task_id);
        return;
      }
      if (pollTimeouts.current.has(task.task_id)) return;
      if (pollInFlight.current.has(task.task_id)) return;
      if (document.hidden) return;
      void pollOnce(task.task_id);
    },
    [pollOnce, clearPollFor]
  );

  useEffect(() => {
    for (const task of tasks) ensurePolling(task);
  }, [tasks, ensurePolling]);

  // Limpieza total al desmontar: timers, requests en vuelo y sets de control.
  useEffect(() => {
    return () => {
      for (const timeoutId of pollTimeouts.current.values()) clearTimeout(timeoutId);
      pollTimeouts.current.clear();
      for (const controller of pollAbortControllers.current.values()) controller.abort();
      pollAbortControllers.current.clear();
      pollInFlight.current.clear();
    };
  }, []);

  // --- Tasks list loading ---
  const loadTasks = useCallback(async (targetPage: number, filter: VideoTaskStatus | "all") => {
    setTasksStatus("loading");
    setTasksError(null);
    try {
      const response = await videoClient.listVideoTasks({
        status: filter === "all" ? undefined : filter,
        limit: TASKS_PAGE_SIZE,
        offset: (targetPage - 1) * TASKS_PAGE_SIZE,
      });
      setTasks(response.items);
      setTasksTotal(response.total);
      setTasksStatus("idle");
    } catch (err) {
      setTasksError(err instanceof VideoApiError ? err.message : "Failed to load the queue.");
      setTasksStatus("error");
    }
  }, []);

  useEffect(() => {
    void loadTasks(page, statusFilter);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [page, statusFilter]);

  const refreshTasks = useCallback(() => loadTasks(page, statusFilter), [loadTasks, page, statusFilter]);

  const changeStatusFilter = useCallback((filter: VideoTaskStatus | "all") => {
    setStatusFilter(filter);
    setPage(1);
  }, []);

  // --- visibilitychange: pausa el polling y recarga una vez al volver ---
  useEffect(() => {
    const handleVisibility = () => {
      setIsHidden(document.hidden);
      if (document.hidden) {
        for (const timeoutId of pollTimeouts.current.values()) clearTimeout(timeoutId);
        pollTimeouts.current.clear();
        return;
      }
      void refreshTasks();
      for (const task of tasksRef.current) {
        if (!isTerminal(task.status) && !pollInFlight.current.has(task.task_id)) {
          void pollOnce(task.task_id);
        }
      }
    };
    document.addEventListener("visibilitychange", handleVisibility);
    return () => document.removeEventListener("visibilitychange", handleVisibility);
  }, [refreshTasks, pollOnce]);

  // --- Budget pill ---
  const loadBudget = useCallback(async () => {
    try {
      const response = await videoClient.getVideoBudget();
      setBudget(response);
    } catch {
      // La pastilla de presupuesto es informativa: un fallo aqui no bloquea el resto de la pantalla.
    }
  }, []);

  useEffect(() => {
    void loadBudget();
  }, [loadBudget]);

  // --- Form defaults desde el primer modelo cargado ---
  useEffect(() => {
    if (initializedRef.current) return;
    if (!models.data || models.data.providers.length === 0) return;
    const provider = models.data.providers[0];
    const model = provider.models.find((m) => m.supports_t2v) ?? provider.models[0];
    if (!model) return;
    initializedRef.current = true;
    setForm({
      provider: provider.name,
      model: model.id,
      mode: "t2v",
      prompt: "",
      negativePrompt: "",
      duration: model.default_duration,
      resolution: model.default_resolution,
      aspectRatio: model.default_aspect_ratio,
      audio: model.default_audio,
      fps: model.default_fps,
      title: "",
      maxCostUsd: null,
    });
  }, [models.data]);

  const provider = useMemo(
    () => models.data?.providers.find((p) => p.name === form.provider),
    [models.data, form.provider]
  );
  const spec = useMemo(() => provider?.models.find((m) => m.id === form.model), [provider, form.model]);

  // Duracion forzada por dos mecanismos independientes (contrato 1.6 / plan
  // F-021): la resolucion (forces_max_duration_at, ya existia en F-019) y el
  // modo first_last (first_last_forces_duration, Veo fast/standard: 8s). El
  // aviso se calcula aqui, sin esperar al estimate, para que sea visible ANTES
  // de que la peticion de red resuelva (el estimate lo confirma via
  // normalization_notes, pero el usuario ya lo ve al elegir el modo).
  const resolutionForcesDuration = Boolean(spec && spec.forces_max_duration_at.includes(form.resolution));
  const modeForcesDuration = Boolean(
    spec && form.mode === "first_last" && spec.first_last_forces_duration != null
  );
  const durationForced = resolutionForcesDuration || modeForcesDuration;
  const forcedDurationValue = resolutionForcesDuration
    ? (spec?.forced_duration_value ?? null)
    : modeForcesDuration
      ? (spec?.first_last_forces_duration ?? null)
      : null;

  // Al salir de i2v/first_last se limpia el first frame; al salir de first_last
  // se limpia el last frame. No pertenecen a t2v y no tiene sentido conservarlos
  // en memoria (el usuario tendria que volver a subirlos igualmente si el
  // image_id de una sesion anterior ya no es valido).
  useEffect(() => {
    if (form.mode === "t2v") firstImage.remove();
  }, [form.mode, firstImage.remove]);

  useEffect(() => {
    if (form.mode !== "first_last") lastImage.remove();
  }, [form.mode, lastImage.remove]);

  const setField = useCallback(
    <K extends keyof VideoFormState>(key: K, value: VideoFormState[K]) => {
      setForm((prev) => {
        const modeMatches = (m: VideoModelSpec, mode: VideoMode) =>
          mode === "i2v" ? m.supports_i2v : mode === "first_last" ? m.supports_first_last : m.supports_t2v;

        if (key === "mode") {
          const nextMode = value as VideoMode;
          const currentProvider = models.data?.providers.find((p) => p.name === prev.provider);
          const stillValid = currentProvider?.models.find(
            (m) => m.id === prev.model && modeMatches(m, nextMode)
          );
          const targetModel = stillValid ?? undefined;
          if (targetModel) {
            const forced = nextMode === "first_last" ? targetModel.first_last_forces_duration : null;
            return { ...prev, mode: nextMode, duration: forced ?? prev.duration };
          }
          const fallbackProvider =
            (currentProvider?.models.some((m) => modeMatches(m, nextMode)) ? currentProvider : undefined) ??
            models.data?.providers.find((p) => p.models.some((m) => modeMatches(m, nextMode)));
          const nextModel = fallbackProvider?.models.find((m) => modeMatches(m, nextMode));
          if (!fallbackProvider || !nextModel) return { ...prev, mode: nextMode };
          const forcedDuration =
            nextMode === "first_last" ? nextModel.first_last_forces_duration : null;
          return {
            ...prev,
            mode: nextMode,
            provider: fallbackProvider.name,
            model: nextModel.id,
            duration: forcedDuration ?? nextModel.default_duration,
            resolution: nextModel.default_resolution,
            aspectRatio: nextModel.default_aspect_ratio,
            audio: nextModel.default_audio,
            fps: nextModel.default_fps,
          };
        }
        if (key === "provider") {
          const nextProvider = models.data?.providers.find((p) => p.name === value);
          const nextModel =
            nextProvider?.models.find((m) => modeMatches(m, prev.mode)) ?? nextProvider?.models[0];
          if (!nextModel) return { ...prev, provider: value as string };
          const forcedDuration = prev.mode === "first_last" ? nextModel.first_last_forces_duration : null;
          return {
            ...prev,
            provider: value as string,
            model: nextModel.id,
            duration: forcedDuration ?? nextModel.default_duration,
            resolution: nextModel.default_resolution,
            aspectRatio: nextModel.default_aspect_ratio,
            audio: nextModel.default_audio,
            fps: nextModel.default_fps,
          };
        }
        if (key === "model") {
          const nextModel = provider?.models.find((m) => m.id === value);
          if (!nextModel) return { ...prev, model: value as string };
          const forcedDuration = prev.mode === "first_last" ? nextModel.first_last_forces_duration : null;
          return {
            ...prev,
            model: value as string,
            duration: forcedDuration ?? nextModel.default_duration,
            resolution: nextModel.default_resolution,
            aspectRatio: nextModel.default_aspect_ratio,
            audio: nextModel.default_audio,
            fps: nextModel.default_fps,
          };
        }
        if (key === "resolution") {
          const forced =
            spec && spec.forces_max_duration_at.includes(value as string)
              ? spec.forced_duration_value
              : null;
          return { ...prev, resolution: value as string, duration: forced ?? prev.duration };
        }
        return { ...prev, [key]: value };
      });
    },
    [models.data, provider, spec]
  );

  const buildEstimateRequest = useCallback((): VideoEstimateRequest => {
    const effectiveDuration = durationForced ? (forcedDurationValue ?? form.duration) : form.duration;
    const effectiveAudio = spec?.audio_mode === "always" ? true : form.audio;
    const effectiveFps = spec && spec.fps_options.length > 0 ? form.fps : null;
    return {
      mode: form.mode,
      provider: form.provider,
      model: form.model,
      prompt: form.prompt,
      negative_prompt: form.negativePrompt.trim() === "" ? null : form.negativePrompt,
      duration: effectiveDuration,
      resolution: form.resolution,
      aspect_ratio: form.aspectRatio,
      audio: effectiveAudio,
      fps: effectiveFps,
      // /estimate en i2v/first_last no exige que las imagenes esten subidas
      // (solo valida supports_i2v/supports_first_last): se puede estimar coste
      // antes o durante la subida.
      image_id: form.mode === "i2v" || form.mode === "first_last" ? (firstImage.value?.image_id ?? null) : null,
      last_image_id: form.mode === "first_last" ? (lastImage.value?.image_id ?? null) : null,
      max_cost_usd: form.maxCostUsd,
    };
  }, [form, spec, durationForced, forcedDurationValue, firstImage.value, lastImage.value]);

  // --- Debounced estimate: el prompt se excluye a proposito de las dependencias
  // (el contrato dice que no afecta al coste, asi que no relanza el estimate en
  // cada tecla), y las imagenes tambien: el coste no depende de ellas en si
  // (nota 5 del encargo de F-020, valido tambien para first_last), solo de que
  // el modo/modelo soporten i2v o first_last. ---
  useEffect(() => {
    if (!spec) return;
    if (estimateTimerRef.current) clearTimeout(estimateTimerRef.current);
    estimateTimerRef.current = setTimeout(() => {
      estimateAbortRef.current?.abort();
      const controller = new AbortController();
      estimateAbortRef.current = controller;
      setEstimateStatus("loading");
      videoClient
        .estimateVideo(buildEstimateRequest(), controller.signal)
        .then((response) => {
          setEstimate(response);
          setEstimateError(null);
          setEstimateStatus("success");
        })
        .catch((err) => {
          if (err instanceof DOMException && err.name === "AbortError") return;
          setEstimateError(
            err instanceof VideoApiError ? err : new VideoApiError("unknown_error", "Something went wrong.")
          );
          setEstimateStatus("error");
        });
    }, ESTIMATE_DEBOUNCE_MS);
    return () => {
      if (estimateTimerRef.current) clearTimeout(estimateTimerRef.current);
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [
    form.provider,
    form.model,
    form.mode,
    form.duration,
    form.resolution,
    form.aspectRatio,
    form.audio,
    form.fps,
    form.negativePrompt,
    form.maxCostUsd,
    spec,
  ]);

  useEffect(() => {
    return () => {
      estimateAbortRef.current?.abort();
    };
  }, []);

  const costState: CostEstimateVisualState = useMemo(() => {
    if (estimateStatus === "loading") return "estimating";
    if (estimate && (estimate.cost_guard.would_block || estimate.budget.would_exceed)) return "blocked";
    if (estimateStatus === "error") return "blocked";
    if (estimate && estimate.cost_guard.warning) return "warning";
    if (estimate) return "ok";
    return "idle";
  }, [estimate, estimateStatus]);

  const estimateErrorMessage = estimateError
    ? videoErrorMessage(estimateError.code, estimateError.context)
    : null;

  // --- Submit ---
  useEffect(() => {
    if (!confirmation) return;
    const timeoutId = setTimeout(() => setConfirmation(null), CONFIRMATION_TIMEOUT_MS);
    return () => clearTimeout(timeoutId);
  }, [confirmation]);

  const submitTask = useCallback(async () => {
    if (!spec) return;
    setSubmitStatus("submitting");
    setSubmitError(null);
    try {
      const payload: VideoTaskCreate = {
        ...buildEstimateRequest(),
        title: form.title.trim() === "" ? null : form.title,
      };
      const created = await videoClient.createVideoTask(payload);
      setTasks((prev) => [created, ...prev]);
      setTasksTotal((prev) => prev + 1);
      setSubmitStatus("idle");
      setConfirmation("Queued. You can leave this page, generation continues on the server.");
      void loadBudget();
    } catch (err) {
      const apiError =
        err instanceof VideoApiError ? err : new VideoApiError("unknown_error", "Something went wrong.");
      setSubmitError(apiError);
      setSubmitStatus("error");
    }
  }, [spec, buildEstimateRequest, form.title, loadBudget]);

  const submitErrorMessage = submitError ? videoErrorMessage(submitError.code, submitError.context) : null;

  // El backend expone missing_image tanto si falta image_id (i2v) como si falta
  // image_id o last_image_id (first_last, con un unico mensaje combinado): se
  // refleja igual aqui, sin distinguir cual de las dos imagenes falta.
  const missingImages =
    (form.mode === "i2v" && !firstImage.value) ||
    (form.mode === "first_last" && (!firstImage.value || !lastImage.value));

  const ctaDisabled =
    !spec ||
    form.prompt.trim() === "" ||
    missingImages ||
    (provider != null && !provider.key_configured) ||
    Boolean(estimate?.cost_guard.would_block) ||
    Boolean(estimate?.budget.would_exceed) ||
    estimateStatus === "loading" ||
    submitStatus === "submitting";

  const ctaLabel = submitStatus === "submitting" ? "Submitting..." : "Generate video";

  // El motivo del bloqueo por cost_guard/budget ya se ve dentro del bloque de coste (CostEstimate).
  // Estos otros motivos (prompt vacio, imagen(es) ausente(s), clave ausente, fallo de submit) no
  // forman parte de su anatomia documentada (seccion 3.1 del design spec), asi que se muestran
  // justo encima del CTA, dentro del mismo pie fijo. Desviacion apuntada en el informe para el techlead.
  const ctaReason = useMemo(() => {
    if (submitStatus === "submitting") return null;
    if (form.prompt.trim() === "") return "Write a prompt to generate a video.";
    if (missingImages) return videoErrorMessage("missing_image");
    if (provider && !provider.key_configured) {
      return `Add your ${provider.label} key in Settings to use this model.`;
    }
    if (submitErrorMessage) return submitErrorMessage;
    return null;
  }, [submitStatus, form.prompt, missingImages, provider, submitErrorMessage]);

  // --- Task actions ---
  const cancelTask = useCallback(
    async (taskId: string) => {
      try {
        const updated = await videoClient.cancelVideoTask(taskId);
        clearPollFor(taskId);
        setTasks((prev) => prev.map((t) => (t.task_id === taskId ? updated : t)));
      } catch {
        // El fallo se puede reintentar desde la propia tarjeta; no bloquea el resto de la pantalla.
      }
    },
    [clearPollFor]
  );

  const deleteTask = useCallback(
    async (taskId: string) => {
      try {
        await videoClient.deleteVideoTask(taskId);
        clearPollFor(taskId);
        setTasks((prev) => prev.filter((t) => t.task_id !== taskId));
        setTasksTotal((prev) => Math.max(0, prev - 1));
      } catch {
        // Igual que cancelTask: el fallo se puede reintentar desde la propia
        // tarjeta (la task se conserva en la lista); no hay promesa sin gestionar.
      }
    },
    [clearPollFor]
  );

  const reuseSettings = useCallback(
    (task: VideoTaskRead) => {
      // No hay image_id que recuperar de una task pasada (el contrato solo expone
      // source_image_url/last_image_url para mostrarlas, no ids reutilizables):
      // en i2v/first_last los uploaders vuelven a "empty" y el usuario tiene que
      // subir la(s) imagen(es) de nuevo.
      firstImage.remove();
      lastImage.remove();
      setForm({
        provider: task.provider,
        model: task.model,
        mode: task.mode,
        prompt: task.prompt,
        negativePrompt: task.negative_prompt ?? "",
        duration: task.params.duration,
        resolution: task.params.resolution,
        aspectRatio: task.params.aspect_ratio,
        audio: task.params.audio,
        fps: task.params.fps,
        title: task.title ?? "",
        maxCostUsd: null,
      });
    },
    [firstImage.remove, lastImage.remove]
  );

  // --- Honest clock tick, solo mientras hay tasks activas y la pestaña esta visible ---
  const activeCount = tasks.filter((t) => !isTerminal(t.status)).length;

  useEffect(() => {
    if (activeCount === 0 || isHidden) return;
    const intervalId = setInterval(() => setNowTick(Date.now()), 1000);
    return () => clearInterval(intervalId);
  }, [activeCount, isHidden]);

  const elapsedMsForTask = useCallback(
    (task: VideoTaskRead) => nowTick - parseIsoUtcMs(task.created_at),
    [nowTick]
  );

  // --- Pestaña: "(N) Video Studio" mientras haya tasks activas, restaura el
  // titulo original de la app (no "Video Studio") al salir de la pagina. ---
  const originalTitleRef = useRef<string | null>(null);
  useEffect(() => {
    if (originalTitleRef.current === null) originalTitleRef.current = document.title;
    return () => {
      if (originalTitleRef.current !== null) document.title = originalTitleRef.current;
    };
  }, []);

  useEffect(() => {
    document.title = activeCount > 0 ? `(${activeCount}) Video Studio` : "Video Studio";
  }, [activeCount]);

  const totalPages = Math.max(1, Math.ceil(tasksTotal / TASKS_PAGE_SIZE));

  // El uploader de Last frame se bloquea hasta que existe el First frame
  // (design spec 7.3, caso canonico de "deshabilitar con motivo" de 2.3).
  const lastFrameDisabled = form.mode === "first_last" && !firstImage.value;

  return {
    models,
    form,
    setField,
    provider,
    spec,
    durationForced,
    forcedDurationValue,
    /** true cuando la duracion forzada viene del modo first_last (no de la resolucion). */
    durationForcedByMode: modeForcesDuration,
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
    /** Bolsa de props lista para organisms/VideoImageInput.tsx: "Source image" en
     * i2v, "First frame" en first_last. */
    firstImageInput: firstImage.inputProps,
    /** Bolsa de props para el segundo uploader ("Last frame"), solo first_last. */
    lastImageInput: {
      ...lastImage.inputProps,
      disabled: lastFrameDisabled,
      disabledReason: lastFrameDisabled ? "Add the first frame before the last one." : null,
    },
  };
}
