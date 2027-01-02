import { describe, expect, it } from "vitest";

import { ruleBody } from "./CustomRules";

describe("rules about people", () => {
  it("asks for the built-in detector by name", () => {
    expect(ruleBody("names", "")).toEqual({ kind: "builtin", config: { detector: "names" } });
    expect(ruleBody("health", "")).toEqual({ kind: "builtin", config: { detector: "health" } });
  });
});
