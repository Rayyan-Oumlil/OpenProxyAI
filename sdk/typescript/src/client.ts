import { APIClient } from './core/api-client.js';
import { ChatResource } from './resources/chat/completions.js';
import { EmbeddingsResource } from './resources/embeddings.js';
import { APIKeysResource } from './resources/api-keys.js';
import {
  AudioResource,
  BatchesResource,
  FeedbackResource,
  FilesResource,
  ImagesResource,
  ModelsResource,
  RerankResource,
  ResponsesResource,
} from './resources/gateway.js';

export interface OpenProxyClientOptions {
  apiKey: string;
  /** A console login token, needed for `apiKeys`: the gateway's admin endpoints refuse API keys. */
  accessToken?: string;
  /** The address of your gateway. Without it, the OPENPROXY_BASE_URL environment variable is used. */
  baseUrl?: string;
}

/** There is no hosted gateway, so there is no default address: fail here rather than on the first request. */
function gatewayAddress(baseUrl: string | undefined): string {
  const address = baseUrl || globalThis.process?.env?.OPENPROXY_BASE_URL;
  if (!address) {
    throw new Error('No gateway address. OpenProxyAI runs in your own environment: pass baseUrl or set OPENPROXY_BASE_URL.');
  }
  return address;
}

export class OpenProxy {
  readonly chat: ChatResource;
  readonly embeddings: EmbeddingsResource;
  readonly apiKeys: APIKeysResource;
  readonly models: ModelsResource;
  readonly rerank: RerankResource;
  readonly images: ImagesResource;
  readonly audio: AudioResource;
  readonly responses: ResponsesResource;
  readonly feedback: FeedbackResource;
  readonly files: FilesResource;
  readonly batches: BatchesResource;

  private readonly _client: APIClient;

  constructor(options: OpenProxyClientOptions) {
    this._client = new APIClient(gatewayAddress(options.baseUrl), options.apiKey, options.accessToken);
    this.chat = new ChatResource(this._client);
    this.embeddings = new EmbeddingsResource(this._client);
    this.apiKeys = new APIKeysResource(this._client);
    this.models = new ModelsResource(this._client);
    this.rerank = new RerankResource(this._client);
    this.images = new ImagesResource(this._client);
    this.audio = new AudioResource(this._client);
    this.responses = new ResponsesResource(this._client);
    this.feedback = new FeedbackResource(this._client);
    this.files = new FilesResource(this._client);
    this.batches = new BatchesResource(this._client);
  }
}
