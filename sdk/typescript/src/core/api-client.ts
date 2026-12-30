import {
  AuthError,
  BudgetExceededError,
  OpenProxyError,
  PolicyViolationError,
  ProviderError,
  RateLimitError,
} from './errors.js';
import type { GatewayMeta } from '../types/chat.js';

export interface RequestOptions {
  /** An organization admin endpoint: sent with the login token when there is one. */
  admin?: boolean;
  method: string;
  path: string;
  body?: unknown;
  /** Multipart upload; the runtime sets the content type and boundary. */
  form?: FormData;
  /** Return the body as bytes instead of parsing JSON (audio, file content). */
  raw?: boolean;
  stream?: boolean;
}

const MAX_RETRIES = 3;
const BASE_DELAY_MS = 500;

function numberHeader(headers: Headers, name: string): number | undefined {
  const value = Number.parseFloat(headers.get(name) ?? '');
  return Number.isNaN(value) ? undefined : value;
}

function extractGatewayMeta(headers: Headers): GatewayMeta {
  return {
    requestId: headers.get('x-openproxyai-request-id') ?? undefined,
    costUsd: numberHeader(headers, 'x-openproxyai-cost-usd'),
    latencyMs: numberHeader(headers, 'x-openproxyai-latency-ms'),
    provider: headers.get('x-openproxyai-provider') ?? undefined,
    policyAction: headers.get('x-openproxyai-policy-action') ?? undefined,
  };
}

export async function parseError(response: Response): Promise<OpenProxyError> {
  let body: Record<string, unknown> = {};
  try {
    body = (await response.json()) as Record<string, unknown>;
  } catch {
    // ignore parse failure
  }

  const status = response.status;

  // 446 is a policy block. Older gateways answered 403 with error=policy_violation, so accept that too.
  const errorCode = body['error'] as string | undefined;
  if (status === 446 || (status === 403 && errorCode === 'policy_violation')) {
    const reason = (body['reason_code'] as string) ?? 'unknown';
    const rules = (body['triggered_rules'] as string[]) ?? [];
    return new PolicyViolationError(reason, rules, status, body['explanation'] as string | undefined);
  }

  if (status === 401 || status === 403) {
    return new AuthError((body['detail'] as string) ?? 'Unauthorized');
  }

  if (status === 429) {
    const errorCode = body['error'] as string | undefined;
    const limitType = (body['limit_type'] as string) ?? 'unknown';
    if (
      errorCode === 'budget_exceeded' ||
      limitType.includes('budget')
    ) {
      const budget = (body['daily_budget_usd'] as number) ?? 0;
      return new BudgetExceededError(budget);
    }
    const retryAfter = parseInt(response.headers.get('retry-after') ?? '60', 10);
    return new RateLimitError(limitType, retryAfter);
  }

  if (status === 502 || status === 504) {
    const provider = response.headers.get('x-openproxyai-provider') ?? 'unknown';
    return new ProviderError(status, provider);
  }

  const detail = body['detail'];
  return new OpenProxyError(
    typeof detail === 'string' ? detail : detail ? JSON.stringify(detail) : response.statusText,
    status,
  );
}

export class APIClient {
  private readonly baseUrl: string;
  private readonly apiKey: string;

  constructor(baseUrl: string, apiKey: string, private readonly accessToken?: string) {
    this.baseUrl = baseUrl.replace(/\/$/, '');
    this.apiKey = apiKey;
  }

  async request<T>(options: RequestOptions): Promise<{ data: T; gateway: GatewayMeta }> {
    const url = `${this.baseUrl}${options.path}`;
    const token = (options.admin && this.accessToken) || this.apiKey;
    const headers: Record<string, string> = { Authorization: `Bearer ${token}` };
    if (options.form === undefined) headers['Content-Type'] = 'application/json';
    const body =
      options.form ?? (options.body !== undefined ? JSON.stringify(options.body) : undefined);

    for (let attempt = 0; attempt < MAX_RETRIES; attempt++) {
      const response = await fetch(url, {
        method: options.method,
        headers,
        body,
      });

      if (response.ok) {
        const data = (options.raw
          ? new Uint8Array(await response.arrayBuffer())
          : await response.json()) as T;
        const gateway = extractGatewayMeta(response.headers);
        return { data, gateway };
      }

      const shouldRetry =
        attempt < MAX_RETRIES - 1 &&
        (response.status === 429 || response.status >= 500) &&
        response.status !== 403;

      if (!shouldRetry) {
        const error = await parseError(response);
        if (options.admin && !this.accessToken && error instanceof AuthError) {
          throw new AuthError(`${error.message}. This call needs a console login token: pass accessToken.`);
        }
        throw error;
      }

      const delay = BASE_DELAY_MS * Math.pow(2, attempt);
      await new Promise((resolve) => setTimeout(resolve, delay));
    }

    throw new OpenProxyError('Max retries exceeded', 500);
  }

  streamRequest(options: RequestOptions): Promise<Response> {
    const url = `${this.baseUrl}${options.path}`;
    const headers: Record<string, string> = {
      Authorization: `Bearer ${this.apiKey}`,
      'Content-Type': 'application/json',
    };

    return fetch(url, {
      method: options.method,
      headers,
      body: options.body !== undefined ? JSON.stringify(options.body) : undefined,
    });
  }
}
