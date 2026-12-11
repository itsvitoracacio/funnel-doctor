"use client";

import { CartesianGrid, Line, LineChart, XAxis, YAxis } from "recharts";
import { ChartContainer, ChartTooltip, type ChartConfig } from "@/components/ui/chart";

export type XmrPoint = { week: string; open: boolean; reported: number | null; corrected: number };
export type SeriesKey = "reported" | "corrected";
/** What the pointer is over: a series, or the limit lines. Everything else dims. */
export type Hot = SeriesKey | "limits" | null;
const SERIES: SeriesKey[] = ["reported", "corrected"];
const config = {
  reported: { label: "reported", color: "var(--series-reported)" },
  corrected: { label: "corrected", color: "var(--series-corrected)" },
} satisfies ChartConfig;

/** What each series means; shown on hover only (legend label and chart tooltip). */
export const MEANING = {
  reported: "The numbers the team's own weekly report gave for that week. A week only gets a reported number once it has ended.",
  corrected:
    "The same week, recounted from the source rows. It adds people who filled in the form but never became an MQL, and MQLs a seller worked on without ever moving the status.",
};

type Stats = { mean: number; ucl: number; lcl: number; out: Set<string>; run: Set<string> };

/** Natural process limits: mean ± 2.66 × average moving range, over the closed weeks. Signals: a point outside the limits; 8 in a row on one side of the mean. */
export function xmr(points: { week: string; v: number | null }[]): Stats | null {
  if (points.length < 2) return null;
  const xs = points.filter((p): p is { week: string; v: number } => p.v !== null);
  if (xs.length < 2) return null;
  const mean = xs.reduce((a, p) => a + p.v, 0) / xs.length;
  const mr = xs.slice(1).reduce((a, p, i) => a + Math.abs(p.v - xs[i].v), 0) / (xs.length - 1);
  const ucl = mean + 2.66 * mr;
  const lcl = mean - 2.66 * mr;
  const out = new Set(xs.filter((p) => p.v > ucl || p.v < lcl).map((p) => p.week));
  const run = new Set<string>();
  let start = 0;
  for (let i = 1; i <= xs.length; i++) {
    const side = (k: number) => Math.sign(xs[k].v - mean);
    if (i === xs.length || side(i) !== side(start) || side(i) === 0) {
      if (i - start >= 8 && side(start) !== 0) for (let k = start; k < i; k++) run.add(xs[k].week);
      start = i;
    }
  }
  return { mean, ucl, lcl, out, run };
}

type Row = Record<string, number | string | boolean | null>;

