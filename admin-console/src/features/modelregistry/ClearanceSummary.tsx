import type { ModelRegistryEntry } from "../../api/types";
import { StatStrip } from "../../components/screen/StatStrip";
import { DATA_CLASSES } from "../../lib/dataClasses";
import { formatNumber } from "../../lib/utils";

const rank = (value: string) => DATA_CLASSES.findIndex((c) => c.value === value);

/** How many enabled models may receive each kind of data: clearance for a class covers the ones below it. */
export function ClearanceSummary({ entries }: { entries: ModelRegistryEntry[] | undefined }) {
  if (!entries?.length) return null;
  const enabled = entries.filter((e) => e.enabled);
  const stats = DATA_CLASSES.map((dataClass, level) => ({
    label: dataClass.label,
    value: formatNumber(enabled.filter((e) => rank(e.max_data_class) >= level).length),
    note: "Models cleared",
  }));
  return (
    <>
      <StatStrip stats={stats} />
      {entries.every((e) => !e.trains_on_data) ? <p className="trace-note">No model here trains on your data.</p> : null}
    </>
  );
}
