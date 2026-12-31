export interface Retention {
  request_log_days: number;
  stored_prompt_days: number;
  idle_conversation_days: number;
}

/** Mirrors the server: all three expire after the plan's audit retention (`PLAN_FEATURES`). No endpoint returns it yet. */
const PLAN_DAYS: Record<string, number> = { community: 7, team: 30, business: 90, enterprise: 365, metered: 90 };

export const retentionFor = (plan: string): Retention => {
  const days = PLAN_DAYS[plan.toLowerCase()] ?? PLAN_DAYS.community;
  return { request_log_days: days, stored_prompt_days: days, idle_conversation_days: days };
};
