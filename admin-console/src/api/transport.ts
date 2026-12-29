import { isDemo } from "../demo/mode";

export const API_BASE_URL = (import.meta.env.VITE_API_BASE_URL ?? "http://localhost:8000").trim();

/** Every request to the gateway goes through here. In the demo nothing leaves the browser. */
export async function apiFetch(path: string, init: RequestInit = {}): Promise<Response> {
  if (isDemo()) return (await import("../demo/server")).answer(path, init);
  return fetch(`${API_BASE_URL}${path}`, init);
}
