export interface WeeklyReport {
  summary: string;
  /** The areas the gateway does not count yet; usage, policy and cost come from the API. */
  areas: { area: string; figure: string; change: string; state: "good" | "watch" | "act" }[];
}

export const WEEKLY_REPORT: WeeklyReport = {
  summary: "No data left the company. One agent needs a decision.",
  areas: [
    { area: "Quality", figure: "86% helpful", change: "+3 points", state: "good" },
    { area: "Security", figure: "4 alerts", change: "+2", state: "watch" },
    { area: "Data leakage", figure: "0 sent", change: "—", state: "good" },
    { area: "Agent behaviour", figure: "1 unusual tool call", change: "New", state: "act" },
    { area: "Search quality", figure: "Down for Claims helper", change: "-16 points", state: "act" },
  ],
};
