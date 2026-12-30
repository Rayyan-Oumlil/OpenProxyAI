import { describe, it, expect, beforeAll, afterAll, afterEach } from 'vitest';
import { setupServer } from 'msw/node';
import { http, HttpResponse } from 'msw';
import { OpenProxy } from '../src/index.js';

const BASE_URL = 'http://localhost:8000';
const server = setupServer();
const client = new OpenProxy({ apiKey: 'opai_test', baseUrl: BASE_URL });
const wav = new Uint8Array([...new TextEncoder().encode('RIFF\0\0\0\0WAVEdata')]);

beforeAll(() => server.listen());
afterEach(() => server.resetHandlers());
afterAll(() => server.close());

async function uploadedName(file: Blob | Uint8Array): Promise<string> {
  let name = '';
  server.use(http.post(`${BASE_URL}/v1/audio/transcriptions`, async ({ request }) => {
    name = ((await request.formData()).get('file') as File).name;
    return HttpResponse.json({ text: 'hi' });
  }));
  await client.audio.transcribe('openai/whisper-1', file);
  return name;
}

describe('audio uploads and errors', () => {
  it('names raw audio after its format', async () => {
    expect(await uploadedName(wav)).toBe('audio.wav');
    expect(await uploadedName(new Blob([wav]))).toBe('audio.wav');
  });

  it('keeps the name of a File', async () => {
    expect(await uploadedName(new File([wav], 'call.wav'))).toBe('call.wav');
  });

  it('puts structured error details in the message', async () => {
    server.use(http.get(`${BASE_URL}/v1/models`, () =>
      HttpResponse.json({ detail: [{ loc: ['body', 'x'], msg: 'Extra inputs are not permitted' }] }, { status: 422 })));
    await expect(client.models.list()).rejects.toThrow('Extra inputs are not permitted');
  });
});
