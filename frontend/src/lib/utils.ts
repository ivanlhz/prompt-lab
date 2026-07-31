export function formatDate(iso: string): string {
  return new Date(iso).toLocaleDateString("es-ES", {
    day: "2-digit",
    month: "short",
    year: "numeric",
    hour: "2-digit",
    minute: "2-digit",
  });
}

export function cn(...classes: (string | false | null | undefined)[]): string {
  return classes.filter(Boolean).join(" ");
}

/**
 * Parsea un timestamp ISO-8601 sin zona (formato del contrato de video, UTC
 * implicito) a milisegundos. `new Date()` interpreta un ISO sin zona como
 * hora LOCAL, no UTC, asi que se anade "Z" cuando falta antes de parsear.
 */
export function parseIsoUtcMs(iso: string): number {
  const hasZone = /Z$|[+-]\d\d:\d\d$/.test(iso);
  return new Date(hasZone ? iso : `${iso}Z`).getTime();
}

export function formatUsd(amount: number): string {
  return `$${amount.toFixed(2)}`;
}

/** "3m 12s" por debajo de una hora, "1h 04m" por encima. */
export function formatElapsedMs(ms: number): string {
  const totalSeconds = Math.max(0, Math.floor(ms / 1000));
  const hours = Math.floor(totalSeconds / 3600);
  const minutes = Math.floor((totalSeconds % 3600) / 60);
  const seconds = totalSeconds % 60;
  if (hours > 0) return `${hours}h ${String(minutes).padStart(2, "0")}m`;
  return `${minutes}m ${String(seconds).padStart(2, "0")}s`;
}

export function formatBytes(bytes: number): string {
  if (bytes < 1024) return `${bytes} B`;
  const kb = bytes / 1024;
  if (kb < 1024) return `${kb.toFixed(0)} KB`;
  return `${(kb / 1024).toFixed(1)} MB`;
}
