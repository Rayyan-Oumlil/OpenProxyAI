import { describe, expect, it } from 'vitest'

// What the docs tell a reader to run or call must be ours: openproxy.ai belongs to someone else.
const files = import.meta.glob(
  [
    '../../README.md',
    '../../docs/**/*.md',
    '../../docs-site/{docs,blog}/**/*.{md,mdx}', // not its .ts: Vite would need Docusaurus to read it
    '../../sdk/{python,typescript}/{src,README.md}',
    '../../sdk/{python,typescript}/src/**/*.{py,ts}',
    './**/*.ts',
    '!./**/*.test.ts',
    '../design/*.html',
    '../public/llms.txt',
  ],
  { query: '?raw', import: 'default', eager: true },
) as Record<string, string>

describe('the addresses we publish', () => {
  it('are read from the documentation too', () => {
    expect(Object.keys(files).filter((name) => name.includes('docs-site/docs/')).length).toBeGreaterThan(30)
  })

  it('never point at a domain that is not ours', () => {
    const wrong = Object.entries(files).flatMap(([name, text]) =>
      (text.match(/(?<![\w.-])[\w.-]*openproxy\.(ai|com|io|dev)\b/g) ?? []).map((address) => `${name}: ${address}`),
    )
    expect(wrong).toEqual([])
  })
})
