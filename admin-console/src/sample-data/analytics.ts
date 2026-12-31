export interface SavedQuestion {
  id: string;
  name: string;
  runs: string;
}

export const SAVED_QUESTIONS: SavedQuestion[] = [
  { id: "q1", name: "Cost by team, this month", runs: "Weekly" },
  { id: "q2", name: "Stopped requests by person", runs: "Daily" },
  { id: "q3", name: "Models used by Marketing", runs: "Saved" },
];
