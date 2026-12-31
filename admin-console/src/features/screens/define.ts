import { useSample, type Update } from "../../sample-data/useSample";
import type { ScreenSpec } from "./types";

export type Params = Readonly<Record<string, string | undefined>>;

export interface ScreenDefinition {
  useSpec: (params: Params) => ScreenSpec;
}

/** A screen over data that has no endpoint yet. Screens sharing a key see each other's changes. */
export function defineScreen<T>(key: string, initial: T, build: (data: T, update: Update<T>, params: Params) => ScreenSpec): ScreenDefinition {
  return {
    useSpec: (params) => {
      const [data, update] = useSample(key, initial);
      return build(data, update, params);
    },
  };
}
