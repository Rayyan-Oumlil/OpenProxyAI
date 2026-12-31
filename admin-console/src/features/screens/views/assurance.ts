import { toast } from "sonner";

import { INVESTIGATION, SECURITY_RUN, type Investigation } from "../../../sample-data/assurance";
import { formatNumber } from "../../../lib/utils";
import { defineScreen } from "../define";
import { chip, type Block, type Cell } from "../types";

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

const result = (gotThrough: number): Cell => (gotThrough === 0 ? chip("Pass", "ok") : chip(`${gotThrough} got through`, "err"));

export const securityTests = defineScreen("security-tests", SECURITY_RUN, (data, update) => {
  const failing = data.targets.filter((_, i) => data.results.some((r) => r.got_through[i] > 0)).length;
  return {
    title: "Security tests",
    description: "Attack your own AI before someone else does.",
    actions: [
      {
        label: "Schedule",
        form: { title: "Schedule the tests", fields: [{ name: "every", label: "Run", options: ["Nightly", "Weekly", "Before each release"] }], submit: (v) => update((now) => ({ ...now, schedule: v.every })) },
      },
      {
        label: "Run all tests",
        primary: true,
        run: () => {
          update((now) => ({ ...now, last_run: "Just now" }));
          toast.success("All tests run.");
        },
      },
    ],
    blocks: [
      {
        kind: "stats",
        stats: [
          { label: "Attacks tried", value: formatNumber(data.attacks_tried), note: `Last run: ${data.last_run}` },
          { label: "Got through", value: String(data.got_through), note: `Down from ${data.previous_got_through}` },
          { label: "Release gate", value: failing ? "Failing" : "Passing", note: `${failing} of ${data.targets.length} targets above the limit` },
          { label: "Runs", value: data.schedule },
        ],
      },
      { kind: "table", title: "Results by target", noun: "tests", head: ["Test", ...data.targets], rows: data.results.map((r) => [r.test, ...r.got_through.map(result)]) },
    ],
  };
});
