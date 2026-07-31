import { useCallback, useEffect, useState } from "react";
import { videoClient, VideoApiError } from "../api/videoClient";
import type { VideoModelsResponse, VideoModelSpec, VideoProviderInfo } from "../types/video";

type Status = "loading" | "success" | "error";

export type DurationChoice =
  | { kind: "discrete"; values: number[] }
  | { kind: "range"; min: number; max: number };

export interface ResolutionChoice {
  resolution: string;
  pricePerSecond: number | null;
  hasRate: boolean;
}

/** Carga y cachea GET /api/video/models durante la sesion de la pagina. */
export function useVideoModels() {
  const [data, setData] = useState<VideoModelsResponse | null>(null);
  const [status, setStatus] = useState<Status>("loading");
  const [error, setError] = useState<string | null>(null);

  const load = useCallback(async () => {
    setStatus("loading");
    setError(null);
    try {
      const response = await videoClient.listVideoModels();
      setData(response);
      setStatus("success");
    } catch (e) {
      setError(e instanceof VideoApiError ? e.message : "Failed to load video models.");
      setStatus("error");
    }
  }, []);

  useEffect(() => {
    load();
  }, [load]);

  const findProvider = useCallback(
    (providerName: string): VideoProviderInfo | undefined =>
      data?.providers.find((p) => p.name === providerName),
    [data]
  );

  const modelSpec = useCallback(
    (providerName: string, modelId: string): VideoModelSpec | undefined =>
      findProvider(providerName)?.models.find((m) => m.id === modelId),
    [findProvider]
  );

  const durationOptions = useCallback((spec: VideoModelSpec | undefined): DurationChoice => {
    if (spec?.durations) return { kind: "discrete", values: spec.durations };
    if (spec?.duration_range) {
      return { kind: "range", min: spec.duration_range[0], max: spec.duration_range[1] };
    }
    return { kind: "discrete", values: [] };
  }, []);

  const resolutionOptions = useCallback(
    (spec: VideoModelSpec | undefined): ResolutionChoice[] => {
      if (!spec) return [];
      return spec.resolutions.map((resolution) => ({
        resolution,
        pricePerSecond: spec.price_per_second[resolution] ?? null,
        hasRate: !spec.unpriced_resolutions.includes(resolution),
      }));
    },
    []
  );

  return {
    data,
    status,
    error,
    reload: load,
    findProvider,
    modelSpec,
    durationOptions,
    resolutionOptions,
  };
}
