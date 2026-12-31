/** "3 Dec" from an ISO day, in UTC so the label never slips to the day before. */
export function shortDay(iso: string): string {
  return new Date(`${iso.slice(0, 10)}T00:00:00Z`).toLocaleDateString("en-GB", { day: "numeric", month: "short", timeZone: "UTC" });
}

/** The first day of a period ending today, so an address (and its cache) stays the same all day. */
export function periodStart(days: number): string {
  return new Date(Date.now() - days * 86_400_000).toISOString().slice(0, 10);
}
