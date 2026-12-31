import type { ReactNode } from "react";

export type Tone = "ok" | "warn" | "err" | "soft" | "neutral";

export function Chip({ tone = "neutral", children }: { tone?: Tone; children: ReactNode }) {
  return (
    <span className="tone-chip" data-tone={tone}>
      {children}
    </span>
  );
}
