export interface SilverStage {
  records: number;
}

/** How many records one press of "Generate synthetic data" adds. */
export const SYNTHETIC_BATCH = 50;

export const SILVER_STAGE: SilverStage = { records: 2310 };
