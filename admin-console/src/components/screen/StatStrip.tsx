import { Link } from "react-router-dom";

export interface Stat {
  label: string;
  value: string;
  note?: string;
  /** Makes the number a link to what it counts. */
  to?: string;
}

export function StatStrip({ stats, label = "Key figures" }: { stats: Stat[]; label?: string }) {
  return (
    <section className="stat-strip" aria-label={label}>
      {stats.map((stat) => (
        <article key={stat.label} className="stat">
          <span className="stat__label">{stat.label}</span>
          <strong className="stat__value">{stat.to ? <Link className="num-link" to={stat.to}>{stat.value}</Link> : stat.value}</strong>
          {stat.note ? <span className="stat__note">{stat.note}</span> : null}
        </article>
      ))}
    </section>
  );
}
