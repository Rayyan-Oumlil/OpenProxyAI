import { afterEach, describe, expect, it, vi } from 'vitest';
import { OpenProxy } from '../src/index.js';

afterEach(() => vi.unstubAllEnvs());

describe('the gateway address', () => {
  it('is required, and the error says what to set', () => {
    vi.stubEnv('OPENPROXY_BASE_URL', '');
    expect(() => new OpenProxy({ apiKey: 'opai_test' })).toThrow('OPENPROXY_BASE_URL');
  });

  it('can come from the environment', () => {
    vi.stubEnv('OPENPROXY_BASE_URL', 'http://localhost:8000');
    expect(() => new OpenProxy({ apiKey: 'opai_test' })).not.toThrow();
  });
});
