/** Parity with backend/app/services/pii_detection.py; the cases are ported from its tests. */
import { describe, expect, test } from 'vitest';
import { entities, luhnValid, normalize, redactSegments } from './piiDetect';

const redact = (text: string): string => redactSegments(text).map(s => (s.redacted ? '[REDACTED]' : s.text)).join('');

describe('entities', () => {
  test.each([
    ['my ssn 123-45-6789', ['ssn']],
    ['my ssn 123 45 6789', ['ssn']],
    ['my ssn 123.45.6789', ['ssn']],
    ['my ssn １２３-４５-６７８９', ['ssn']],
    ['my ssn 123-45-​6789', ['ssn']],
    ['my ssn 123­-45-6789', ['ssn']],
    ['card 4111 1111 1111 1111', ['payment_card']],
    ['card 4111-1111-1111-1111', ['payment_card']],
    ['card 4111111111111111', ['payment_card']],
    ['card 3782 822463 10005', ['payment_card']],
    ['card ４１１１ １１１１ １１１１ １１１１', ['payment_card']],
    ['write to jane@example.com', ['email']],
    ['write to jane＠example.com', ['email']],
    ['jane@example.com, 123-45-6789 and 4111111111111111', ['email', 'ssn', 'payment_card']],
  ])('finds PII in %j', (text, expected) => {
    expect(entities(text)).toEqual(expected);
  });

  test.each([
    'What is the capital of France?',
    'order number 1234 5678 9012 3456',
    'call 514-555-0199',
    'version 1.2.3 build 20241103',
    'ticket 000-12-3456',
    'ticket 666-12-3456',
    'ticket 923-12-3456',
    'ticket 123-00-6789',
    'ticket 123-45-0000',
    'write to jane [at] example [dot] com',
    'my ssn 123456789',
  ])('leaves %j alone', text => {
    expect(entities(text)).toEqual([]);
  });

  test('reports each kind once, in a fixed order', () => {
    expect(entities('123-45-6789 and 123-45-6789 and jane@example.com')).toEqual(['email', 'ssn']);
  });

  // Expected values were produced by running the Python detector.
  test.each([
    ['card ٤١١١١١١١١١١١١١١١', ['payment_card']],
    ['éjane@example.com', []],
    ['jané@example.com', []],
    ['j.ané@x.com', []],
    ['jane@example.comé', []],
    ['ssn ١٢٣-٤٥-٦٧٨٩', []],
    ['123-45-6789x', ['ssn']],
    ['ssn 123-٤٥-٦٧٨٩', ['ssn']],
    ['ssn 123-45-٦٧٨٩', ['ssn']],
  ])('matches Python on non-ASCII and boundary input %j', (text, expected) => {
    expect(entities(text)).toEqual(expected);
  });
});

test('a card must pass the Luhn check and have a plausible length', () => {
  expect(luhnValid('4111111111111111') && luhnValid('378282246310005')).toBe(true);
  expect(luhnValid('4111111111111112') || luhnValid('')).toBe(false);
  expect(entities('number 4111111111111')).toEqual([]);
  expect(entities('number 79927398713')).toEqual([]);
});

describe('redactSegments', () => {
  test('replaces what was detected and nothing else', () => {
    expect(redact('Write to jane@example.com about ticket 1234 5678 9012 3456, SSN 123 45 6789, card 4111 1111 1111 1111.'))
      .toBe('Write to [REDACTED] about ticket 1234 5678 9012 3456, SSN [REDACTED], card [REDACTED].');
  });

  test.each(['ssn 123.45.6789', 'ssn 123-45-​6789', 'mail jane＠example.com', 'card ４１１１ １１１１ １１１１ １１１１'])(
    'catches what detection catches in %j', text => {
      expect(entities(text).length).toBeGreaterThan(0);
      expect(redact(text)).toContain('[REDACTED]');
    });

  test('returns text without PII untouched', () => {
    const text = 'fullwidth Ｈｅｌｌｏ and a ligature ﬁne ​ zero-width';
    expect(redactSegments(text)).toEqual([{ text, redacted: false }]);
  });
});

test('normalization removes invisible characters and folds compatibility forms', () => {
  expect(normalize('１２３​-４５')).toBe('123-45');
  expect(normalize('a‮b﻿c')).toBe('abc');
});
