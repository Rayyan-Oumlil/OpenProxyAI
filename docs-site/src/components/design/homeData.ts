// Copied from the design canvas.
export const STAGES: ReadonlyArray<readonly [string, string, string]> = [
  ['Auth', 'The API key is checked and matched to an organization and a team. A bad key stops here with 401, before any other work happens.', 'getting-started/authentication'],
  ['Rate limit', 'Request, token and dollar limits are checked together for the organization, the user and the team. Over any of them, the answer is 429.', 'core-concepts/rate-limiting-and-budgets'],
  ['Policy', 'Allowed models, blocked words, personal data and prompt injection, in that order. A blocked request gets 446 and never leaves your network.', 'core-concepts/policies-and-guardrails'],
  ['Cache', 'Three caches are checked in turn. When one has the answer, it comes back right away and no provider is called.', 'core-concepts/caching'],
  ['Route', 'The request goes to a healthy provider key. If that key fails or is rate-limited, the next one is tried.', 'core-concepts/provider-routing'],
  ['Log', 'The request, the decisions and the cost are written after the answer is sent, so logging never slows it down.', 'security/audit-logging'],
];
export const JOBS: ReadonlyArray<readonly [string, string, string]> = [
  ['Try it on my machine', 'One Docker command. No provider key needed.', 'getting-started/quickstart'],
  ['Connect my app', 'Python, TypeScript, LangChain or the OpenAI SDK.', 'integrations/openai-sdk-and-frameworks'],
  ['Stop private data from leaving', 'Choose what gets blocked and what gets logged.', 'core-concepts/policies-and-guardrails'],
  ['Put a limit on spending', 'Requests, tokens and dollars, for each team.', 'core-concepts/rate-limiting-and-budgets'],
  ['Turn on company sign-in', 'SSO and SCIM with your identity provider.', 'guides/sso-and-scim'],
  ['Run it in production', 'Docker Compose or Helm, with a checklist.', 'guides/deployment'],
];
