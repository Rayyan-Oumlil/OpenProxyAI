import { Bar, BarChart, CartesianGrid, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import type { DailyUsageTrend } from "../../api/types";
import { formatAxisCost, formatCompact, formatCost, formatDateShort, formatNumber } from "../../lib/utils";

interface DailyTrendChartProps {
  data: DailyUsageTrend[];
  metric: "requests" | "cost_usd";
  label: string;
}

const TICK = { fontSize: 11, fill: "var(--muted)", fontFamily: "Inter" };

/** One measure per day. Requests and cost have different scales, so each gets its own chart. */
export function DailyTrendChart({ data, metric, label }: DailyTrendChartProps) {
  const isCost = metric === "cost_usd";
  const format = isCost ? formatCost : formatNumber;
  const total = data.reduce((sum, day) => sum + day[metric], 0);
  const formatted = data.map((day) => ({ ...day, date: formatDateShort(day.date) }));

  return (
    <div role="img" aria-label={`${label}: ${format(total)} in total over ${data.length} days`}>
      <ResponsiveContainer width="100%" height={180}>
        <BarChart data={formatted} margin={{ top: 4, right: 4, bottom: 0, left: 0 }}>
          <CartesianGrid stroke="var(--line)" vertical={false} />
          <XAxis dataKey="date" tick={TICK} axisLine={false} tickLine={false} minTickGap={24} />
          <YAxis tick={TICK} axisLine={false} tickLine={false} width={48} allowDecimals={isCost} tickFormatter={isCost ? formatAxisCost : formatCompact} />
          <Tooltip
            cursor={{ fill: "color-mix(in srgb, var(--accent) 8%, transparent)" }}
            contentStyle={{ background: "var(--surface)", border: "1px solid var(--line)", borderRadius: 10, fontSize: 13 }}
            labelStyle={{ color: "var(--text)", fontWeight: 600 }}
            itemStyle={{ color: "var(--text)" }}
            formatter={(value) => [format(Number(value)), label]}
          />
          <Bar dataKey={metric} fill="var(--accent)" radius={[4, 4, 0, 0]} maxBarSize={24} isAnimationActive={false} />
        </BarChart>
      </ResponsiveContainer>
    </div>
  );
}
