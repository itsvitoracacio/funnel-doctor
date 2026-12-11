"use client";

import { useState } from "react";
import { Bar, CartesianGrid, Cell, ComposedChart, Line, XAxis, YAxis } from "recharts";
import { useApi, useClock } from "@/lib/hooks";
import type { S } from "@/lib/api";
import { SIM_END, addDays } from "@/lib/time";
import { Load } from "@/components/bits";
import { ChartContainer, ChartTooltip, type ChartConfig } from "@/components/ui/chart";

const config = {
  healthy: { label: "healthy", color: "var(--verdict-ok)" },
  in_progress: { label: "within window", color: "var(--verdict-wip)" },
  failed: { label: "failed", color: "var(--accent-red)" },
} satisfies ChartConfig;

type Row = S["DailyActivity"] & { mark: number | null };

function Marker({ cx, cy, payload }: { cx?: number; cy?: number; payload?: Row }) {
  if (cx === undefined || cy === undefined || !payload || payload.mark === null) return <g />;
  return <path d={`M${cx - 3} ${cy - 3}h6l-3 5z`} className="fill-foreground/60" />;
}

function Tip({ active, payload }: { active?: boolean; payload?: { payload: Row }[] }) {
  const r = payload?.[0]?.payload;
  if (!active || !r) return null;
  const total = r.healthy + r.in_progress + r.failed;
  return (
    <div className="rounded-md border bg-background px-2.5 py-1.5 text-xs shadow-md">
      <div className="mb-1 font-semibold">{r.day}</div>
      {total === 0 ? (
        <div className="text-muted-foreground">no inputs</div>
      ) : (
        (["healthy", "in_progress", "failed"] as const).map((k) => (
          <div key={k} className="flex items-center gap-2">
            <span className="inline-block size-2 rounded-[2px]" style={{ background: config[k].color }} />
            <span className="text-muted-foreground">{config[k].label}</span>
            <span className="ml-auto pl-4 tabular-nums">{r[k]}</span>
          </div>
        ))
      )}
      {r.incidents_opened > 0 && <div className="mt-1">▾ {r.incidents_opened} incident{r.incidents_opened > 1 ? "s" : ""} opened</div>}
      {r.alerts_sent > 0 && <div>▾ {r.alerts_sent} alert{r.alerts_sent > 1 ? "s" : ""} sent</div>}
      <div className="mt-1 text-muted-foreground">click to filter the table</div>
    </div>
  );
}

const WINDOW_DAYS = 60;
const KEYS = ["healthy", "in_progress", "failed"] as const;

/** Drawn on a clipped column: a white slash across it and the true total above. */
function Break({ cx, cy, payload }: { cx?: number; cy?: number; payload?: Row & { clip: number | null } }) {
  if (cx === undefined || cy === undefined || !payload || payload.clip === null) return <g />;
  return (
    <g>
      <path d={`M${cx - 7} ${cy + 7}L${cx + 7} ${cy + 1}L${cx + 7} ${cy + 5}L${cx - 7} ${cy + 11}Z`} fill="#ffffff" />
      <text x={cx} y={cy - 4} textAnchor="middle" fontSize={10} fontWeight={600} fill="#171717">
        {payload.healthy + payload.in_progress + payload.failed}
      </text>
    </g>
  );
}

/** The last 60 days up to the as-of day, stacked by verdict. Click a column to filter to that day; click again to clear. */
export function ActivityChart({ day, onDay }: { day: string; onDay: (d: string | null) => void }) {
  const { asOf, day: asOfDay } = useClock();
  const q = useApi<S["ActivitySeries"]>("/api/events/activity", { as_of: asOf });
  const [hot, setHot] = useState<(typeof KEYS)[number] | null>(null);
  return (
    <Load q={q} rows={5} empty="no activity" isEmpty={(d) => d.days.length === 0}>
      {(s) => {
        const end = s.days.some((d) => d.day === asOfDay) ? asOfDay : (s.days[s.days.length - 1]?.day ?? SIM_END);
        const from = addDays(end, -(WINDOW_DAYS - 1));
        const win = s.days.filter((d) => d.day >= from && d.day <= end);
        const totals = win.map((d) => d.healthy + d.in_progress + d.failed).sort((a, b) => a - b);
        const typical = totals[Math.max(0, Math.floor(totals.length * 0.9) - 1)] ?? 0;
        const cap = Math.max(10, Math.ceil(typical * 1.25));
        const data = win.map((d) => {
          const total = d.healthy + d.in_progress + d.failed;
          // A clipped column is drawn at the cap, its segments scaled to fit; the tooltip and the label keep the true numbers.
          const f = total > cap ? cap / total : 1;
          return {
            ...d,
            v_healthy: d.healthy * f,
            v_in_progress: d.in_progress * f,
            v_failed: d.failed * f,
            mark: d.incidents_opened > 0 || d.alerts_sent > 0 ? 0.94 : null,
            clip: total > cap ? cap : null,
          };
        });
        const select = (d: string | undefined) => d && onDay(d === day ? null : d);
        return (
          <div>
            <div className="mb-1 flex justify-end text-xs text-muted-foreground">last {WINDOW_DAYS} days</div>
            <ChartContainer config={config} className="h-40 w-full" role="img" aria-label="daily inputs by verdict">
              <ComposedChart data={data} margin={{ left: 0, right: 0, top: 14 }} barCategoryGap="12%" onClick={(st) => select(st?.activeLabel as string | undefined)}>
                <CartesianGrid vertical={false} strokeOpacity={0.4} />
                <XAxis dataKey="day" tickFormatter={(d: string) => d.slice(5)} tickLine={false} axisLine={false} fontSize={10} interval="preserveStartEnd" minTickGap={28} />
                <YAxis tickLine={false} axisLine={false} width={28} fontSize={10} domain={[0, Math.ceil(cap * 1.15)]} ticks={[0, Math.round(cap / 2), cap]} allowDataOverflow />
                <YAxis yAxisId="m" hide domain={[0, 1]} />
                <ChartTooltip cursor={{ fill: "var(--muted)", fillOpacity: 0.6 }} content={<Tip />} />
                {KEYS.map((k) => (
                  <Bar key={k} dataKey={`v_${k}`} stackId="v" fill={`var(--color-${k})`} cursor="pointer" isAnimationActive={false}>
                    {data.map((d) => (
                      <Cell key={d.day} fillOpacity={(hot ? (hot === k ? 1 : 0.12) : 0.5) * (day && d.day !== day ? 0.4 : 1)} />
                    ))}
                  </Bar>
                ))}
                <Line dataKey="clip" stroke="none" dot={<Break />} activeDot={false} isAnimationActive={false} legendType="none" tooltipType="none" />
                <Line yAxisId="m" dataKey="mark" stroke="none" dot={<Marker />} activeDot={false} isAnimationActive={false} legendType="none" tooltipType="none" />
              </ComposedChart>
            </ChartContainer>
            <div className="mt-4 flex flex-wrap gap-x-4 gap-y-1 text-xs text-muted-foreground">
              {KEYS.map((k) => (
                <span key={k} className="flex cursor-default items-center gap-1.5" onMouseEnter={() => setHot(k)} onMouseLeave={() => setHot(null)}>
                  <span className="inline-block size-2 rounded-[2px]" style={{ background: config[k].color }} />
                  {config[k].label}
                </span>
              ))}
              <span>▾ incident opened or alerts sent</span>
              <span>/ column cut off at the top; its true total is printed above it</span>
            </div>
          </div>
        );
      }}
    </Load>
  );
}
