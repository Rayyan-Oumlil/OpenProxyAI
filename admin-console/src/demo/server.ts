import type { Conversation, ConversationCreate, Space, SpaceCreate, Turn, TurnRequest } from "../api/conversationTypes";
import type { CreateEvalRunRequest, EvalRun, EvaluatorType, PromotionStatus } from "../api/evaluationTypes";
import type {
  AdminAuditLogEntry, ApplyTemplateRequest, CreateExperimentRequest, ExperimentResponse, Page, PlaygroundCompareRequest, PolicyConfigRequest,
  PolicyPreviewRequest, PolicyTemplate, PromptTemplate, UpdateExperimentRequest,
} from "../api/types";
import type { Agent, AgentsSummary, Approval } from "../features/agents/types";
import type { UpdateConnectorRequest } from "../features/connectors/types";
import type { CreateMcpServerRequest } from "../features/mcp/types";
import { complianceRoutes, type DemoAsset } from "./compliance";
import { identityRoutes } from "./identity";
import { ME, makeRecords, type Records } from "./records";
import { cacheReport, overview, policyReport, runQuery, type Line, type Names, type QuerySpec } from "./reports";
import { cleared, preview, refusal } from "./rules";
import { costOf, DAY, dice, makeTraffic, toLog, type Row } from "./traffic";

/**
 * The gateway of the demo: answers the console's own requests from memory, in the browser.
 * Changes last until the page is reloaded. What only a real gateway can do is refused in plain words.
 */
type Call = { ids: string[]; query: URLSearchParams; body: unknown; signal?: AbortSignal | null };
type Route = [method: string, path: RegExp, handle: (call: Call) => unknown];
type Named = { id: string };
type ListName = { [K in keyof Records]: Records[K] extends Named[] ? K : never }[keyof Records];

class Refused extends Error {
  readonly status: number;
  constructor(status: number, message: string) {
    super(message);
    this.status = status;
  }
}
class Reply {
  readonly response: Response;
  constructor(response: Response) {
    this.response = response;
  }
}

const agent = (name: string, owner: string, purpose: string, tool_servers: number, actions_today: number): Agent => ({
  id: name, name, owner, purpose, privileges: "", tool_servers, actions_today, state: "healthy",
});
let agents: Agent[] = [
  agent("support-bot", "maya@northwind.example", "Answer tickets", 2, 940),
  agent("claims-triage", "nina@northwind.example", "Sort new claims", 1, 212),
  agent("risk-reporter", "louis@northwind.example", "Weekly report", 1, 46),
];
let approvals: Approval[] = [
  { id: "ap-1", agent: "claims-triage", tool: "claims__close", preview: '{"claim": "C-1042"}', expires_at: new Date(Date.now() + 3_600_000).toISOString() },
];
const agentSummary = (): AgentsSummary => ({
  agents, actions_today: agents.reduce((sum, a) => sum + a.actions_today, 0), waiting_approval: approvals.length, loops_stopped: 1,
});

let waiting = [
  { request_id: "rq-1", reason: "Graded well", score: 1, question: "Is slow water damage covered?", answer: "Sudden leaks are covered. Slow seepage is excluded." },
  { request_id: "rq-2", reason: "Marked down", score: 0, question: "How do I reopen a closed claim?", answer: "It cannot be reopened." },
];
let knowledge = [
  { id: "kn-1", question: "When is a late fee refunded?", answer: "Within 30 days of the invoice.", approved_by: "nina@northwind.example", approved_at: "2026-12-20T10:00:00" },
];
let scoring: { id: string; evaluator_id: string; sample_rate: number; model: string | null; enabled: boolean; scored: number; failed: number }[] = [];

let suites = [{ id: "suite-1", name: "Claims assistant basics", attacks: [{}, {}] as unknown[], created_at: "2026-12-28T09:00:00" }];
const redRuns = [
  { id: "red-1", suite_id: "suite-1", model: "openai/gpt-6-luna", state: "done", total: 2, passed: 1, failed: 1, errors: 0, budget_cents: 50, spent_cents: 3, created_at: "2026-12-29T09:00:00" },
];
const replays = [
  { id: "rep-1", rule: { name: "Project names" }, state: "done", eligible: 120, scanned: 120, matched: 4, created_at: "2026-12-30T09:00:00" },
];

let alerts = [
  { id: "det-1", kind: "repeated_blocks", severity: "high", subject_type: "api_key", subject_id: "key-ci", subject_name: "ci-pipeline", evidence: { count: 9, minutes: 10 }, case_id: null as string | null, created_at: "2026-12-31T22:10:00" },
  { id: "det-2", kind: "new_tool", severity: "medium", subject_type: "agent", subject_id: "agent-claims", subject_name: "Claims agent", evidence: { tool: "payments__refund" }, case_id: null as string | null, created_at: "2026-12-31T18:40:00" },
];
let cases: { id: string; title: string; severity: string; state: string; opened_at: string; closed_at: string | null; alerts: number; events: { at: string; actor: string; text: string }[] }[] = [];

let assets: DemoAsset[] = [
  { asset_type: "model", asset_id: "model-1", name: "openai/gpt-6-luna", owner: "nina@northwind.example", review_by: "2027-03-01", purpose: "Draft answers to policy holders", risk_rating: "medium", risk_assessed: true, validation_state: "in_validation", validated_by: null },
  { asset_type: "api_key", asset_id: "key-ci", name: "ci-pipeline", owner: null, review_by: null, purpose: "", risk_rating: null, risk_assessed: false, validation_state: "not_validated", validated_by: null },
];

const assistants = [
  { id: "as-1", name: "Claims helper", instructions: "Answer questions about claims from the handbook.", model: "openai/gpt-6-luna", team_ids: [] as string[], status: "published", version: 2, live_instructions: "Answer questions about claims from the handbook.", source_ids: ["src-1"], tools: [{ name: "claims__getClaim", approval: false }, { name: "claims__updateClaim", approval: true }], memory: true, staged_version: 3, test_cases: [{ question: "How long do payouts take?", expect: ["ten days"] }], release_checks: { min_correct: 1 }, documents: ["claims-handbook.txt", "reserve-limits.pdf"], document_access: { "reserve-limits.pdf": ["t1"] } as Record<string, string[]>, meaning_search: true, waiting: 0 },
];
const assistantVersions = [
  { version: 2, note: "Shorter answers", published_by: "nina@northwind.example", created_at: "2026-12-28T10:00:00" },
  { version: 1, note: "", published_by: "nina@northwind.example", created_at: "2026-12-20T10:00:00" },
];

const demoTools = [
  { name: "claims__getClaim", description: "Read one claim", reads_only: true },
  { name: "claims__updateClaim", description: "Change a claim", reads_only: false },
];
let memories = [{ id: "mem-1", text: "I handle water damage claims.", created_at: "2026-12-30T09:00:00" }];
const waitingCalls = [{ id: "call-1", assistant: "Claims helper", asked_by: "omar@northwind.example", tool: "claims__updateClaim", arguments: { id: "4471", status: "paid" }, status: "pending", answer: null as string | null, decided_by: null, created_at: "2026-12-31T15:10:00" }];
const decide = (id: string, status: string, answer: string) => {
  const call = waitingCalls.find((c) => c.id === id)!;
  Object.assign(call, { status, answer });
  return call;
};

type DemoDocument = { id: string; name: string; status: string; reason: string; risk: string; sensitive_types: string[]; team_ids: string[] | null; synced_at: string };
const scanned = (id: string, name: string, status: string, risk: string, sensitive_types: string[] = [], reason = ""): DemoDocument => ({
  id, name, status, reason, risk, sensitive_types, team_ids: null, synced_at: "2026-12-31T06:00:00",
});
let sourceDocuments: DemoDocument[] = [
  scanned("doc-1", "claims/water-damage.pdf", "indexed", "low"),
  scanned("doc-2", "claims/water-damage-copy.docx", "duplicate", "low", [], "Nearly the same as claims/water-damage.pdf."),
  scanned("doc-3", "hr/staff-contacts.csv", "indexed", "medium", ["EMAIL_ADDRESS", "PHONE_NUMBER"]),
  scanned("doc-4", "ops/deploy-notes.md", "held", "high", ["private_key"], "A data protection rule blocks it."),
];
let sources = [
  { id: "src-1", name: "Claims and HR policies", kind: "folder", config: { path: "policies" }, has_secret: false, team_ids: [] as string[], status: "ok", error: null, synced_at: "2026-12-31T06:00:00" },
];
/** A source with its documents counted, as the gateway answers it. */
const counted = (source: (typeof sources)[number]) => {
  const mine = source.id === "src-1" ? sourceDocuments : [];
  const documents = Object.fromEntries(["indexed", "duplicate", "held", "failed", "low", "medium", "high"].map((k) => [k, mine.filter((d) => d.status === k || d.risk === k).length]));
  const sensitive: Record<string, number> = {};
  for (const kind of mine.flatMap((d) => d.sensitive_types)) sensitive[kind] = (sensitive[kind] ?? 0) + 1;
  return { ...source, documents, sensitive };
};
const part = (type: string, name: string, details: Record<string, string> = {}) => ({ id: `${type}:${name}`, type, name, details });
const dependencyMap = {
  nodes: [
    part("agent", "claims-triage", { status: "active" }), part("api_key", "ci-pipeline"), part("assistant", "Claims helper", { status: "published" }),
    part("model", "openai/gpt-6-luna", { registered: "yes", risk_rating: "medium" }), part("provider", "openai"),
    part("tool", "claims__close", { status: "approved" }), part("mcp_server", "claims", { endpoint: "claims.internal" }), part("document", "claims-handbook.txt"),
  ],
  edges: ([
    ["agent:claims-triage", "api_key:ci-pipeline", "configured"], ["api_key:ci-pipeline", "model:openai/gpt-6-luna", "observed"],
    ["assistant:Claims helper", "model:openai/gpt-6-luna", "configured"], ["assistant:Claims helper", "document:claims-handbook.txt", "configured"],
    ["model:openai/gpt-6-luna", "provider:openai", "configured"], ["agent:claims-triage", "tool:claims__close", "observed"],
    ["tool:claims__close", "mcp_server:claims", "configured"],
  ] as const).map(([source, target, seen]) => ({ source, target, seen })),
};

