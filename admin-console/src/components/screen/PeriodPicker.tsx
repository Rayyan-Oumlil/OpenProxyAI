import { PERIODS } from "./period";

export function PeriodPicker({ value, onChange }: { value: number; onChange: (days: number) => void }) {
  return (
    <select className="select-filter" aria-label="Time period" value={value} onChange={(event) => onChange(Number(event.target.value))}>
      {PERIODS.map((days) => (
        <option key={days} value={days}>
          Last {days} days
        </option>
      ))}
    </select>
  );
}
