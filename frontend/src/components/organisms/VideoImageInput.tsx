import { useCallback, useRef, useState } from "react";
import Label from "../atoms/Label";
import { formatBytes } from "../../lib/utils";

export type VideoImageInputState = "empty" | "uploading" | "ready" | "error";

export interface VideoImageInputUploadProps {
  state: VideoImageInputState;
  previewUrl: string | null;
  filename: string | null;
  width: number | null;
  height: number | null;
  bytes: number | null;
  /** 0 a 1. Progreso real de subida (bytes enviados / bytes totales), no simulado. */
  uploadProgress: number;
  errorMessage: string | null;
  onFileSelected: (file: File) => void;
  onRemove: () => void;
}

interface Props extends VideoImageInputUploadProps {
  label: string;
  /** Caso canonico de "deshabilitar con motivo" (design spec 2.3): el uploader
   * de Last frame se bloquea hasta que existe el First frame. */
  disabled?: boolean;
  disabledReason?: string | null;
}

const ACCEPTED_TYPES = "image/png,image/jpeg,image/webp";

/**
 * Uploader de imagen para i2v. No reutiliza ImageUploader.tsx (paleta gris
 * antigua, regla 10 del plan de video): solo tokens app-*. Forma aspect-video,
 * rima deliberada con el media slot de VideoTaskCard (frontend/VIDEO-STUDIO-DESIGN.md
 * seccion 7.1).
 */
export default function VideoImageInput({
  label,
  state,
  previewUrl,
  filename,
  width,
  height,
  bytes,
  uploadProgress,
  errorMessage,
  onFileSelected,
  onRemove,
  disabled = false,
  disabledReason = null,
}: Props) {
  const [dragOver, setDragOver] = useState(false);
  const inputRef = useRef<HTMLInputElement | null>(null);

  const handleFiles = useCallback(
    (files: FileList | null) => {
      const file = files?.[0];
      if (file) onFileSelected(file);
    },
    [onFileSelected]
  );

  const containerClass =
    state === "error"
      ? "border-red-700/50 bg-red-900/20"
      : dragOver
        ? "border-app-accent bg-app-accent/5"
        : "border-app-border bg-app-bg/40";

  return (
    <div>
      <Label>{label}</Label>
      <div
        className={`relative flex aspect-video w-full items-center justify-center overflow-hidden rounded-lg border border-dashed transition-colors ${containerClass} ${
          disabled ? "pointer-events-none opacity-50" : ""
        }`}
        onDragOver={(e) => {
          e.preventDefault();
          if (state !== "uploading") setDragOver(true);
        }}
        onDragLeave={() => setDragOver(false)}
        onDrop={(e) => {
          e.preventDefault();
          setDragOver(false);
          if (state === "uploading") return;
          handleFiles(e.dataTransfer.files);
        }}
      >
        {state === "empty" ? (
          <button
            type="button"
            onClick={() => inputRef.current?.click()}
            className="flex h-full w-full flex-col items-center justify-center gap-1 text-center focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-app-accent"
          >
            <span className="text-xs text-app-subtext">Drop an image here or click to choose</span>
            <span className="text-[11px] text-app-subtext">PNG, JPEG or WebP</span>
          </button>
        ) : null}

        {state === "uploading" ? (
          <div className="w-full max-w-[80%] space-y-2 text-center">
            <p className="truncate text-xs text-app-subtext">Uploading {filename}...</p>
            <div className="h-1 w-full rounded-full bg-app-input">
              <div
                className="h-1 rounded-full bg-app-accent transition-[width]"
                style={{ width: `${Math.round(uploadProgress * 100)}%` }}
              />
            </div>
          </div>
        ) : null}

        {state === "ready" && previewUrl ? (
          <>
            <img src={previewUrl} alt="" className="h-full w-full object-cover" />
            <button
              type="button"
              onClick={onRemove}
              aria-label="Remove image"
              className="absolute right-2 top-2 rounded-md bg-black/60 p-1 text-white transition-colors hover:bg-black/80 focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-app-accent"
            >
              <svg
                viewBox="0 0 24 24"
                className="size-4"
                fill="none"
                stroke="currentColor"
                strokeWidth="2"
                strokeLinecap="round"
                aria-hidden="true"
              >
                <line x1="6" y1="6" x2="18" y2="18" />
                <line x1="18" y1="6" x2="6" y2="18" />
              </svg>
            </button>
            <div className="absolute inset-x-0 bottom-0 truncate bg-black/60 px-2 py-1 text-[10px] text-white">
              {filename}
              {width != null && height != null ? ` · ${width}x${height}` : ""}
              {bytes != null ? ` · ${formatBytes(bytes)}` : ""}
            </div>
          </>
        ) : null}

        {state === "error" ? (
          <div className="flex flex-col items-center gap-2 p-3 text-center">
            <p className="text-xs text-red-300">{errorMessage}</p>
            <button
              type="button"
              onClick={() => inputRef.current?.click()}
              className="text-xs font-medium text-red-300 underline hover:text-red-200 focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-app-accent"
            >
              Try another file
            </button>
          </div>
        ) : null}

        <input
          ref={inputRef}
          type="file"
          accept={ACCEPTED_TYPES}
          disabled={disabled}
          className="sr-only"
          onChange={(e) => {
            handleFiles(e.target.files);
            e.target.value = "";
          }}
        />
      </div>
      {disabled && disabledReason ? (
        <p className="mt-1.5 text-xs text-app-subtext">{disabledReason}</p>
      ) : null}
    </div>
  );
}
