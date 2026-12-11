import {
  CartesianGrid,
  Line,
  LineChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";

import type { AttemptTrendPoint } from "@/lib/api-types";
import { formatRelativeDate } from "@/lib/formatters";

export function ScoreTrendChart({ points }: { points: AttemptTrendPoint[] }) {
  const data = points.map((p) => ({
    label: formatRelativeDate(p.submitted_at),
    title: p.exam_title,
    percentage: Math.round(p.percentage),
  }));

  return (
    <div className="h-64 w-full">
      <ResponsiveContainer width="100%" height="100%">
        <LineChart data={data} margin={{ top: 8, right: 16, left: 0, bottom: 8 }}>
          <CartesianGrid strokeDasharray="3 3" stroke="var(--color-border)" />
          <XAxis
            dataKey="label"
            tick={{ fontSize: 12, fill: "var(--color-text-muted)" }}
            axisLine={{ stroke: "var(--color-border)" }}
          />
          <YAxis
            domain={[0, 100]}
            unit="%"
            tick={{ fontSize: 12, fill: "var(--color-text-muted)" }}
            axisLine={{ stroke: "var(--color-border)" }}
          />
          <Tooltip
            contentStyle={{
              backgroundColor: "var(--color-surface-elevated)",
              borderColor: "var(--color-border)",
              borderRadius: "8px",
              color: "var(--color-text)",
              fontSize: "12px",
            }}
            formatter={(value: number) => [`${value}%`, "Score"]}
          />
          <Line
            type="monotone"
            dataKey="percentage"
            stroke="var(--color-primary)"
            strokeWidth={2.5}
            dot={{ r: 4, fill: "var(--color-primary)" }}
            activeDot={{ r: 6 }}
          />
        </LineChart>
      </ResponsiveContainer>
    </div>
  );
}

export default ScoreTrendChart;
