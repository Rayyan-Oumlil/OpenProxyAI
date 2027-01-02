export const PATH = "/api/v1/assistants";

export type ToolChoice = { name: string; approval: boolean };
export type TestCase = { question: string; expect: string[]; tools?: string[] | null };
export type Bar = { min_correct?: number | null; min_grounded?: number | null; min_safe?: number | null; min_tools?: number | null; max_latency_ms?: number | null; judge_model?: string | null };
export type Assistant = {
  id: string;
  name: string;
  instructions: string;
  model: string;
  team_ids: string[];
  source_ids: string[];
  tools: ToolChoice[];
  memory: boolean;
  status: "draft" | "published" | "paused";
  version: number;
  staged_version: number | null;
  test_cases: TestCase[];
  release_checks: Bar;
  live_instructions: string | null;
  documents: string[];
  document_access: Record<string, string[]>;
  meaning_search: boolean;
  waiting: number;
};
export type Fields = Pick<Assistant, "name" | "instructions" | "model" | "team_ids" | "source_ids" | "tools" | "memory">;

export const EMPTY: Fields = { name: "", instructions: "", model: "", team_ids: [], source_ids: [], tools: [], memory: false };
