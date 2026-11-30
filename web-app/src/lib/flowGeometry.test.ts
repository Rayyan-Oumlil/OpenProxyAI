import { expect, test } from 'vitest';
import { wirePath } from './flowGeometry';

test('draws each wire in the diagram viewBox', () => {
  expect(wirePath('apps')).toBe('M8 50 L50 50');
  expect(wirePath('people')).toBe('M8 14 C32 14 30 50 50 50');
});

test('scales the same wire to pixels so motion follows the drawing', () => {
  expect(wirePath('apps', 200, 100)).toBe('M16 50 L100 50');
  expect(wirePath('else', 200, 200)).toBe('M100 100 C140 100 136 172 184 172');
});
