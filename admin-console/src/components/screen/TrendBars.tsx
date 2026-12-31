export interface Point {
  /** A short date or bucket name, shown under the chart and on hover. */
  label: string;
  value: number;
}

interface TrendBarsProps {
  name: string;
  points: Point[];
  format: (value: number) => string;
}

/** Bars with their values and dates readable: axis marks on screen, each value on hover and to a screen reader. */
export function TrendBars({ name, points, format }: TrendBarsProps) {
  const peak = Math.max(0, ...points.map((p) => p.value));
  if (points.length === 0 || peak === 0) return <p className="trace-note">Nothing to chart in this period.</p>;
  const middle = Math.floor((points.length - 1) / 2);
  const dates = [...new Set([0, middle, points.length - 1])].map((i) => points[i].label);

  return (
    <figure className="bars">
      <div className="bars__axis" aria-hidden="true">
        <span>{format(peak)}</span>
        <span>{format(peak / 2)}</span>
        <span>{format(0)}</span>
      </div>
      <ol className="bars__plot" aria-label={name}>
        {points.map((point) => (
          <li key={point.label} title={`${point.label}: ${format(point.value)}`}>
            <span className="bars__bar" style={{ height: `${(point.value / peak) * 100}%` }} />
            <span className="sr-only">
              {point.label}: {format(point.value)}
            </span>
          </li>
        ))}
      </ol>
      <p className="bars__dates" aria-hidden="true">
        {dates.map((date) => (
          <span key={date}>{date}</span>
        ))}
      </p>
    </figure>
  );
}
