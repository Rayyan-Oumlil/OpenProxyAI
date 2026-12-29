import { describe, expect, it } from "vitest";

import { API_BASE_URL } from "../api/client";
import { firstRequest, SNIPPET_LANGUAGES } from "./snippets";

describe("the first request shown with a new key", () => {
  it.each(SNIPPET_LANGUAGES)("$label goes to this console's gateway, with the key", ({ id }) => {
    const snippet = firstRequest(id, "opai_dev_secret");
    expect(snippet).toContain(`${API_BASE_URL}/v1`);
    expect(snippet).toContain("opai_dev_secret");
    expect(snippet.match(/https?:\/\/[^/"\s]+/g)).toEqual([API_BASE_URL]);
  });
});
