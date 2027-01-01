import { toast } from "sonner";

import { INVESTIGATION, type Investigation } from "../../../sample-data/assurance";
import { defineScreen } from "../define";
import type { Block } from "../types";

const comparison = (data: Investigation): Block[] =>
  data.compared ? [{ kind: "facts", title: "A good answer to the same question", facts: data.signals.map((s) => [s.label, s.good_answer]) }] : [];

export const investigate = defineScreen("investigate", INVESTIGATION, (data, update) => ({
  title: "Investigate",
  description: "Find out why an answer went wrong.",
  actions: [
    { label: data.compared ? "Hide the comparison" : "Compare with a good one", run: () => update((now) => ({ ...now, compared: !now.compared })) },
    {
      label: data.saved_as_test ? "Saved as test case" : "Save as test case",
      primary: true,
      run: () => {
        update((now) => ({ ...now, saved_as_test: true }));
        toast.success("Saved as a test case.");
      },
    },
  ],
  blocks: [
    {
      kind: "columns",
      columns: [
        [{ kind: "facts", title: `“${data.answer}” (wrong)`, facts: data.steps.map((s) => [s.stage, s.found]) }],
        [{ kind: "text", title: "Likely cause", lines: data.causes }, { kind: "facts", title: "Signals", facts: data.signals.map((s) => [s.label, s.value]) }, ...comparison(data)],
      ],
    },
  ],
}));

