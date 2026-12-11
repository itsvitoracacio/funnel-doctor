"use client";

import { Bar, CartesianGrid, Cell, ComposedChart, Line, ReferenceArea, XAxis, YAxis } from "recharts";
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

/** Daily inputs over the whole window, stacked by verdict. Click a column to filter to that day; click again to clear. */
export function ActivityChart({ day, onDay }: { day: string; onDay: (d: string | null) => void }) {
  const { asOf, day: asOfDay } = useClock();
  const q = useApi<S["ActivitySeries"]>("/api/events/activity", { as_of: asOf });
  return (
    <Load q={q} rows={5} empty="no activity" isEmpty={(d) => d.days.length === 0}>
      {(s) => {
        const data: Row[] = s.days.map((d) => ({ ...d, mark: d.incidents_opened > 0 || d.alerts_sent > 0 ? 0.94 : null }));
        const last = data[data.length - 1]?.day ?? SIM_END;
        const select = (d: string | undefined) => d && onDay(d === day ? null : d);
        return (
          <div>
            <div className="mb-1 flex flex-wrap gap-x-4 gap-y-1 text-xs text-muted-foreground">
              {(["healthy", "in_progress", "failed"] as const).map((k) => (
                <span key={k} className="flex items-center gap-1.5">
                  <span className="inline-block size-2 rounded-[2px]" style={{ background: config[k].color }} />
                  {config[k].label}
                </span>
              ))}
              <span>▾ incident opened or alerts sent</span>
              {asOfDay < last && <span>grey = after as-of</span>}
            </div>
            <ChartContainer config={config} className="h-40 w-full" role="img" aria-label="daily inputs by verdict">
              <ComposedChart data={data} margin={{ left: 0, right: 0, top: 4 }} barCategoryGap="12%" onClick={(st) => select(st?.activeLabel as string | undefined)}>
                <CartesianGrid vertical={false} strokeOpacity={0.4} />
                <XAxis dataKey="day" tickFormatter={(d: string) => d.slice(5)} tickLine={false} axisLine={false} fontSize={10} interval="preserveStartEnd" minTickGap={28} />
                <YAxis tickLine={false} axisLine={false} width={28} fontSize={10} />
                <YAxis yAxisId="m" hide domain={[0, 1]} />
                {asOfDay < last && <ReferenceArea x1={addDays(asOfDay, 1)} x2={last} fill="var(--muted)" fillOpacity={0.7} ifOverflow="visible" />}
                <ChartTooltip cursor={{ fill: "var(--muted)", fillOpacity: 0.6 }} content={<Tip />} />
                {(["healthy", "in_progress", "failed"] as const).map((k) => (
                  <Bar key={k} dataKey={k} stackId="v" fill={`var(--color-${k})`} cursor="pointer" isAnimationActive={false}>
                    {data.map((d) => (
                      <Cell key={d.day} fillOpacity={day && d.day !== day ? 0.3 : 1} />
                    ))}
                  </Bar>
                ))}
                <Line yAxisId="m" dataKey="mark" stroke="none" dot={<Marker />} activeDot={false} isAnimationActive={false} legendType="none" tooltipType="none" />
              </ComposedChart>
            </ChartContainer>
          </div>
        );
      }}
    </Load>
  );
}
