export const TOPICS = [
  ['all', 'All'],
  ['start', 'Getting started'],
  ['models', 'Models'],
  ['costs', 'Costs'],
  ['security', 'Security'],
  ['agents', 'Agents'],
  ['rules', 'Compliance'],
  ['compare', 'Comparisons'],
] as const;

export const topicName = (id: string): string => TOPICS.find(([key]) => key === id)?.[1] ?? 'Getting started';

/** "New here? Start with these": slug and the short label the card shows. */
export const START_HERE: ReadonlyArray<readonly [string, string]> = [
  ['why-every-company-needs-an-llm-gateway', 'Why you need a gateway'],
  ['self-hosted-llm-gateway-guide', 'How to choose one'],
  ['deploy-in-your-vpc-in-minutes', 'Install it in minutes'],
  ['your-first-week-with-openproxyai', 'Your first week'],
];

const DATE = new Intl.DateTimeFormat('en-US', {month: 'short', day: 'numeric', year: 'numeric', timeZone: 'UTC'});
export const formatDay = (iso: string): string => DATE.format(new Date(iso));
