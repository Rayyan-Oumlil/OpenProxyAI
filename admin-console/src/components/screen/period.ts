import { useCallback, useState } from "react";

export const PERIODS = [7, 30, 90] as const;
const KEY = "opai-period";
const DEFAULT_PERIOD = 30;

function read(): number {
  try {
    const stored = Number(window.localStorage.getItem(KEY));
    return (PERIODS as readonly number[]).includes(stored) ? stored : DEFAULT_PERIOD;
  } catch {
    return DEFAULT_PERIOD;
  }
}

/** The one time range of the console: chosen on any page, kept for the next one. */
export function usePeriod(): [number, (days: number) => void] {
  const [period, setPeriod] = useState(read);
  const choose = useCallback((days: number) => {
    setPeriod(days);
    try {
      window.localStorage.setItem(KEY, String(days));
    } catch {
      // The choice just will not persist.
    }
  }, []);
  return [period, choose];
}