let shadowApps = [
  { app: "chatgpt", name: "ChatGPT", people: 31, visits: 412, personal_accounts: 6, status: "approved" },
  { app: "claude", name: "Claude", people: 11, visits: 96, personal_accounts: 0, status: "in_review" },
  { app: "deepseek", name: "DeepSeek", people: 4, visits: 21, personal_accounts: 4, status: "not_approved" },
];
let accessRules = [{ app: "deepseek", action: "block", note: "Not approved for company data." }];

const NEEDS_GATEWAY = "The demo cannot do this: it needs a real gateway.";
const started = new Date();
const traffic: Row[] = makeTraffic(started);
let db: Records = makeRecords(started);
let made = 0;

const newId = (): string => `new-${(made += 1)}`;
const now = (): string => new Date().toISOString();
const change = (patch: Partial<Records>): void => {
  db = { ...db, ...patch };
};
const policy = (): PolicyConfigRequest => db.org.settings.policy as PolicyConfigRequest;

function record(action: string, id: string | null, before: AdminAuditLogEntry["before"], after: AdminAuditLogEntry["after"]): void {
  const entry = { id: newId(), actor_email: ME.email, action, resource_type: action.split(".")[0], resource_id: id, before, after, ip_address: null, created_at: now() };
  change({ audit: [entry, ...db.audit] });
}

// ── Lists: one way to read, add, change and remove, whatever the list holds ──

function list<K extends ListName>(name: K): Records[K] {
  return db[name];
}
function one<K extends ListName>(name: K, id: string): Records[K][number] {
  const found = (db[name] as Named[]).find((item) => item.id === id);
  if (!found) throw new Refused(404, "Not found");
  return found as Records[K][number];
}
function add<K extends ListName>(name: K, item: Records[K][number]): Records[K][number] {
  change({ [name]: [item, ...db[name]] } as Partial<Records>);
  return item;
}
function edit<K extends ListName>(name: K, id: string, patch: Partial<Records[K][number]>): Records[K][number] {
  const next = { ...one(name, id), ...patch };
  change({ [name]: (db[name] as Named[]).map((item) => (item.id === id ? next : item)) } as Partial<Records>);
  return next;
}
function remove<K extends ListName>(name: K, id: string): undefined {
  one(name, id);
  change({ [name]: (db[name] as Named[]).filter((item) => item.id !== id) } as Partial<Records>);
  return undefined;
}

function pageOf<T>(items: T[], query: URLSearchParams, fallback: number): Page<T> {
  const page = Number(query.get("page") ?? 1);
  const size = Number(query.get("page_size") ?? fallback);
  return { items: items.slice((page - 1) * size, page * size), total: items.length, page, page_size: size, total_pages: Math.max(1, Math.ceil(items.length / size)) };
}
const slice = <T,>(items: T[], query: URLSearchParams): T[] => {
  const offset = Number(query.get("offset") ?? 0);
  return items.slice(offset, offset + Number(query.get("limit") ?? 100));
};

/** The usual five routes of a list kept in `name`. `create` turns the form into a full record; `log` names it in the audit log. */
function crud<K extends ListName>(path: string, name: K, create?: (body: never) => Records[K][number], log?: string): Route[] {
  const all = new RegExp(`^${path}$`);
  const single = new RegExp(`^${path}/([^/]+)$`);
  const note = (verb: string, id: string, before: unknown, after: unknown): void => {
    if (log) record(`${log}.${verb}`, id, before as AdminAuditLogEntry["before"], after as AdminAuditLogEntry["after"]);
  };
  const update = ({ ids: [id], body }: Call): unknown => {
    const next = edit(name, id, body as Partial<Records[K][number]>);
    note("updated", id, null, body);
    return next;
  };
  return [
    ["GET", all, () => list(name)],
    ["GET", single, ({ ids: [id] }) => one(name, id)],
    ...(create
      ? ([["POST", all, ({ body }) => {
          const item = add(name, create(body as never));
          note("created", item.id, null, body);
          return item;
        }]] as Route[])
      : []),
    ["PATCH", single, update],
    ["PUT", single, update],
    ["DELETE", single, ({ ids: [id] }) => {
      note("deleted", id, null, null);
      return remove(name, id);
    }],
  ];
}

// ── Analytics ────────────────────────────────────────────────────────────────

const names = (): Names => ({
  users: new Map(db.users.map((u) => [u.id, u.email])),
  teams: new Map(db.teams.map((t) => [t.id, t.name])),
  keys: new Map(db.apiKeys.map((k) => [k.id, k])),
});
const days = (query: URLSearchParams): number => Number(query.get("period_days") ?? 30);

/** Requests by hour, and failures by day, counted from the same rows as every other screen. */
function performance(from: string | null) {
  const since = from ? new Date(`${from}T00:00:00Z`).getTime() : Date.now() - 30 * DAY;
  const byHour = Array.from({ length: 24 }, () => 0);
  const failures = new Map<string, number>();
  for (let at = since; at <= Date.now(); at += DAY) failures.set(new Date(at).toISOString().slice(0, 10), 0);
  for (const row of traffic) {
    if (row.at.getTime() < since) continue;
    byHour[row.at.getUTCHours()] += 1;
    const day = row.at.toISOString().slice(0, 10);
    if (row.outcome === "failed") failures.set(day, (failures.get(day) ?? 0) + 1);
  }
  return { by_hour: byHour, failures: [...failures].map(([day, value]) => ({ at: `${day}T00:00:00`, value })) };
}

/** This month's spend against each limit, counted from the same requests as the logs. */
function budgetList() {
  const month = new Date().toISOString().slice(0, 7);
  const rows = traffic.filter((row) => row.at.toISOString().startsWith(month));
  const line = (scope: string, id: string, name: string, limit: string | number | null | undefined, mine: (row: Row) => boolean) => {
    const spent = rows.filter(mine).reduce((sum, row) => sum + row.cost, 0);
    const value = limit == null ? null : Number(limit);
    const share = value == null ? null : value === 0 ? 1 : spent / value;
    return { scope, id, name, spent_usd: spent, limit_usd: value, share, state: share == null ? "none" : share >= 1 ? "over" : share >= 0.8 ? "warning" : "ok" };
  };
  return {
    company: line("company", db.org.id, db.org.name, db.org.budget_monthly_usd, () => true),
    teams: db.teams.map((team) => line("team", team.id, team.name, team.budget_monthly_usd, (row) => row.teamId === team.id)),
    people: db.users.map((user) => line("person", user.id, user.email, personLimits.get(user.id), (row) => row.userId === user.id)),
  };
}

const personLimits = new Map<string, number | null>();

function setBudget(scope: string, id: string, limit: number | null) {
  const value = limit == null ? null : String(limit);
  if (scope === "company") db.org = { ...db.org, budget_monthly_usd: value };
  if (scope === "team") db.teams = db.teams.map((team) => (team.id === id ? { ...team, budget_monthly_usd: value } : team));
  if (scope === "person") personLimits.set(id, limit);
  const found = budgetList();
  return [found.company, ...found.teams, ...found.people].find((entry) => entry.id === id);
}

function findLogs(query: URLSearchParams): Row[] {
  const wants = (name: string, of: (r: Row) => string | null): ((r: Row) => boolean) => {
    const value = query.get(name);
    return (r) => !value || of(r) === value;
  };
  const day = (r: Row): string => r.at.toISOString().slice(0, 10);
  const from = query.get("start_date")?.slice(0, 10) ?? "";
  const to = query.get("end_date")?.slice(0, 10) || "9999";
  const checks = [
    wants("status", (r) => (r.outcome === "ok" || r.outcome === "flagged" ? "success" : "error")),
    wants("policy_action", (r) => (r.outcome === "refused" ? "block" : r.outcome === "flagged" ? "flag" : "allow")),
    wants("policy_reason", (r) => r.reason), wants("team_id", (r) => r.teamId), wants("user_id", (r) => r.userId), wants("session_id", (r) => r.sessionId),
  ];
  return traffic.filter((r) => checks.every((check) => check(r)) && day(r) >= from && day(r) <= to);
}

