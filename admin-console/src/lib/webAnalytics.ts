import { inject } from "@vercel/analytics";
import type { BeforeSendEvent } from "@vercel/analytics";

/**
 * Keeps the screen and nothing else. Invite and sign-in links carry one-time secrets in the query, and record ids
 * belong to the customer. Product homes (/p/<product>) are screens, so they stay whole.
 */
export function pageOnly(event: BeforeSendEvent): BeforeSendEvent {
  const { origin, pathname } = new URL(event.url);
  const [screen = "", ...rest] = pathname.split("/").filter(Boolean);
  const page = screen === "p" || rest.length === 0 ? pathname : `/${screen}/[id]`;
  return { ...event, url: `${origin}${page}` };
}

export function startWebAnalytics(): void {
  inject({ beforeSend: pageOnly });
}
