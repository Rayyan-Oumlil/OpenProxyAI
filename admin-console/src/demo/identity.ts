type Credential = { id: string; agent: string; token_prefix: string; permissions: string[]; tools: string[]; models: string[]; expires_at: string; active: boolean };
type Rule = Record<string, unknown> & { id: string };

let credentials: Credential[] = [];
let rules: Rule[] = [
  { id: "secret-data-stays-internal", effect: "block", models: ["openai/*"], data_class_at_least: "secret" },
  { id: "agents-at-night", effect: "log", tools: ["payments__*"], time: { days: ["mon", "tue", "wed", "thu", "fri"], from: "07:00", to: "19:00", match: "outside", timezone: "America/Toronto" } },
];
let versions: { number: number; note: string; by: string; created_at: string; document: string }[] = [];
let next = 1;

// The demo's file is JSON, which is also YAML: it can be read back without a YAML library.
const document = () => JSON.stringify({ version: 1, policy: { enforcement_mode: "enforce", pii_detection_enabled: true }, attribute_rules: rules }, null, 2);

function read(text: string): { policy: Record<string, unknown>; attribute_rules?: Rule[] } {
  try {
    return JSON.parse(text);
  } catch {
    return { policy: {} };
  }
}

function changes(text: string) {
  const before = read(document());
  const after = read(text);
  const found = Object.entries(after.policy ?? {})
    .filter(([field, value]) => JSON.stringify(before.policy[field]) !== JSON.stringify(value))
    .map(([field, value]) => ({ field, from: before.policy[field], to: value as unknown }));
  if (after.attribute_rules && JSON.stringify(after.attribute_rules) !== JSON.stringify(rules)) {
    found.push({ field: "attribute_rules", from: rules, to: after.attribute_rules });
  }
  return found;
}

/** The demo's answers for agent credentials, attribute rules and the policy file. */
export function identityRoutes() {
  type Call = { ids: string[]; body: unknown };
  return [
    ["GET", /^\/api\/v1\/agents\/([^/]+)\/credentials$/, ({ ids: [agent] }: Call) => credentials.filter((c) => c.agent === agent)],
    ["POST", /^\/api\/v1\/agents\/([^/]+)\/credentials$/, ({ ids: [agent], body }: Call) => {
      const { ttl_seconds, tools, models } = body as { ttl_seconds: number; tools: string[]; models: string[] };
      const id = `cred-${next++}`;
      const expires_at = new Date(Date.now() + ttl_seconds * 1000).toISOString().replace("Z", "");
      const made = { id, agent, token_prefix: `opai_agt_…${id}`, permissions: ["proxy:llm"], tools, models, expires_at, active: true };
      credentials = [made, ...credentials];
      return { ...made, token: `opai_agt_demo_${id}` };
    }],
    ["DELETE", /^\/api\/v1\/agents\/[^/]+\/credentials\/([^/]+)$/, ({ ids: [id] }: Call) => {
      credentials = credentials.map((c) => (c.id === id ? { ...c, active: false } : c));
    }],
    ["GET", /^\/api\/v1\/attribute-rules$/, () => ({ rules })],
    ["PUT", /^\/api\/v1\/attribute-rules$/, ({ body }: Call) => {
      rules = (body as { rules: Rule[] }).rules;
      return { rules };
    }],
    ["GET", /^\/api\/v1\/policy-file$/, () => ({ document: document() })],
    ["POST", /^\/api\/v1\/policy-file\/preview$/, ({ body }: Call) => ({ changes: changes((body as { document: string }).document) })],
    ["POST", /^\/api\/v1\/policy-file\/apply$/, ({ body }: Call) => {
      const { document: text, note } = body as { document: string; note: string };
      const kept = (why: string) => {
        versions = [{ number: versions.length + 1, note: why, by: "nina@northwind.example", created_at: new Date().toISOString(), document: document() }, ...versions];
      };
      if (versions[0]?.document !== document()) kept("Before a change");
      rules = read(text).attribute_rules ?? rules;
      kept(note);
      return { version: versions[0].number };
    }],
    ["GET", /^\/api\/v1\/policy-file\/versions$/, () => ({ versions, current_matches_latest: versions[0]?.document === document() })],
    ["GET", /^\/api\/v1\/policy-file\/versions\/([^/]+)$/, ({ ids: [number] }: Call) => ({ document: versions.find((v) => String(v.number) === number)?.document ?? "" })],
  ] as const;
}