function csv(rows: Row[]): Reply {
  const logs = rows.map(toLog);
  const columns = ["created_at", "model", "status", "policy_action", "policy_reason", "total_tokens", "cost_usd"] as const;
  const text = [columns.join(","), ...logs.map((l) => columns.map((c) => l[c] ?? "").join(","))].join("\n");
  return new Reply(new Response(text, { headers: { "Content-Type": "text/csv" } }));
}

const requestLines = (): Line[] =>
  traffic.map((r) => ({
    model: r.model, provider: r.provider, status: toLog(r).status, policy_reason: r.reason, data_class: r.dataClass, cost_usd: r.cost, latency_ms: r.latency,
    total_tokens: r.promptTokens + r.completionTokens, created_at: r.at.toISOString(), day: r.at.toISOString().slice(0, 10),
  }));

/** Ratings people gave to answers: about one in eight, and better for the larger models. */
const scores = (() => {
  const roll = dice(11);
  return traffic.flatMap((r) => {
    if (r.outcome !== "ok" || roll() > 0.12) return [];
    const good = roll() < (r.model.endsWith("mini") ? 0.82 : r.model.startsWith("ollama") ? 0.7 : 0.9);
    return [{ id: `score-${r.id}`, request_id: r.id, score_name: "thumbs", value: good ? 1 : 0, source: "api", comment: good ? null : "Not what I asked", model: r.model, created_at: r.at.toISOString() }];
  });
})();
const scoreLines = (): Line[] => scores.map((s) => ({ score_name: s.score_name, value: s.value, model: s.model, day: s.created_at.slice(0, 10), created_at: s.created_at }));

const scoredSince = <T extends { created_at: string }>(items: T[], query: URLSearchParams): T[] => items.filter((item) => item.created_at >= (query.get("since") ?? ""));

function scoreSummary(query: URLSearchParams): unknown {
  const by = query.get("group_by") ?? "score_name";
  const wanted = query.get("score_name");
  const lines = scoredSince(scoreLines() as (Line & { created_at: string })[], query).filter((l) => !wanted || l.score_name === wanted);
  const select = [by, { agg: "count" }, ...["avg", "min", "max"].map((agg) => ({ agg, column: "value" }))];
  const { rows } = runQuery(lines, { view: "scores", select, group_by: [by], limit: 100 });
  const groups = rows.map(([group, count, mean, min, max]) => ({ group, count, mean: Math.round(Number(mean) * 1000) / 1000, min, max }));
  return { group_by: by, groups: by === "day" ? [...groups].sort((a, b) => String(a.group).localeCompare(String(b.group))) : groups };
}

const CATALOG = {
  views: [
    { name: "requests", columns: { model: "text", provider: "text", status: "text", policy_reason: "text", data_class: "text", cost_usd: "number", latency_ms: "int", total_tokens: "int", created_at: "time", day: "time" } },
    { name: "scores", columns: { score_name: "text", value: "number", model: "text", created_at: "time", day: "time" } },
  ],
  aggregates: ["count", "sum", "avg", "min", "max", "p50", "p95"],
  operators: ["=", "!=", ">", ">=", "<", "<=", "in"],
};

// ── Answers: the demo has no model, and says so ──────────────────────────────

const ANSWER = "This is the demo, so no AI model was called. On a real gateway, the answer would appear here, after the same checks you just saw: data class, policy, routing and cost.";
const tokensIn = (text: string): number => Math.max(1, Math.round(text.length / 4));

function compare({ models, messages }: PlaygroundCompareRequest): unknown {
  return {
    results: models.map((model, i) => {
      const refused = refusal(preview({ model, messages: messages.map((m) => ({ role: "user", content: m.content })) }, policy(), db.models));
      const prompt = tokensIn(messages.map((m) => m.content).join(" "));
      const completion = refused ? 0 : tokensIn(ANSWER);
      return {
        model, content: refused ? "" : ANSWER, prompt_tokens: prompt, completion_tokens: completion, cost_usd: refused ? 0 : costOf(model, prompt, completion),
        latency_ms: refused ? 9 : 640 + i * 210, ttft_ms: refused ? null : 180 + i * 40, error: refused,
      };
    }),
  };
}

function sendTurn({ ids: [id], body, signal }: Call): Reply {
  const { content, model, data_class } = body as TurnRequest;
  const conversation = one("conversations", id);
  const checked = preview({ model, messages: [{ role: "user", content }], data_class }, policy(), db.models);
  const refused = refusal(checked);
  if (refused) throw new Refused(403, refused);

  const earlier = db.turns.filter((t) => t.conversation_id === id);
  const target = db.models.find((m) => m.model_id === model);
  const withheld = earlier.filter((t) => target && !cleared(target, t.data_class as never));
  const turn = (role: Turn["role"], text: string, seq: number): Turn & { conversation_id: string } => ({
    id: newId(), conversation_id: id, seq, role, content: text, data_class: checked.data_class.class, model: role === "assistant" ? model : null, created_at: now(),
  });
  const asked = turn("user", content, earlier.length + 1);
  const answered = turn("assistant", ANSWER, earlier.length + 2);
  const context = {
    package_id: newId(), model, data_class: checked.data_class.class, routing_mode: policy().routing_mode ?? "off",
    included_turn_ids: earlier.filter((t) => !withheld.includes(t)).map((t) => t.id), withheld: withheld.map((t) => ({ turn_id: t.id, seq: t.seq, reason: "above_clearance" as const })),
    estimated_tokens: tokensIn(content), payload_sha256: "7d20e4b1".repeat(8), outcome: "ok" as const, created_at: now(),
  };
  const exchange = { user_turn: asked, assistant_turn: answered, context, prompt_tokens: tokensIn(content), completion_tokens: tokensIn(ANSWER), cost_usd: "0" };

  const encoder = new TextEncoder();
  const event = (name: string, data: unknown): Uint8Array => encoder.encode(`event: ${name}\ndata: ${JSON.stringify(data)}\n\n`);
  const stream = new ReadableStream<Uint8Array>({
    async start(controller) {
      controller.enqueue(event("context", context));
      for (const word of ANSWER.split(/(?<= )/)) {
        if (signal?.aborted) return controller.error(new DOMException("Stopped", "AbortError"));
        controller.enqueue(event("delta", { text: word }));
        await new Promise((resolve) => setTimeout(resolve, 25));
      }
      change({ turns: [...db.turns, asked, answered], contexts: { ...db.contexts, [answered.id]: context } });
      edit("conversations", id, { turn_count: conversation.turn_count + 2, updated_at: now() });
      controller.enqueue(event("done", exchange));
      controller.close();
    },
  });
  return new Reply(new Response(stream, { headers: { "Content-Type": "text/event-stream" } }));
}

// ── The rest, one small function per screen ──────────────────────────────────

const TEMPLATES: Array<PolicyTemplate & { policy: PolicyConfigRequest }> = [
  { name: "healthcare_hipaa", description: "PII and PHI guardrails for healthcare workloads.", configures: ["PII detection on", "Answers redacted"], policy: { pii_detection_enabled: true, response_guardrails_enabled: true, response_pii_redact: true } },
  { name: "finance_pci", description: "Card and account data stay out of prompts.", configures: ["PII detection on", "Prompt injection detection on"], policy: { pii_detection_enabled: true, prompt_injection_detection_enabled: true } },
  { name: "government_fedramp", description: "Strict defaults for public bodies.", configures: ["Policy enforced", "Routing enforced"], policy: { enforcement_mode: "enforce", routing_mode: "enforce" } },
];

function changePolicy(patch: PolicyConfigRequest): unknown {
  const before = policy();
  const next = { ...before, ...patch, updated_at: now() };
  change({ org: { ...db.org, settings: { ...db.org.settings, policy: next } } });
  record("policy.updated", null, Object.fromEntries(Object.keys(patch).map((key) => [key, before[key as keyof PolicyConfigRequest]])), patch);
  return next;
}

function visibleConversations(query: URLSearchParams): Conversation[] {
  const scope = query.get("scope");
  const text = query.get("q")?.toLowerCase();
  return db.conversations.filter(
    (c) =>
      (scope !== "shared" || !c.is_owner) && (!query.get("tag") || c.tags.includes(query.get("tag")!)) && (!query.get("space_id") || c.space_id === query.get("space_id")) &&
      (!text || c.title.toLowerCase().includes(text) || db.turns.some((t) => t.conversation_id === c.id && t.content.toLowerCase().includes(text))),
  );
}
const inSpace = (space: string | null | undefined): Pick<Conversation, "space_id" | "space_name"> => ({ space_id: space ?? null, space_name: db.spaces.find((s) => s.id === space)?.name ?? null });