/** One process behavior chart: a line with a dot per week for each series, its center line and its two limits. Click a dot to drill in. */
export function XmrChart({
  points,
  unit = "",
  label,
  hot = null,
  onHot,
}: {
  points: XmrPoint[];
  unit?: string;
  label: string;
  hot?: Hot;
  onHot?: (h: Hot) => void;
}) {
  const seriesOp = (s: SeriesKey) => (hot === null || hot === s ? 1 : 0.15);
  const limitOp = (s: SeriesKey) => (hot === null ? 1 : hot === "limits" || hot === s ? 1 : 0.1);
  const enter = (h: Hot) => ({ onMouseEnter: () => onHot?.(h), onMouseLeave: () => onHot?.(null) });
  const closed = points.filter((p) => !p.open);
  const stats = Object.fromEntries(SERIES.map((s) => [s, xmr(closed.map((p) => ({ week: p.week, v: p[s] })))])) as Record<SeriesKey, Stats | null>;
  const data: Row[] = points.map((p) => {
    const r: Row = { week: p.week, open: p.open };
    for (const s of SERIES) {
      r[s] = p[s];
      const st = stats[s];
      r[`${s}_mean`] = st?.mean ?? null;
      r[`${s}_ucl`] = st?.ucl ?? null;
      r[`${s}_lcl`] = st?.lcl ?? null;
      r[`${s}_sig`] = st?.out.has(p.week) ? "out" : st?.run.has(p.week) ? "run" : null;
    }
    return r;
  });
  const dot = (s: SeriesKey) =>
    function Dot({ cx, cy, payload }: { cx?: number; cy?: number; payload?: Row }) {
      if (cx === undefined || cy === undefined || !payload || payload[s] === null) return <g />;
      const sig = payload[`${s}_sig`];
      const open = payload.open === true;
      return (
        <g opacity={seriesOp(s)} style={{ outline: "none" }}>
          {sig === "run" && <circle cx={cx} cy={cy} r={6} fill="none" stroke={`var(--series-${s})`} strokeWidth={1.5} />}
          {sig === "out" && <circle cx={cx} cy={cy} r={6.5} fill="var(--accent-red)" fillOpacity={0.25} stroke="var(--accent-red)" strokeWidth={1.5} />}
          <circle cx={cx} cy={cy} r={3} fill={open ? "var(--background)" : `var(--series-${s})`} stroke={`var(--series-${s})`} strokeWidth={1.5} />
        </g>
      );
    };
  return (
    <ChartContainer config={config} className="h-48 w-full" role="img" aria-label={label}>
      <LineChart data={data} margin={{ left: 0, right: 8, top: 8 }}>
        <CartesianGrid vertical={false} strokeOpacity={0.3} />
        <XAxis dataKey="week" tickFormatter={(w: string) => w.slice(5)} tickLine={false} axisLine={false} fontSize={10} interval="preserveStartEnd" minTickGap={18} />
        <YAxis tickLine={false} axisLine={false} width={34} fontSize={10} tickFormatter={(v: number) => `${Math.round(v * 10) / 10}${unit}`} />
        <ChartTooltip content={<Tip unit={unit} />} />
        {SERIES.map((s) => (
          <Line key={`${s}-m`} dataKey={`${s}_mean`} stroke={`var(--series-${s})`} strokeOpacity={limitOp(s)} strokeWidth={1} {...enter("limits")} dot={false} activeDot={false} isAnimationActive={false} legendType="none" tooltipType="none" />
        ))}
        {SERIES.flatMap((s) => [
          <Line key={`${s}-u`} dataKey={`${s}_ucl`} stroke={`var(--series-${s})`} strokeOpacity={0.7 * limitOp(s)} strokeDasharray="4 3" strokeWidth={1} {...enter("limits")} dot={false} activeDot={false} isAnimationActive={false} legendType="none" tooltipType="none" />,
          <Line key={`${s}-l`} dataKey={`${s}_lcl`} stroke={`var(--series-${s})`} strokeOpacity={0.7 * limitOp(s)} strokeDasharray="4 3" strokeWidth={1} {...enter("limits")} dot={false} activeDot={false} isAnimationActive={false} legendType="none" tooltipType="none" />,
        ])}
        {SERIES.map((s) => (
          <Line key={s} name={s} dataKey={s} stroke={`var(--series-${s})`} strokeOpacity={seriesOp(s)} strokeWidth={1.5} {...enter(s)} dot={dot(s)} activeDot={false} isAnimationActive={false} connectNulls={false} />
        ))}
      </LineChart>
    </ChartContainer>
  );
}

function Tip({ active, payload, unit }: { active?: boolean; payload?: { payload: Row }[]; unit: string }) {
  const r = payload?.[0]?.payload;
  if (!active || !r) return null;
  return (
    <div className="max-w-xs border bg-background px-2.5 py-1.5 text-xs shadow-md">
      <div className="mb-1 font-semibold">
        Week of {String(r.week)}
        {r.open === true && <span className="font-normal text-muted-foreground"> · window open</span>}
      </div>
      {SERIES.map((s) =>
        r[s] === null ? null : (
          <div key={s} className="mt-1">
            <div className="flex items-center gap-2">
            <span className="inline-block size-2" style={{ background: `var(--series-${s})` }} />
            <span className="text-muted-foreground">{s}</span>
            <span className="ml-auto pl-4 tabular-nums">
              {Math.round(Number(r[s]) * 10) / 10}
              {unit}
            </span>
            {r[`${s}_sig`] === "out" && <span className="text-accent-red">outside limits</span>}
            {r[`${s}_sig`] === "run" && <span className="text-muted-foreground">8+ on one side</span>}
            </div>
            <div className="mt-0.5 pl-4 text-[11px] leading-snug text-muted-foreground">{MEANING[s]}</div>
          </div>
        ),
      )}
    </div>
  );
}
