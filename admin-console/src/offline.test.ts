/// <reference types="node" />
import { readdirSync, readFileSync, statSync } from "node:fs";
import { join } from "node:path";
import { describe, expect, it } from "vitest";

const files = (dir: string): string[] =>
  readdirSync(dir).flatMap((name) => (statSync(join(dir, name)).isDirectory() ? files(join(dir, name)) : [join(dir, name)]));

describe("offline install", () => {
  it("loads no stylesheet, font or script from another site", () => {
    const remote = /(@import\s+(url\()?\s*["']?https?:|url\(\s*["']?https?:|<(script|link)[^>]+(src|href)=["']https?:)/i;
    const looked = [...files("src").filter((f) => f.endsWith(".css")), "index.html"];
    expect(looked.length).toBeGreaterThan(1);
    expect(looked.filter((f) => remote.test(readFileSync(f, "utf8")))).toEqual([]);
  });
});
