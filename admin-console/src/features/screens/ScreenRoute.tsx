import { useLocation } from "react-router-dom";

import { BlockScreen } from "./BlockScreen";
import type { Params, ScreenDefinition } from "./define";
import { findScreen } from "./findScreen";

function Screen({ definition, params }: { definition: ScreenDefinition; params: Params }) {
  return <BlockScreen spec={definition.useSpec(params)} />;
}

export function ScreenRoute() {
  const { pathname } = useLocation();
  const found = findScreen(pathname);
  // Keyed by path, so each screen keeps its own hooks.
  return found ? <Screen key={pathname} {...found} /> : null;
}