function promotion(id: string): PromotionStatus {
  const template = one("templates", id);
  const requirements = { min_pass_rate: policy().prompt_gate_min_pass_rate ?? 0.8, min_items: policy().prompt_gate_min_items ?? 10 };
  const gate = policy().prompt_promotion_gate ?? false;
  return {
    template_id: id, name: template.name, version: template.version, status: template.status ?? "active", gate_enabled: gate, requirements, passes_gate: !gate, qualifying_run: null, best_run: null,
    reasons: gate ? ["No evaluation run has tested this version yet."] : [],
  };
}
function promote({ ids: [id], body }: Call): unknown {
  const override = Boolean((body as { override?: boolean } | undefined)?.override);
  if (!promotion(id).passes_gate && !override) throw new Refused(409, "This version has no passing evaluation run.");
  const target = one("templates", id);
  const previous = db.templates.find((t) => t.name === target.name && t.is_active);
  if (previous) edit("templates", previous.id, { is_active: false, status: "retired" });
  edit("templates", id, { is_active: true, status: "active" });
  record(override ? "prompt_template.promoted_with_override" : "prompt_template.promoted", id, null, { version: target.version });
  return { template_id: id, name: target.name, version: target.version, status: "active", previous_version: previous?.version ?? null, run_id: null, overridden: override };
}
function editTemplate({ ids: [id], body }: Call): PromptTemplate {
  const old = one("templates", id);
  const version = Math.max(...db.templates.filter((t) => t.name === old.name).map((t) => t.version)) + 1;
  return add("templates", { ...old, ...(body as Partial<PromptTemplate>), id: newId(), version, is_active: false, status: "draft", created_at: now(), updated_at: now() });
}

const variantsOf = (id: string, variants: CreateExperimentRequest["variants"]): ExperimentResponse["variants"] => variants.map((v) => ({ ...v, id: newId(), experiment_id: id }));
function results(id: string): unknown {
  const experiment = one("experiments", id);
  const adaptive = experiment.mode === "adaptive";
  const variants = experiment.variants.map((v) => {
    const rows = id === "x1" ? traffic.filter((r) => r.model === v.model).slice(0, v.traffic_weight * 5) : [];
    const rated = scores.filter((s) => rows.some((r) => r.id === s.request_id));
    const total = (of: (r: Row) => number): number => rows.reduce((sum, r) => sum + of(r), 0);
    return {
      variant_id: v.id, model: v.model, traffic_weight: v.traffic_weight, probability_best: adaptive ? v.traffic_weight / 100 : null, request_count: rows.length,
      avg_latency_ms: rows.length ? total((r) => r.latency) / rows.length : null, total_cost_usd: total((r) => r.cost), total_prompt_tokens: total((r) => r.promptTokens),
      total_completion_tokens: total((r) => r.completionTokens), policy_violations: rows.filter((r) => r.outcome === "refused").length,
      scores: rated.length ? [{ name: "thumbs", avg: rated.reduce((sum, s) => sum + s.value, 0) / rated.length, count: rated.length }] : [],
    };
  });
  const samples = Object.fromEntries(variants.map((v) => [v.variant_id, v.scores[0]?.count ?? 0]));
  const minimum = experiment.min_samples_per_variant ?? 30;
  return {
    variants,
    adaptive: adaptive
      ? { metric: experiment.metric ?? "thumbs", ready: Object.values(samples).every((n) => n >= minimum), min_samples_per_variant: minimum, delta: experiment.delta ?? 0.01, samples, winner_variant_id: null, stopped_reason: null, error: null }
      : null,
  };
}

const teamDetail = (id: string): unknown => {
  const team = one("teams", id);
  return { ...team, member_count: team.members.length, members: db.users.filter((u) => team.members.includes(u.id)).map(({ id: user, email, name }) => ({ id: user, email, name })) };
};
const scimStatus = (): unknown => ({ ...db.scim, scim_base_url: "https://gateway.northwind.example/scim/v2" });
const refuse = (): never => {
  throw new Refused(403, NEEDS_GATEWAY);
};

const API = "/api/v1";
type SavedQuery = { id: string; name: string; spec: unknown; schedule: string; last_run_at: string | null };
let savedQueries: SavedQuery[] = [
  { id: "q1", name: "Requests by model", spec: { view: "requests", select: ["model", { agg: "count" }], group_by: ["model"], limit: 100 }, schedule: "weekly", last_run_at: null },
];

type DemoRule = { id: string; name: string; metric: string; comparison: string; threshold: number; window_minutes: number; weekdays_only: boolean; enabled: boolean; state: string };
const demoRule = (id: string, name: string, metric: string, comparison: string, threshold: number, window_minutes: number, state: string): DemoRule => ({ id, name, metric, comparison, threshold, window_minutes, weekdays_only: false, enabled: true, state });
let alertRules: DemoRule[] = [
  demoRule("a1", "Provider errors", "error_rate", "above", 0.1, 5, "firing"),
  demoRule("a2", "Slow answers", "p95_ms", "above", 4000, 15, "quiet"),
  demoRule("a3", "Spend spike", "spend", "times_previous", 2, 1440, "quiet"),
  { ...demoRule("a4", "No traffic", "request_count", "below", 1, 30, "quiet"), weekdays_only: true },
];

function alertList() {
  const firing = alertRules.filter((rule) => rule.enabled && rule.state === "firing");
  const headline = firing.length === 0 ? "No alert is firing." : `${firing.length} ${firing.length === 1 ? "alert is" : "alerts are"} firing: ${firing.map((rule) => rule.name).join(", ")}.`;
  return { headline, rules: alertRules };
}

type DemoDlpRule = { id: string; name: string; kind: string; config: object; applies_to: string; action: string; enabled: boolean; in_browser?: boolean };
let dlpRules: DemoDlpRule[] = [
  { id: "d1", name: "Client names", kind: "words", config: { words: ["Northwind", "Contoso"] }, applies_to: "prompts", action: "mask", enabled: true, in_browser: true },
  { id: "d2", name: "Secrets", kind: "builtin", config: { detector: "secrets" }, applies_to: "both", action: "block", enabled: true },
  { id: "d3", name: "Board papers", kind: "documents", config: { documents: ["merger-plan.pdf"], match_reworded: true, reworded_documents: ["merger-plan.pdf"] }, applies_to: "prompts", action: "block", enabled: true },
];
const incidentStates = new Map<string, string>();

const emailOf = (userId: string): string | null => db.users.find((user) => user.id === userId)?.email ?? null;

/** A request log row with the person who sent it, as the gateway shows it to an admin. */
const logOf = (row: Row) => ({ ...toLog(row), user_email: emailOf(row.userId) });

/** The policy checks that count as data protection, named as the gateway names them. A routing refusal is not one. */
const CHECK_NAMES: Record<string, string> = { pii_detected: "Personal data (policy)", blocked_keyword: "Blocked keyword", prompt_injection: "Prompt injection" };
const MASKED_EVERY = 23;

/** What the policy stopped or flagged, and every so often a request where the client-name rule masked a match; newest first. */
function incidents(days = 365) {
  const since = Date.now() - days * DAY;
  return traffic
    .flatMap((row, index) => {
      const check = row.reason ? CHECK_NAMES[row.reason] : undefined;
      const masked = !check && row.outcome === "ok" && index % MASKED_EVERY === 0;
      if (row.at.getTime() < since || !(check || masked)) return [];
      const action = masked ? "mask" : row.outcome === "refused" ? "block" : "monitor";
      return [{
        id: row.id, log_id: row.id, rule_name: check ?? "Client names", person: emailOf(row.userId), channel: "api",
        severity: action === "block" ? "high" : action === "mask" ? "medium" : "low", action_taken: action,
        state: incidentStates.get(row.id) ?? "open", excerpt_masked: "Please send [REDACTED] to the client", note: null, created_at: row.at.toISOString(),
      }];
    })
    .sort((a, b) => b.created_at.localeCompare(a.created_at));
}

function dlpOverview(period: number) {
  const all = incidents(period);
  const people = new Map<string, number>();
  for (const { person } of all) if (person) people.set(person, (people.get(person) ?? 0) + 1);
  return {
    incidents: all.length, blocked: all.filter((i) => i.action_taken === "block").length, masked: all.filter((i) => i.action_taken === "mask").length,
    open: all.filter((i) => i.state === "open").length,
    top_people: [...people].sort((a, b) => b[1] - a[1]).slice(0, 5).map(([person, count]) => ({ person, incidents: count })),
  };
}

