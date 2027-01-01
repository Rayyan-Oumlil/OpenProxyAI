import { toast } from "sonner";

import { USER_CONTEXT } from "../../../sample-data/intelligence";
import { defineScreen } from "../define";
import type { Cell } from "../types";

export const userContext = defineScreen("user-context", USER_CONTEXT, (data, update) => ({
  title: "User context",
  description: "What gets added to a prompt so answers fit the person.",
  actions: [{ label: "Save", primary: true, run: () => void toast.success("Saved.") }],
  blocks: [
    {
      kind: "columns",
      columns: [
        [
          {
            kind: "facts",
            title: `${data.person}, ${data.team}`,
            facts: [["Writing style", data.style], ["Usual tasks", data.tasks], ["Language", data.languages], ["Learned from", `${data.learned_from} approved conversations`]],
          },
          {
            kind: "facts",
            title: "May be used to enrich",
            facts: data.sources.map((source): [string, Cell] => [
              source.label,
              { check: source.on, label: source.label, text: source.on ? "On" : "Off", onToggle: () => update((now) => ({ ...now, sources: now.sources.map((s) => (s.label === source.label ? { ...s, on: !s.on } : s)) })) },
            ]),
          },
        ],
        [
          {
            kind: "facts",
            title: "Before and after",
            facts: [["Typed", data.example.typed], ["Asked back", data.example.asked], ["Sent to the model, with context added", data.example.sent]],
            note: `Only material ${data.person.split(" ")[0]} is allowed to read is ever added.`,
          },
        ],
      ],
    },
  ],
}));
