import frameworks from "./frameworks.json";

export type DemoAsset = {
  asset_type: string; asset_id: string; name: string; owner: string | null; review_by: string | null; purpose: string;
  risk_rating: string | null; risk_assessed: boolean; validation_state: string; validated_by: string | null;
};

type DemoRisk = {
  id: string; title: string; likelihood: number; impact: number; status: string; mitigation: string; owner: string | null;
  review_by: string | null; links: { kind: string; ref: string; label: string | null }[];
};

const OWNER = "nina@northwind.example";
const OPTIONS = [
  { kind: "finding", ref: "injection_detection_off", label: "Prompt injection detection is off" },
  { kind: "asset", ref: "model:model-1", label: "openai/gpt-6-luna" },
  { kind: "asset", ref: "api_key:key-ci", label: "ci-pipeline" },
];

let risks: DemoRisk[] = [
  { id: "risk-1", title: "A poisoned document changes what the claims assistant says", likelihood: 3, impact: 5, status: "mitigating", mitigation: "Turn on injection detection", owner: OWNER, review_by: "2027-02-15", links: [OPTIONS[0]] },
  { id: "risk-2", title: "A build key is used outside the pipeline", likelihood: 2, impact: 4, status: "open", mitigation: "Give the key an expiry", owner: OWNER, review_by: null, links: [OPTIONS[2]] },
];
let next = 3;

const view = (r: DemoRisk) => {
  const score = r.likelihood * r.impact;
  return { ...r, score, level: score >= 15 ? "high" : score >= 8 ? "medium" : "low" };
};

/** The demo's answers for the risk register, the frameworks and the evidence pack. */
export function complianceRoutes() {
  type Call = { ids: string[]; body: unknown };
  return [
    ["GET", /^\/api\/v1\/governance\/frameworks$/, () => frameworks],
    ["GET", /^\/api\/v1\/governance\/evidence$/, () => ({ frameworks, risks: risks.map(view) })],
    ["GET", /^\/api\/v1\/governance\/risks$/, () => risks.map(view).sort((a, b) => b.score - a.score)],
    ["GET", /^\/api\/v1\/governance\/risks\/link-options$/, () => OPTIONS],
    ["POST", /^\/api\/v1\/governance\/risks$/, ({ body }: Call) => {
      const sent = body as Pick<DemoRisk, "title" | "likelihood" | "impact" | "mitigation" | "links">;
      const links = sent.links.map((l) => OPTIONS.find((o) => o.kind === l.kind && o.ref === l.ref) ?? { ...l, label: null });
      const risk = { ...sent, links, id: `risk-${next++}`, status: "open", owner: OWNER, review_by: null };
      risks = [...risks, risk];
      return view(risk);
    }],
    ["PATCH", /^\/api\/v1\/governance\/risks\/([^/]+)$/, ({ ids: [id], body }: Call) => {
      risks = risks.map((r) => (r.id === id ? { ...r, ...(body as Partial<DemoRisk>) } : r));
    }],
    ["DELETE", /^\/api\/v1\/governance\/risks\/([^/]+)$/, ({ ids: [id] }: Call) => {
      risks = risks.filter((r) => r.id !== id);
    }],
  ] as const;
}
