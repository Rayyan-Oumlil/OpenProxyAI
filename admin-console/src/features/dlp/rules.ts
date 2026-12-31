import type { PolicyConfigResponse } from "../../api/types";
import { protections, type Protection } from "../home/homeData";

export interface Rule extends Protection {
  id: string;
  /** The words, entities or models the rule is configured with. */
  values: string[];
  note: string;
}

interface RuleShape {
  id: string;
  name: string;
  values: (policy: PolicyConfigResponse) => string[];
  note: string;
}

const RULES: RuleShape[] = [
  { id: "personal-data", name: "Personal data", values: (p) => p.pii_entities, note: "An empty list means every kind the gateway detects." },
  { id: "prompt-injection", name: "Prompt injection", values: () => [], note: "Looks for instructions that try to override the model." },
  { id: "blocked-words", name: "Blocked keywords", values: (p) => p.blocked_keywords, note: "A client list cannot be uploaded yet: add the words in Policy." },
  { id: "answers", name: "Personal data in answers", values: () => [], note: "Removes personal data from what the model sends back." },
  { id: "models", name: "Allowed models", values: (p) => p.allowed_models, note: "An empty list means any model may be used." },
];

/** The content rules the policy really has, with what each does right now. */
export function contentRules(policy: PolicyConfigResponse): Rule[] {
  const rows = protections(policy, null);
  return RULES.map((shape) => ({ ...rows.find((row) => row.name === shape.name)!, id: shape.id, values: shape.values(policy), note: shape.note }));
}
