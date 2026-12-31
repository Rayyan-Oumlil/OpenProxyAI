import { isDemo } from "./demo/mode";

/** Made-up data is for development and the public demo only: a production console shows nothing it did not get from the gateway. */
export const showSamples = (): boolean => import.meta.env.DEV || isDemo();
