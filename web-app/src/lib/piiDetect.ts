/**
 * Browser port of backend/app/services/pii_detection.py, used by the home page's sample.
 * It must find exactly what the gateway's built-in detector finds; change both together.
 */
export type PiiKind = 'email' | 'ssn' | 'payment_card';

export interface Segment { text: string; redacted: boolean }

interface Hit { kind: PiiKind; start: number; end: number }

const ENTITY_ORDER: readonly PiiKind[] = ['email', 'ssn', 'payment_card'];

// JavaScript's \b and \d are ASCII-only; Python's are Unicode-aware, so both are spelled out.
const WORD = '[\\p{L}\\p{N}_]';
const BOUNDARY = `(?:(?<=${WORD})(?!${WORD})|(?<!${WORD})(?=${WORD}))`;
const EMAIL = new RegExp(`${BOUNDARY}[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\\.[A-Za-z]{2,}${BOUNDARY}`, 'gu');
const SSN = /(?<!\p{Nd})(\p{Nd}{3})([-. ])(\p{Nd}{2})\2(\p{Nd}{4})(?!\p{Nd})/gu;
const DIGIT_RUN = /(?<!\p{Nd})\p{Nd}(?:[ -]?\p{Nd})*(?!\p{Nd})/gu;
const CARD_MIN = 13;
const CARD_MAX = 19;

export function normalize(text: string): string {
  return text.normalize('NFKC').replace(/\p{Cf}/gu, '');
}

/** The value of any decimal digit: Unicode lays each script's digits out as a contiguous 0-9 block. */
function digitValue(digit: string): number {
  const code = digit.codePointAt(0) as number;
  let start = code;
  while (/\p{Nd}/u.test(String.fromCodePoint(start - 1))) start -= 1;
  return (code - start) % 10;
}

export function luhnValid(digits: string): boolean {
  if (!/^\p{Nd}+$/u.test(digits)) return false;
  const total = [...digits].reverse().reduce((sum, digit, index) => {
    const value = digitValue(digit) * (index % 2 === 1 ? 2 : 1);
    return sum + (value > 9 ? value - 9 : value);
  }, 0);
  return total % 10 === 0;
}

const ssnIssuable = (area: string, group: string, serial: string): boolean =>
  area >= '001' && area <= '899' && area !== '666' && group !== '00' && serial !== '0000';

/** Luhn-valid 13-19 digit numbers, written as whole groups (never a window that cuts a group in half). */
function cardHits(text: string): Hit[] {
  const hits: Hit[] = [];
  for (const run of text.matchAll(DIGIT_RUN)) {
    const groups = [...run[0].matchAll(/\p{Nd}+/gu)].map(m => ({
      digits: m[0], start: run.index + m.index, end: run.index + m.index + m[0].length,
    }));
    let i = 0;
    while (i < groups.length) {
      let found = -1;
      let digits = '';
      for (let j = i; j < groups.length; j += 1) {
        digits += groups[j].digits;
        const length = [...digits].length;
        if (length > CARD_MAX) break;
        if (length >= CARD_MIN && luhnValid(digits)) found = j;
      }
      if (found < 0) { i += 1; continue; }
      hits.push({ kind: 'payment_card', start: groups[i].start, end: groups[found].end });
      i = found + 1;
    }
  }
  return hits;
}

/** Hits in text that is already normalized, in the order they appear. */
function find(text: string): Hit[] {
  const emails: Hit[] = [...text.matchAll(EMAIL)].map(m => ({ kind: 'email', start: m.index, end: m.index + m[0].length }));
  const ssns: Hit[] = [...text.matchAll(SSN)]
    .filter(m => ssnIssuable(m[1], m[3], m[4]))
    .map(m => ({ kind: 'ssn', start: m.index, end: m.index + m[0].length }));
  return [...emails, ...ssns, ...cardHits(text)].sort((a, b) => a.start - b.start);
}

export function entities(text: string): PiiKind[] {
  const kinds = new Set(find(normalize(text)).map(hit => hit.kind));
  return ENTITY_ORDER.filter(kind => kinds.has(kind));
}

/** The text split around every hit. Text with no hit comes back exactly as it was. */
export function redactSegments(text: string): Segment[] {
  const normalized = normalize(text);
  const hits = find(normalized);
  if (hits.length === 0) return [{ text, redacted: false }];
  const segments: Segment[] = [];
  let cursor = 0;
  for (const hit of hits) {
    if (hit.start < cursor) continue; // overlapping hits: the earlier one already covered it
    segments.push({ text: normalized.slice(cursor, hit.start), redacted: false });
    segments.push({ text: normalized.slice(hit.start, hit.end), redacted: true });
    cursor = hit.end;
  }
  segments.push({ text: normalized.slice(cursor), redacted: false });
  return segments;
}
