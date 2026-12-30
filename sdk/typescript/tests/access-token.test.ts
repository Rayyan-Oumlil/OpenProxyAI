import { describe, it, expect, beforeAll, afterAll, afterEach } from 'vitest';
import { setupServer } from 'msw/node';
import { http, HttpResponse } from 'msw';
import { OpenProxy } from '../src/index.js';

const BASE_URL = 'http://localhost:8000';
const server = setupServer();

beforeAll(() => server.listen());
afterEach(() => server.resetHandlers());
afterAll(() => server.close());

describe('access token', () => {
  it('is used for admin calls only', async () => {
    const seen: string[] = [];
    const record = ({ request }: { request: Request }) => {
      seen.push(request.headers.get('authorization') ?? '');
      return HttpResponse.json([]);
    };
    server.use(http.get(`${BASE_URL}/api/v1/api-keys`, record), http.get(`${BASE_URL}/v1/models`, record));
    const client = new OpenProxy({ apiKey: 'opai_k', accessToken: 'jwt', baseUrl: BASE_URL });

    await client.apiKeys.list();
    await client.models.list();

    expect(seen).toEqual(['Bearer jwt', 'Bearer opai_k']);
  });

  it('says a login token is needed when an admin call is refused', async () => {
    server.use(http.get(`${BASE_URL}/api/v1/api-keys`, () => HttpResponse.json({ detail: 'Invalid token' }, { status: 401 })));

    await expect(new OpenProxy({ apiKey: 'opai_k', baseUrl: BASE_URL }).apiKeys.list()).rejects.toThrow('accessToken');
  });
});
