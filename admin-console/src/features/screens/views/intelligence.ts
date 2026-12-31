import { toast } from "sonner";

import { REVIEW_QUEUE, USER_CONTEXT, type ReviewItem, type ReviewQueue, type ReviewState } from "../../../sample-data/intelligence";
import type { Update } from "../../../sample-data/useSample";
import { formatPercent } from "../../../lib/utils";
import { defineScreen } from "../define";
import { chip, link, type Cell, type ScreenSpec } from "../types";

const QUEUE_KEY = "review-queue";
const waiting = (queue: ReviewQueue) => queue.items.filter((item) => item.state === "waiting");
const change = (queue: ReviewQueue, id: string, patch: Partial<ReviewItem>): ReviewQueue => ({ ...queue, items: queue.items.map((item) => (item.id === id ? { ...item, ...patch } : item)) });

function approveTicked(update: Update<ReviewQueue>) {
  let count = 0;
  // Counted inside the change, so a box ticked a moment ago is not missed.
  update((now) => {
    count = waiting(now).filter((item) => item.ticked).length;
    return { ...now, items: now.items.map((item) => (item.ticked && item.state === "waiting" ? { ...item, state: "approved", ticked: false } : item)) };
  });
  if (count === 0) toast.error("Tick the conversations to approve first.");
  else toast.success(`${count} approved.`);
}

export const reviewQueue = defineScreen(QUEUE_KEY, REVIEW_QUEUE, (data, update) => ({
  title: "Review queue",
  description: "Good conversations worth reusing, waiting for a person to approve them.",
  actions: [{ label: "Approve selected", primary: true, run: () => approveTicked(update) }],
  blocks: [
    {
      kind: "columns",
      columns: [
        [
          {
            kind: "table",
            noun: "conversations",
            head: ["Pick", "Conversation", "Why it was picked", "Score"],
            rows: waiting(data).map((item) => [
              { check: item.ticked, label: item.title, onToggle: () => update((now) => change(now, item.id, { ticked: !item.ticked })) },
              link(item.title, "/approvals"),
              item.reason,
              chip(item.score.toFixed(1), "ok"),
            ]),
          },
        ],
        [
          {
            kind: "facts",
            title: "Signals that count",
            facts: data.signals.map((s) => [s.label, formatPercent(s.share, 0)]),
            note: "Mouse and typing behaviour is measured inside the company chat only, and staff are told.",
          },
        ],
      ],
    },
  ],
}));

const checkResult = (passed: boolean | null): Cell => (passed === null ? chip("Your call", "warn") : chip(passed ? "Passed" : "Failed", passed ? "ok" : "err"));

function approval(item: ReviewItem, total: number, decide: (state: ReviewState, said: string) => void): ScreenSpec {
  return {
    title: `Approve: ${item.title}`,
    description: `Item 1 of ${total}. Nothing reaches Gold without a person.`,
    actions: [
      { label: "Reject", run: () => decide("rejected", "Rejected.") },
      { label: "Send back", run: () => decide("sent_back", "Sent back.") },
      { label: "Approve to Gold", primary: true, run: () => decide("approved", "Approved to Gold.") },
    ],
    blocks: [
      {
        kind: "columns",
        columns: [
          [{ kind: "facts", title: "Cleaned conversation (Silver)", facts: [["Question", item.question], ["Answer", item.answer]] }],
          [{ kind: "facts", title: "Checks", facts: [...item.checks.map((c): [string, Cell] => [c.label, checkResult(c.passed)]), ["Who may read it", item.readers]] }],
        ],
      },
    ],
  };
}

export const approvals = defineScreen(QUEUE_KEY, REVIEW_QUEUE, (data, update) => {
  const [next, ...rest] = waiting(data);
  if (!next) {
    return { title: "Approvals", description: "Nothing reaches Gold without a person.", actions: [{ label: "Review queue", to: "/review-queue" }], blocks: [{ kind: "text", lines: ["Nothing is waiting for approval."] }] };
  }
  return approval(next, rest.length + 1, (state, said) => {
    update((now) => change(now, next.id, { state, ticked: false }));
    toast.success(said);
  });
});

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