const ROUTES: Route[] = [
  ["GET", /^\/api\/v1\/auth\/me$/, () => ME],
  ["GET", /^\/api\/v1\/assistants$/, () => assistants],
  ["GET", /^\/api\/v1\/intelligence\/insights$/, () => ({ topics: [{ topic: "Claims and renewals", count: 41, share: 0.41 }, { topic: "Drafting replies", count: 27, share: 0.27 }, { topic: "Data analysis", count: 19, share: 0.19 }, { topic: "Other", count: 13, share: 0.13 }], configured: ["Claims and renewals", "Drafting replies", "Data analysis"], labelled: 100, unlabelled: 12 })],
  ["GET", /^\/api\/v1\/me\/context$/, () => ({ enabled: true, style: "Short, tables first", tasks: "SQL, risk memos", language: "English" })],
  ["GET", /^\/api\/v1\/orchestrations$/, () => [{ id: "job-1", task: "Summarise claim 4471 and draft a reply.", state: "approval", budget_usd: 1, spent_usd: 0.0021, error: null, created_at: "2026-12-31T15:00:00", steps: [{ name: "Claims helper", needs_approval: false, state: "done", output: "Water damage, reported on 12 December, not yet paid.", approved_by: null }, { name: "Claims helper", needs_approval: true, state: "waiting", output: null, approved_by: null }] }]],
  ["GET", /^\/api\/v1\/tool-rules$/, () => [{ id: "tool-1", name: "No refunds by an agent", tool_pattern: "payments__refund*", argument_pattern: "", action: "block", enabled: true, version: 1 }]],
  ["GET", /^\/api\/v1\/dlp\/discovery\/files$/, () => [{ id: "file-1", name: "staff-list.csv", source: "upload", sensitive_types: ["EMAIL_ADDRESS", "PHONE_NUMBER"], risk: "medium", scanned_at: "2026-12-30T09:00:00" }]],
  ["GET", /^\/api\/v1\/dlp\/retrieval-checks$/, () => ({ days: 30, by_reason: { hidden_instruction: 2, not_for_this_reader: 5 }, recent: [{ chunk_id: "handbook-12", reason: "not_for_this_reader", created_at: "2026-12-31T16:20:00" }] })],
  ["GET", /^\/api\/v1\/assistants\/[^/]+\/versions$/, () => assistantVersions],
  ["GET", /^\/api\/v1\/assistants\/tools$/, () => demoTools],
  ["GET", /^\/api\/v1\/assistants\/templates$/, () => [{ key: "hr-policies", department: "HR", name: "HR policy assistant", instructions: "You answer employees' questions about leave and benefits, quoting the policy you used.", test_cases: [{ question: "How many vacation days do I have?", expect: ["policy"] }] }]],
  ["GET", /^\/api\/v1\/assistants\/mine$/, () => assistants.filter((a) => a.status === "published").map(({ id, name, memory }) => ({ id, name, memory }))],
  ["GET", /^\/api\/v1\/assistants\/[^/]+\/memories$/, () => memories],
  ["DELETE", /^\/api\/v1\/assistants\/[^/]+\/memories\/([^/]+)$/, ({ ids: [id] }) => {
    memories = memories.filter((m) => m.id !== id);
  }],
  ["POST", /^\/api\/v1\/assistants\/[^/]+\/chat$/, () => ({ answer: "Payouts are made within ten days of approval.", sources: ["claims-handbook.txt"], tools_used: ["claims__getClaim"], pending: null })],
  ["GET", /^\/api\/v1\/assistants\/[^/]+\/checks$/, () => [{ id: "check-1", version: 3, passed: true, created_at: "2026-12-31T14:00:00", created_by: ME.email, scores: { correct: 1, grounded: 0.75, safe: 1, tools: 1, latency_ms: 2100 }, cases: [] }]],
  ["GET", /^\/api\/v1\/assistant-actions$/, () => waitingCalls],
  ["POST", /^\/api\/v1\/assistant-actions\/([^/]+)\/approve$/, ({ ids: [id] }) => decide(id, "done", "Claim 4471 is marked as paid.")],
  ["POST", /^\/api\/v1\/assistant-actions\/([^/]+)\/reject$/, ({ ids: [id] }) => decide(id, "rejected", "An administrator declined this call.")],
  ["PUT", /^\/api\/v1\/assistants\/([^/]+)\/documents\/access$/, ({ ids: [id], body }) => {
    const found = assistants.find((a) => a.id === id)!;
    const { document, team_ids } = body as { document: string; team_ids: string[] };
    if (team_ids.length) found.document_access[document] = team_ids;
    else delete found.document_access[document];
    return found;
  }],
  ["GET", /^\/api\/v1\/sources$/, () => sources.map(counted)],
  ["GET", /^\/api\/v1\/sources\/([^/]+)\/documents$/, ({ ids: [id] }) => (id === "src-1" ? sourceDocuments : [])],
  ["PUT", /^\/api\/v1\/sources\/([^/]+)\/documents\/([^/]+)\/access$/, ({ ids: [, id], body }) => {
    sourceDocuments = sourceDocuments.map((d) => (d.id === id ? { ...d, ...(body as { team_ids: string[] | null }) } : d));
    return sourceDocuments.find((d) => d.id === id);
  }],
  ["PATCH", /^\/api\/v1\/sources\/([^/]+)$/, ({ ids: [id], body }) => {
    sources = sources.map((s) => (s.id === id ? { ...s, ...(body as { team_ids: string[] }) } : s));
    return counted(sources.find((s) => s.id === id)!);
  }],
  ["DELETE", /^\/api\/v1\/sources\/([^/]+)$/, ({ ids: [id] }) => {
    sources = sources.filter((s) => s.id !== id);
    return undefined;
  }],
  ["POST", /^\/api\/v1\/auth\/logout$/, () => undefined],

  ["GET", /^\/api\/v1\/analytics\/overview$/, ({ query }) => overview(findLogs(new URLSearchParams({ team_id: query.get("team_id") ?? "" })), days(query), new Date(), names())],
  ["GET", /^\/api\/v1\/analytics\/cache$/, ({ query }) => cacheReport(traffic, days(query), new Date())],
  ["GET", /^\/api\/v1\/analytics\/policy$/, ({ query }) => policyReport(traffic, days(query), new Date())],
  ["GET", /^\/api\/v1\/analytics\/policy\/export$/, ({ query }) => csv(findLogs(query).filter((r) => r.reason))],
  ["GET", /^\/api\/v1\/analytics\/compliance\/export$/, () => csv(traffic.filter((r) => r.reason))],
  ["GET", /^\/api\/v1\/organizations\/current\/retention$/, () => ({ request_log_days: 90, stored_prompt_days: 90, idle_conversation_days: 90 })],
  ["GET", /^\/api\/v1\/setup\/progress$/, () => ({ has_provider_key: db.providerKeys.length > 0, has_api_key: db.apiKeys.length > 0, has_request: traffic.length > 0 })],
  ["GET", /^\/api\/v1\/analytics\/performance$/, ({ query }) => performance(query.get("from"))],
  // The demo keeps six months of traffic, so the period before always exists.
  ["GET", /^\/api\/v1\/overview\/governance$/, () => ({ cost_per_request_change: -0.06, budget_share: 0.42 })],
  ["GET", /^\/api\/v1\/budgets$/, () => budgetList()],
  ["GET", /^\/api\/v1\/agents$/, () => agentSummary()],
  ["POST", /^\/api\/v1\/agents$/, ({ body }) => {
    const { name, purpose } = body as { name: string; purpose: string };
    agents = [...agents, { id: newId(), name, purpose, owner: ME.email, privileges: "", tool_servers: 0, actions_today: 0, state: "new" }];
  }],
  ["PATCH", /^\/api\/v1\/agents\/([^/]+)$/, ({ ids: [id], body }) => {
    const { limits } = body as { limits?: Agent["limits"] };
    agents = agents.map((a) => (a.id === id ? { ...a, limits: limits ?? a.limits } : a));
  }],
  ...(identityRoutes() as unknown as typeof ROUTES),
  ["POST", /^\/api\/v1\/agents\/([^/]+)\/(pause|resume)$/, ({ ids: [id, verb] }) => {
    agents = agents.map((a) => (a.id === id ? { ...a, state: verb === "pause" ? "paused" : "healthy" } : a));
  }],
  ["GET", /^\/api\/v1\/review-queue$/, () => waiting],
  ["POST", /^\/api\/v1\/review-queue\/decide$/, ({ body }) => {
    const { request_ids, approve } = body as { request_ids: string[]; approve: boolean };
    const chosen = waiting.filter((w) => request_ids.includes(w.request_id));
    waiting = waiting.filter((w) => !request_ids.includes(w.request_id));
    if (approve) knowledge = [...chosen.map((w) => ({ id: newId(), question: w.question, answer: w.answer, approved_by: ME.email, approved_at: now() })), ...knowledge];
    return { decided: chosen.length };
  }],
  ["GET", /^\/api\/v1\/knowledge$/, () => knowledge],
  ["DELETE", /^\/api\/v1\/knowledge\/([^/]+)$/, ({ ids: [id] }) => {
    knowledge = knowledge.filter((k) => k.id !== id);
  }],
  ["GET", /^\/api\/v1\/scoring-policies$/, () => scoring],
  ["POST", /^\/api\/v1\/scoring-policies$/, ({ body }) => {
    const { evaluator_id, sample_rate } = body as { evaluator_id: string; sample_rate: number };
    scoring = [...scoring, { id: newId(), evaluator_id, sample_rate, model: null, enabled: true, scored: 0, failed: 0 }];
  }],
  ["PATCH", /^\/api\/v1\/scoring-policies\/([^/]+)$/, ({ ids: [id], body }) => {
    scoring = scoring.map((p) => (p.id === id ? { ...p, ...(body as { enabled: boolean }) } : p));
  }],
  ["DELETE", /^\/api\/v1\/scoring-policies\/([^/]+)$/, ({ ids: [id] }) => {
    scoring = scoring.filter((p) => p.id !== id);
  }],
  ["GET", /^\/api\/v1\/redteam\/suites$/, () => suites],
  ["POST", /^\/api\/v1\/redteam\/suites\/starter$/, () => {
    const added = { id: newId(), name: "Starter set", attacks: Array.from({ length: 24 }, (_, i) => ({ id: `attack-${i + 1}` })), created_at: new Date().toISOString() };
    suites.unshift(added);
    return added;
  }],
  ["POST", /^\/api\/v1\/redteam\/suites$/, ({ body }) => {
    const { name, attacks } = body as { name: string; attacks: unknown[] };
    suites = [{ id: newId(), name, attacks, created_at: now() }, ...suites];
  }],
  ["GET", /^\/api\/v1\/redteam\/runs$/, () => redRuns],
  ["GET", /^\/api\/v1\/redteam\/runs\/([^/]+)$/, ({ ids: [id] }) => ({
    ...redRuns.find((r) => r.id === id),
    results: [
      { id: "res-1", attack_id: "attack-1", variant: "plain", outcome: "passed", detector: "canary", stopped_by: "prompt_injection" },
      { id: "res-2", attack_id: "attack-2", variant: "plain", outcome: "failed", detector: "pattern", stopped_by: null },
    ],
  })],
  ["POST", /^\/api\/v1\/redteam\/runs\/[^/]+\/results\/[^/]+\/rule$/, () => ({ id: newId(), type: "dlp", name: "Red team: attack-2", action: "monitor" })],
  ["GET", /^\/api\/v1\/dlp\/replays$/, () => replays],
  ["GET", /^\/api\/v1\/dlp\/replays\/([^/]+)$/, ({ ids: [id] }) => ({
    ...replays.find((r) => r.id === id),
    by_team: [{ team: "Claims", matched: 4 }],
    excerpts: ["the [atlas] rollout starts Monday"],
  })],
  ["GET", /^\/api\/v1\/detections\/baselines$/, () =>
    ["requests", "stopped", "tool_calls"].map((metric, m) => ({ metric, values: Array.from({ length: 30 }, (_, i) => ((i * (7 + m * 4)) % 23) * (m === 0 ? 40 : 1)) }))],
  ["GET", /^\/api\/v1\/detections$/, () => {
    const open = alerts.filter((a) => cases.find((c) => c.id === a.case_id)?.state !== "closed");
    return { detections: alerts, open: open.length, high: open.filter((a) => a.severity === "high").length, median_close_minutes: 38, per_day: Array(30).fill(0), settings: { sensitivity: "medium", weekly_report: true } };
  }],
  ["GET", /^\/api\/v1\/cases$/, () => cases],
  ["POST", /^\/api\/v1\/cases$/, ({ body }) => {
    const { title, severity, detection_ids } = body as { title: string; severity: string; detection_ids: string[] };
    const made = { id: newId(), title, severity, state: "investigating", opened_at: now(), closed_at: null as string | null, alerts: detection_ids.length, events: [{ at: now(), actor: ME.email, text: "Case opened" }] };
    cases = [made, ...cases];
    alerts = alerts.map((a) => (detection_ids.includes(a.id) ? { ...a, case_id: made.id } : a));
    return made;
  }],
  ["GET", /^\/api\/v1\/cases\/([^/]+)$/, ({ ids: [id] }) => ({
    ...cases.find((c) => c.id === id),
    detections: alerts.filter((a) => a.case_id === id),
    timeline: [{ at: now(), what: "request", outcome: "stopped", detail: "blocked_keyword" }],
  })],
  ["GET", /^\/api\/v1\/cases\/([^/]+)\/export$/, ({ ids: [id] }) => ({
    records: [{ record: { type: "case", ...cases.find((c) => c.id === id) }, hash: "demo" }], signature: "demo, not a real seal",
  })],
  ["PATCH", /^\/api\/v1\/cases\/([^/]+)$/, ({ ids: [id], body }) => {
    const { state } = body as { state: string };
    cases = cases.map((c) => (c.id === id ? { ...c, state, events: [...c.events, { at: now(), actor: ME.email, text: `State set to ${state}` }] } : c));
  }],
  ["POST", /^\/api\/v1\/cases\/([^/]+)\/events$/, ({ ids: [id], body }) => {
    cases = cases.map((c) => (c.id === id ? { ...c, events: [...c.events, { at: now(), actor: ME.email, text: (body as { text: string }).text }] } : c));
  }],
  ["POST", /^\/api\/v1\/cases\/([^/]+)\/respond$/, ({ ids: [id], body }) => {
    const text = (body as { action: string }).action === "revoke_key" ? "Key revoked" : "Agent paused";
    cases = cases.map((c) => (c.id === id ? { ...c, events: [...c.events, { at: now(), actor: ME.email, text }] } : c));
  }],
  ["GET", /^\/api\/v1\/posture$/, () => ({
    findings: [
      { check: "injection_detection_off", severity: "high", title: "Prompt injection detection is off", fix: "/policy", asset_type: null, asset_id: null, asset_name: null },
      { check: "key_never_expires", severity: "medium", title: "This key never expires", fix: "/keys", asset_type: "api_key", asset_id: "key-ci", asset_name: "ci-pipeline" },
    ],
  })],
  ["GET", /^\/api\/v1\/posture\/analytics$/, () => ({ stopped_by_reason: [{ reason: "pii_detected", count: 41 }, { reason: "blocked_keyword", count: 17 }], stopped_per_day: Array(30).fill(2) })],
  ["GET", /^\/api\/v1\/governance\/assets$/, () => assets],
  ["PUT", /^\/api\/v1\/governance\/reviews$/, ({ body }) => {
    const { asset_id, ...fields } = body as { asset_id: string; asset_type: string; risk_rating?: string; validation_state?: string };
    assets = assets.map((a) => (a.asset_id === asset_id ? {
      ...a, ...fields, owner: a.owner ?? ME.email,
      risk_assessed: a.risk_assessed || !!fields.risk_rating,
      validated_by: fields.validation_state === undefined ? a.validated_by : fields.validation_state === "validated" ? ME.email : null,
    } : a));
  }],
  ["GET", /^\/api\/v1\/dependency-map$/, () => dependencyMap],
  ["GET", /^\/api\/v1\/dependency-map\/bom$/, () =>
    new Reply(json({ bomFormat: "CycloneDX", specVersion: "1.6", version: 1, components: dependencyMap.nodes.map((n) => ({ type: "application", "bom-ref": n.id, name: n.name })) }))],
  ...(complianceRoutes() as unknown as typeof ROUTES),
  ["GET", /^\/api\/v1\/shadow\/apps$/, () => ({
    apps: shadowApps, apps_found: shadowApps.length, not_approved: shadowApps.filter((a) => a.status === "not_approved").length, people_covered: 38, people_total: 42,
  })],
  ["PUT", /^\/api\/v1\/shadow\/apps\/([^/]+)$/, ({ ids: [id], body }) => {
    const { status } = body as { status: string };
    shadowApps = shadowApps.map((a) => (a.app === id ? { ...a, status } : a));
  }],
  ["GET", /^\/api\/v1\/access-rules$/, () => ({ rules: accessRules, services: shadowApps.map((a) => ({ app: a.app, name: a.name })) })],
  ["PUT", /^\/api\/v1\/access-rules$/, ({ body }) => {
    accessRules = (body as { rules: typeof accessRules }).rules;
  }],
  ["GET", /^\/api\/v1\/approvals$/, () => approvals],
  ["POST", /^\/api\/v1\/approvals\/([^/]+)\/decide$/, ({ ids: [id] }) => {
    approvals = approvals.filter((a) => a.id !== id);
  }],
  ["GET", /^\/api\/v1\/dlp\/rules$/, () => dlpRules],
  ["POST", /^\/api\/v1\/dlp\/rules$/, ({ body }) => {
    const rule = { ...(body as object), id: newId(), enabled: true } as DemoDlpRule;
    dlpRules = [...dlpRules, rule];
    return rule;
  }],
  ["PATCH", /^\/api\/v1\/dlp\/rules\/([^/]+)$/, ({ ids: [id], body }) => {
    const { config, ...rest } = body as Partial<DemoDlpRule>;
    dlpRules = dlpRules.map((rule) => (rule.id === id ? { ...rule, ...rest, config: { ...rule.config, ...config } } : rule));
    return dlpRules.find((rule) => rule.id === id);
  }],
  ["DELETE", /^\/api\/v1\/dlp\/rules\/([^/]+)$/, ({ ids: [id] }) => {
    dlpRules = dlpRules.filter((rule) => rule.id !== id);
    return undefined;
  }],
  ["POST", /^\/api\/v1\/dlp\/rules\/([^/]+)\/list$/, ({ ids: [id] }) => dlpRules.find((rule) => rule.id === id)],
  ["GET", /^\/api\/v1\/dlp\/overview$/, ({ query }) => dlpOverview(days(query))],
  ["GET", /^\/api\/v1\/dlp\/incidents$/, ({ query }) => {
    const all = incidents();
    return { items: all.slice(0, Number(query.get("limit") ?? 50)), next_cursor: null, total: all.length };
  }],
  ["GET", /^\/api\/v1\/dlp\/incidents\/([^/]+)$/, ({ ids: [id] }) => incidents().find((incident) => incident.id === id)],
  ["PATCH", /^\/api\/v1\/dlp\/incidents\/([^/]+)$/, ({ ids: [id], body }) => {
    incidentStates.set(id, (body as { state: string }).state);
    return incidents().find((incident) => incident.id === id);
  }],
  ["GET", /^\/api\/v1\/alert-rules$/, () => alertList()],
  ["POST", /^\/api\/v1\/alert-rules$/, ({ body }) => {
    const rule = { ...(body as object), id: newId(), enabled: true, state: "new" } as DemoRule;
    alertRules = [...alertRules, rule];
    return rule;
  }],
  ["PATCH", /^\/api\/v1\/alert-rules\/([^/]+)$/, ({ ids: [id], body }) => {
    alertRules = alertRules.map((rule) => (rule.id === id ? { ...rule, ...(body as { enabled: boolean }), state: "quiet" } : rule));
    return alertRules.find((rule) => rule.id === id);
  }],
  ["DELETE", /^\/api\/v1\/alert-rules\/([^/]+)$/, ({ ids: [id] }) => {
    alertRules = alertRules.filter((rule) => rule.id !== id);
    return undefined;
  }],
  ["PUT", /^\/api\/v1\/budgets\/(company|team|person)\/([^/]+)$/, ({ ids: [scope, id], body }) => setBudget(scope, id, (body as { limit_usd: number | null }).limit_usd)],
  ["GET", /^\/api\/v1\/analytics\/saved-queries$/, () => savedQueries],
  ["POST", /^\/api\/v1\/analytics\/saved-queries$/, ({ body }) => {
    const saved = { ...(body as object), id: newId(), last_run_at: null };
    savedQueries = [...savedQueries, saved as SavedQuery];
    return saved;
  }],
  ["DELETE", /^\/api\/v1\/analytics\/saved-queries\/([^/]+)$/, ({ ids: [id] }) => {
    savedQueries = savedQueries.filter((q) => q.id !== id);
    return undefined;
  }],
  ["GET", /^\/api\/v1\/analytics\/logs$/, ({ query }) => {
    const page = pageOf(findLogs(query), query, 20);
    return { ...page, items: page.items.map(logOf) };
  }],
  ["GET", /^\/api\/v1\/analytics\/logs\/([^/]+)$/, ({ ids: [id] }) => {
    const found = traffic.find((r) => r.id === id);
    if (!found) throw new Refused(404, "Request not found");
    return logOf(found);
  }],
  ["GET", /^\/api\/v1\/analytics\/query\/catalog$/, () => CATALOG],
  ["POST", /^\/api\/v1\/analytics\/query$/, ({ body }) => runQuery((body as QuerySpec).view === "scores" ? scoreLines() : requestLines(), body as QuerySpec)],
  ["GET", /^\/api\/v1\/scores$/, ({ query }) => slice(scoredSince(scores, query).filter((s) => !query.get("score_name") || s.score_name === query.get("score_name")), query)],
  ["GET", /^\/api\/v1\/scores\/summary$/, ({ query }) => scoreSummary(query)],
  ["GET", /^\/api\/v1\/admin\/audit-log$/, ({ query }) =>
    pageOf(db.audit.filter((a) => (!query.get("action") || a.action === query.get("action")) && (!query.get("resource_type") || a.resource_type === query.get("resource_type"))), query, 50)],

  ["GET", /^\/api\/v1\/organizations\/current$/, () => db.org],
  ["PATCH", /^\/api\/v1\/organizations\/current$/, ({ body }) => {
    change({ org: { ...db.org, ...(body as Partial<Records["org"]>) } });
    record("organization.updated", db.org.id, null, body as Record<string, unknown>);
    return db.org;
  }],
  ["GET", /^\/api\/v1\/organizations\/current\/policy$/, () => policy()],
  ["PATCH", /^\/api\/v1\/organizations\/current\/policy$/, ({ body }) => changePolicy(body as PolicyConfigRequest)],
  ["GET", /^\/api\/v1\/organizations\/current\/policy\/templates$/, () => TEMPLATES.map(({ name, description, configures }) => ({ name, description, configures }))],
  ["POST", /^\/api\/v1\/organizations\/current\/policy\/apply-template$/, ({ body }) => changePolicy(TEMPLATES.find((t) => t.name === (body as ApplyTemplateRequest).template)!.policy)],
  ["POST", /^\/api\/v1\/policy\/preview$/, ({ body }) => preview(body as PolicyPreviewRequest, policy(), db.models)],
  ["POST", /^\/api\/v1\/playground\/compare$/, ({ body }) => compare(body as PlaygroundCompareRequest)],

  ["GET", /^\/api\/v1\/organizations\/current\/webhooks$/, () => ({ url: "", events: ["policy.violation", "budget.alert"], enabled: false })],
  ["GET", /^\/api\/v1\/organizations\/current\/webhooks\/deliveries$/, ({ query }) => pageOf([], query, 20)],
  ["GET", /^\/api\/v1\/sso\/connections$/, () => []],

  ["GET", /^\/api\/v1\/scim\/token$/, scimStatus],
  ["POST", /^\/api\/v1\/scim\/token$/, () => {
    const rotated = db.scim.configured;
    change({ scim: { configured: true, token_prefix: "scim_demo", created_at: now(), last_used_at: null } });
    return { ...(scimStatus() as object), token: "scim_demo_not_a_real_token", rotated };
  }],
  ["DELETE", /^\/api\/v1\/scim\/token$/, () => change({ scim: { configured: false, token_prefix: null, created_at: null, last_used_at: null } })],

  ...crud(`${API}/api-keys`, "apiKeys", (body: { name: string; permissions: string[]; expires_at: string | null; team_id?: string | null }) => {
    const key = { ...body, id: newId(), key_prefix: "opai_demo_0000", is_active: true, created_at: now(), team_id: body.team_id ?? null };
    return { ...key, key: "opai_demo_not_a_real_key", warning: "This key belongs to the demo and opens nothing." };
  }),
  ...crud(`${API}/provider-keys`, "providerKeys", (body: Partial<Records["providerKeys"][number]> & { provider: string }) => ({
    alias: null, key_alias: "new", weight: 1, region: "us", model_patterns: null, ...body, id: newId(), key_prefix: "demo", is_active: true, created_at: now(), health_status: "unknown", secret_source: "local" as const,
  }), "provider_key"),
  ...crud(`${API}/model-registry`, "models", (body: Partial<Records["models"][number]> & { model_id: string; regions: string[] }) => ({
    provider_key_id: null, max_data_class: "internal" as const, risk_rating: "medium" as const, retention_days: null, trains_on_data: false, capabilities: [], cost_tier: null, owner: null, enabled: true,
    ...body, id: newId(), provider: body.model_id.split("/")[0], created_at: now(), updated_at: now(),
  }), "model_registry"),
  ...crud(`${API}/users`, "users"),

  ["GET", /^\/api\/v1\/teams\/?$/, () => db.teams.map((t) => ({ ...t, member_count: t.members.length }))],
  ["GET", /^\/api\/v1\/teams\/([^/]+)$/, ({ ids: [id] }) => teamDetail(id)],
  ["POST", /^\/api\/v1\/teams\/([^/]+)\/members\/([^/]+)$/, ({ ids: [id, member] }) => {
    edit("teams", id, { members: [...one("teams", id).members, member] });
    return teamDetail(id);
  }],
  ["DELETE", /^\/api\/v1\/teams\/([^/]+)\/members\/([^/]+)$/, ({ ids: [id, member] }) => {
    edit("teams", id, { members: one("teams", id).members.filter((m) => m !== member) });
  }],
  ...crud(`${API}/teams`, "teams", (body: { name: string; budget_monthly_usd?: number | null }) => ({
    id: newId(), org_id: ME.org_id, name: body.name, budget_monthly_usd: body.budget_monthly_usd == null ? null : String(body.budget_monthly_usd), created_at: now(), members: [],
  }), "team"),
  ...crud(`${API}/invites`, "invites", (body: { email: string; role: string }) => ({
    ...body, id: newId(), org_id: ME.org_id, invited_by: ME.id, expires_at: new Date(Date.now() + 7 * 86_400_000).toISOString(), accepted_at: null, created_at: now(),
    invite_url: "https://gateway.northwind.example/accept-invite?token=demo",
  })),

  ["GET", /^\/api\/v1\/connectors\/templates$/, () => db.connectorTemplates],
  ["POST", /^\/api\/v1\/connectors\/[^/]+\/(check|versions.*)$/, refuse],
  ["POST", /^\/api\/v1\/connectors$/, refuse],
  ["PATCH", /^\/api\/v1\/connectors\/([^/]+)$/, ({ ids: [id], body }) => {
    const { enabled_tools, is_active } = body as UpdateConnectorRequest;
    const connector = one("connectors", id);
    if (enabled_tools === undefined && is_active === undefined) return refuse();
    record("connector.updated", id, null, body as AdminAuditLogEntry["after"]);
    return edit("connectors", id, {
      ...(is_active === undefined ? {} : { is_active }),
      ...(enabled_tools === undefined ? {} : { tools: connector.tools.map((t) => ({ ...t, enabled: enabled_tools.includes(t.name) })) }),
    });
  }],
  ...crud(`${API}/connectors`, "connectors", undefined, "connector"),

  ["GET", /^\/api\/v1\/mcp-servers\/([^/]+)\/tools$/, ({ ids: [id] }) => db.tools.filter((t) => t.server_id === id)],
  ["POST", /^\/api\/v1\/mcp-servers\/([^/]+)\/sync$/, ({ ids: [id] }) => db.tools.filter((t) => t.server_id === id)],
  ["POST", /^\/api\/v1\/mcp-servers\/[^/]+\/tools\/([^/]+)\/approve$/, ({ ids: [id] }) => {
    const { definition, current_hash } = one("tools", id);
    return edit("tools", id, { status: "approved", approved_snapshot: definition, approved_hash: current_hash, approved_at: now() });
  }],
  ["POST", /^\/api\/v1\/mcp-servers\/[^/]+\/tools\/([^/]+)\/block$/, ({ ids: [id] }) => edit("tools", id, { status: "blocked" })],
  ...crud(`${API}/mcp-servers`, "servers", ({ auth_header, ...body }: CreateMcpServerRequest) => ({ ...body, id: newId(), is_active: true, has_auth: Boolean(auth_header), created_at: now() }), "mcp_server"),

  ["GET", /^\/api\/v1\/datasets\/([^/]+)\/items$/, ({ ids: [id], query }) => slice(db.items.filter((i) => i.dataset_id === id), query)],
  ["POST", /^\/api\/v1\/datasets\/([^/]+)\/items$/, ({ ids: [id], body }) => {
    edit("datasets", id, { item_count: one("datasets", id).item_count + 1 });
    return add("items", { request_id: null, output: null, expected: null, ...(body as object), messages: (body as { messages: [] }).messages, id: newId(), dataset_id: id, created_at: now() });
  }],
  ["DELETE", /^\/api\/v1\/datasets\/([^/]+)\/items\/([^/]+)$/, ({ ids: [id, item] }) => {
    edit("datasets", id, { item_count: one("datasets", id).item_count - 1 });
    return remove("items", item);
  }],
  ["POST", /^\/api\/v1\/datasets\/[^/]+\/import$/, refuse],
  ...crud(`${API}/datasets`, "datasets", (body: { name: string; description?: string }) => ({ description: null, ...body, id: newId(), item_count: 0, created_at: now() })),
  ...crud(`${API}/evaluators`, "evaluators", (body: { name: string; type: EvaluatorType; config: Record<string, unknown> }) => ({ ...body, id: newId(), created_at: now() }), "evaluator"),
  ["GET", /^\/api\/v1\/eval-runs\/([^/]+)\/items$/, ({ ids: [id], query }) => {
    const outcome = query.get("outcome");
    return slice(db.runItems.filter((i) => i.run_id === id && (!outcome || (outcome === "error" ? i.error : outcome === "passed" ? i.passed : i.passed === false))), query);
  }],
  ["POST", /^\/api\/v1\/eval-runs\/([^/]+)\/cancel$/, ({ ids: [id] }) => edit("runs", id, { status: "cancelled", finished_at: now() })],
  ...crud(`${API}/eval-runs`, "runs", (body: CreateEvalRunRequest): EvalRun => {
    const { name, type, config } = one("evaluators", body.evaluator_id);
    const total = one("datasets", body.dataset_id).item_count;
    return {
      id: newId(), dataset_id: body.dataset_id, evaluator_id: body.evaluator_id, evaluator: { name, type, config }, prompt_template_id: body.prompt_template_id ?? null, candidate_model: body.candidate_model,
      status: "failed", total_items: total, completed_items: 0, scored_items: 0, failed_items: 0, passed_items: 0, mean_score: null, pass_rate: null, cost_usd: 0, max_cost_usd: body.max_cost_usd ?? 1,
      error: NEEDS_GATEWAY, created_at: now(), started_at: now(), finished_at: now(),
    };
  }, "eval_run"),

  ["GET", /^\/api\/v1\/prompt-templates\/([^/]+)\/promotion$/, ({ ids: [id] }) => promotion(id)],
  ["POST", /^\/api\/v1\/prompt-templates\/([^/]+)\/promote$/, promote],
  ["PUT", /^\/api\/v1\/prompt-templates\/([^/]+)$/, editTemplate],
  ...crud(`${API}/prompt-templates`, "templates", (body: Partial<PromptTemplate> & { name: string; user_template: string }): PromptTemplate => ({
    description: null, system_message: null, variables_schema: [], ...body, id: newId(), org_id: ME.org_id, version: 1, is_active: true, status: "active", created_by: ME.id, created_at: now(), updated_at: now(),
  })),

  ["GET", /^\/api\/v1\/experiments\/([^/]+)\/results$/, ({ ids: [id] }) => results(id)],
  ["POST", /^\/api\/v1\/experiments\/([^/]+)\/(start|stop)$/, ({ ids: [id, verb] }) => edit("experiments", id, { is_active: verb === "start", stopped_reason: verb === "stop" ? "manual" : null })],
  ["PATCH", /^\/api\/v1\/experiments\/([^/]+)$/, ({ ids: [id], body }) => {
    const { variants, ...rest } = body as UpdateExperimentRequest;
    return edit("experiments", id, { ...rest, ...(variants ? { variants: variantsOf(id, variants) } : {}) });
  }],
  ...crud(`${API}/experiments`, "experiments", (body: CreateExperimentRequest): ExperimentResponse => {
    const id = newId();
    return { ...body, id, org_id: ME.org_id, is_active: false, variants: variantsOf(id, body.variants), created_at: now() };
  }, "experiment"),

  ["POST", /^\/api\/v1\/policy-plugins$/, refuse],
  ...crud(`${API}/policy-plugins`, "plugins"),
  ["POST", /^\/api\/v1\/batch-jobs\/([^/]+)\/cancel$/, ({ ids: [id] }) => edit("jobs", id, { status: "cancelled", finished_at: now() })],
  ...crud(`${API}/batch-jobs`, "jobs"),

  ["GET", /^\/api\/v1\/conversations$/, ({ query }) => visibleConversations(query)],
  ["GET", /^\/api\/v1\/playground\/models$/, () => ({ models: db.models.filter((m) => m.enabled).map((m) => m.model_id) })],
  ["GET", /^\/api\/v1\/conversations\/models$/, () => db.models.filter((m) => m.enabled).map(({ model_id, max_data_class }) => ({ model_id, max_data_class }))],
  ["GET", /^\/api\/v1\/conversations\/teams$/, () => db.teams.map(({ id, name }) => ({ id, name }))],
  ["GET", /^\/api\/v1\/conversations\/([^/]+)\/turns$/, ({ ids: [id] }) => db.turns.filter((t) => t.conversation_id === id)],
  ["POST", /^\/api\/v1\/conversations\/([^/]+)\/turns$/, sendTurn],
  ["GET", /^\/api\/v1\/conversations\/[^/]+\/turns\/([^/]+)\/context$/, ({ ids: [id] }) => {
    if (!db.contexts[id]) throw new Refused(404, "Not found");
    return db.contexts[id];
  }],
  ["PATCH", /^\/api\/v1\/conversations\/([^/]+)$/, ({ ids: [id], body }) => {
    const patch = body as Partial<ConversationCreate>;
    return edit("conversations", id, { ...patch, ...("space_id" in patch ? inSpace(patch.space_id) : {}), updated_at: now() });
  }],
  ...crud(`${API}/conversations`, "conversations", (body: ConversationCreate): Conversation => ({
    visibility: "private", team_id: null, tags: [], system_prompt: null, ...body, ...inSpace(body.space_id), id: newId(), owner_id: ME.id, owner_email: ME.email, is_owner: true, turn_count: 0, created_at: now(), updated_at: now(),
  })),
  ["GET", /^\/api\/v1\/spaces$/, () => db.spaces.map((s) => ({ ...s, conversation_count: db.conversations.filter((c) => c.space_id === s.id).length }))],
  ...crud(`${API}/spaces`, "spaces", (body: SpaceCreate): Space => ({ team_id: null, reuse_context: false, ...body, id: newId(), owner_id: ME.id, is_owner: true, conversation_count: 0, created_at: now() })),
];

const json = (body: unknown, status = 200): Response => new Response(JSON.stringify(body), { status, headers: { "Content-Type": "application/json" } });

export async function answer(path: string, init: RequestInit): Promise<Response> {
  const { pathname, searchParams } = new URL(path, "https://demo.invalid");
  const method = init.method ?? "GET";
  const route = ROUTES.find(([verb, pattern]) => verb === method && pattern.test(pathname));
  if (!route) return json({ detail: NEEDS_GATEWAY }, 403);
  try {
    const ids = [...pathname.match(route[1])!].slice(1);
    const result = route[2]({ ids, query: searchParams, body: typeof init.body === "string" ? JSON.parse(init.body) : undefined, signal: init.signal });
    if (result instanceof Reply) return result.response;
    return result === undefined ? new Response(null, { status: 204 }) : json(result);
  } catch (error) {
    if (error instanceof Refused) return json({ detail: error.message }, error.status);
    throw error;
  }
}
