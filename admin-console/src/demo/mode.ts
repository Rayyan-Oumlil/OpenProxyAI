/**
 * The public demo: the real console, answered by made-up data inside the browser (see server.ts).
 * It lives in this tab only, so it can neither read nor replace a real session kept in localStorage.
 */
const DEMO_KEY = "openproxy_demo";
export const DEMO_PATH = "/demo";
export const DEMO_TOKEN = "demo";

export function isDemo(): boolean {
  return window.sessionStorage.getItem(DEMO_KEY) === "1";
}

/** Where the session's tokens live: this tab for the demo, the browser for a real sign-in. */
export function sessionStore(): Storage {
  return isDemo() ? window.sessionStorage : window.localStorage;
}

/** Opening /demo starts it. Called before the app renders, so every part of the console sees the same mode. */
export function startDemoFromAddress(accessKey: string): void {
  if (window.location.pathname !== DEMO_PATH) return;
  window.sessionStorage.setItem(DEMO_KEY, "1");
  window.sessionStorage.setItem(accessKey, DEMO_TOKEN);
  window.history.replaceState(null, "", "/");
}

export function endDemo(): void {
  window.sessionStorage.removeItem(DEMO_KEY);
}
