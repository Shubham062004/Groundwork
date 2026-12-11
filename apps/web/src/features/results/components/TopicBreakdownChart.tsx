import { Bar, BarChart, CartesianGrid, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";

import type { TopicBreakdownItem } from "@/lib/api-types";

export function TopicBreakdownChart({ items }: { items: TopicBreakdownItem[] }) {
  const data = items.map((item) => ({
    name: item.topic_name.length > 18 ? `${item.topic_name.slice(0, 16)}…` : item.topic_name,
    fullName: item.topic_name,
    accuracyPct: Math.round(item.accuracy * 100),
    correct: item.correct_count,
    total: item.total_questions,
  }));

  return (
    <div className="h-64 w-full">
      <ResponsiveContainer width="100%" height="100%">
        <BarChart data={data} margin={{ top: 8, right: 16, left: 0, bottom: 8 }}>
          <CartesianGrid strokeDasharray="3 3" stroke="var(--color-border)" />
          <XAxis
            dataKey="name"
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
            formatter={(value: number) => [`${value}%`, "Accuracy"]}
          />
          <Bar dataKey="accuracyPct" fill="var(--color-primary)" radius={[6, 6, 0, 0]} />
        </BarChart>
      </ResponsiveContainer>
    </div>
  );
}

export default TopicBreakdownChart;
