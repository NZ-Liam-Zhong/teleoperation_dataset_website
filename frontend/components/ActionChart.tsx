"use client";

import { CartesianGrid, Legend, Line, LineChart, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";

const COLORS = ["#60a5fa", "#f472b6", "#34d399", "#fbbf24", "#a78bfa", "#f87171", "#22d3ee", "#facc15"];

export function ActionChart({ columns, rows }: { columns: string[]; rows: Record<string, number>[] }) {
  const seriesKeys = columns.filter((c) => c.startsWith("action_"));

  if (rows.length === 0 || seriesKeys.length === 0) {
    return <div className="flex h-64 items-center justify-center text-sm text-neutral-500">暂无动作数据</div>;
  }

  return (
    <ResponsiveContainer width="100%" height={280}>
      <LineChart data={rows} margin={{ top: 8, right: 16, bottom: 8, left: 0 }}>
        <CartesianGrid strokeDasharray="3 3" stroke="#262626" />
        <XAxis dataKey="frame_idx" stroke="#737373" fontSize={12} />
        <YAxis stroke="#737373" fontSize={12} />
        <Tooltip contentStyle={{ background: "#171717", border: "1px solid #404040", fontSize: 12 }} />
        <Legend wrapperStyle={{ fontSize: 12 }} />
        {seriesKeys.map((key, i) => (
          <Line key={key} type="monotone" dataKey={key} stroke={COLORS[i % COLORS.length]} dot={false} strokeWidth={1.5} />
        ))}
      </LineChart>
    </ResponsiveContainer>
  );
}
