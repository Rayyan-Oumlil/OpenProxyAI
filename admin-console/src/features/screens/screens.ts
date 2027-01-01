import type { ScreenDefinition } from "./define";
import type { SCREEN_PATHS } from "./paths";
import { investigate } from "./views/assurance";
import { employeeView } from "./views/dlp";
import { userContext } from "./views/intelligence";

/** One definition per route: the type fails the build when a route has no screen. */
export const SCREENS: Record<(typeof SCREEN_PATHS)[number], ScreenDefinition> = {
  "employee-view": employeeView,
  "user-context": userContext,
  investigate,
};
