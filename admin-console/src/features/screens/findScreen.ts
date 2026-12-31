import { matchPath } from "react-router-dom";

import type { Params, ScreenDefinition } from "./define";
import { SCREEN_PATHS } from "./paths";
import { SCREENS } from "./screens";

export function findScreen(pathname: string): { definition: ScreenDefinition; params: Params } | null {
  for (const path of SCREEN_PATHS) {
    const match = matchPath(`/${path}`, pathname);
    if (match) return { definition: SCREENS[path], params: match.params };
  }
  return null;
}
