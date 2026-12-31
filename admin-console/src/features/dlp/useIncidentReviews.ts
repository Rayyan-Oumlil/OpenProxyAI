import { NO_REVIEWS, type IncidentState } from "../../sample-data/dlp";
import { useSample } from "../../sample-data/useSample";
import type { Tone } from "../../components/screen/Chip";

export const INCIDENT_STATE: Record<IncidentState, { text: string; tone: Tone }> = {
  open: { text: "Open", tone: "soft" },
  false_alarm: { text: "False alarm", tone: "neutral" },
  closed: { text: "Closed", tone: "neutral" },
};

/** Review marks have no endpoint yet, so they last until the page is reloaded. */
export function useIncidentReviews() {
  const [reviews, update] = useSample("incident-reviews", NO_REVIEWS);
  return {
    stateOf: (id: string): IncidentState => reviews[id] ?? "open",
    mark: (id: string, state: IncidentState) => update((now) => ({ ...now, [id]: state })),
  };
}
