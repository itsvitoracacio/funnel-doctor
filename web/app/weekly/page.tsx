"use client";

import { useState } from "react";
import { Bar, BarChart, CartesianGrid, Cell, Line, LineChart, XAxis, YAxis } from "recharts";
import { useApi, useClock } from "@/lib/hooks";
import type { S } from "@/lib/api";
import { fmtDt } from "@/lib/time";
import { H2, L, Load, Muted, State, Title } from "@/components/bits";
import { Button } from "@/components/ui/button";
import { ChartContainer, ChartTooltip, ChartTooltipContent, type ChartConfig } from "@/components/ui/chart";

const config = {
  reported: { label: "reported", color: "var(--color-muted-foreground)" },
  corrected: { label: "corrected", color: "var(--color-foreground)" },
} satisfies ChartConfig;

type Sel = { week: string; series: "reported" | "corrected"; metric: "created" | "worked" };

export default function Weekly() {
  const { asOf } = useClock();
  const rep = useApi<S["WeeklyReport"]>("/api/weekly", { as_of: asOf });
  const ver = useApi<S["WeeklyCheck"][]>("/api/weekly/verify", { as_of: asOf });
  const [sel, setSel] = useState<Sel | null>(null);
  const [allChecks, setAllChecks] = useState(false);

  return (
    <>
      <Title sub="reported is the team's report; corrected adds what it misses. click a bar to see the MQLs behind it">weekly</Title>
      <Load q={rep} rows={6} empty="no weeks at this time" isEmpty={(d) => d.points.length === 0}>
        {(r) => {
          const data = r.points.map((p) => ({
            week: p.week_start,
            open: p.status === "window_open",
            reported_created: p.reported?.created ?? null,
            corrected_created: p.corrected.created,
            reported_worked: p.reported?.worked ?? null,
            corrected_worked: p.corrected.worked,
            reported_pct: p.reported?.worked_pct ?? null,
            corrected_pct: p.corrected.worked_pct,
          }));
          const tick = (w: string) => w.slice(5) + (data.find((d) => d.week === w)?.open ? "…" : "");
          const bars = (metric: "created" | "worked") =>
            (["reported", "corrected"] as const).map((series) => (
              <Bar
                key={series}
                dataKey={`${series}_${metric}`}
                name={series}
                fill={`var(--color-${series})`}
                radius={0}
                cursor="pointer"
                isAnimationActive={false}
                onClick={(d) => setSel({ week: (d as unknown as { week: string }).week, series, metric })}
              >
                {data.map((d) => (
                  <Cell key={d.week} fillOpacity={d.open ? 0.35 : 1} />
                ))}
              </Bar>
            ));
          const axes = (
            <>
              <CartesianGrid vertical={false} strokeOpacity={0.4} />
              <XAxis dataKey="week" tickFormatter={tick} tickLine={false} axisLine={false} fontSize={10} interval="preserveStartEnd" minTickGap={18} />
              <YAxis tickLine={false} axisLine={false} width={28} fontSize={10} />
              <ChartTooltip content={<ChartTooltipContent />} />
            </>
          );
          return (
            <>
              <div className="mt-6 flex gap-4 text-xs">
                <span><span className="text-muted-foreground">■</span> reported</span>
                <span><span>■</span> corrected</span>
                <span className="text-muted-foreground">… = week window still open, bars lighter</span>
              </div>
              <H2>created per week</H2>
              <ChartContainer config={config} className="h-44 w-full" role="img" aria-label="created per week, reported vs corrected">
                <BarChart data={data} margin={{ left: 0, right: 0 }}>
                  {axes}
                  {bars("created")}
                </BarChart>
              </ChartContainer>
              <H2>worked per week</H2>
              <ChartContainer config={config} className="h-44 w-full" role="img" aria-label="worked per week, reported vs corrected">
                <BarChart data={data} margin={{ left: 0, right: 0 }}>
                  {axes}
                  {bars("worked")}
                </BarChart>
              </ChartContainer>
              <H2>worked %</H2>
              <ChartContainer config={config} className="h-36 w-full" role="img" aria-label="worked percent per week, reported vs corrected">
                <LineChart data={data} margin={{ left: 0, right: 8 }}>
                  {axes}
                  <Line name="reported" dataKey="reported_pct" stroke="var(--color-reported)" dot={false} strokeWidth={1.5} isAnimationActive={false} connectNulls={false} />
                  <Line name="corrected" dataKey="corrected_pct" stroke="var(--color-corrected)" dot={false} strokeWidth={1.5} isAnimationActive={false} />
                </LineChart>
              </ChartContainer>

              {sel && (
                <Drill
                  sel={sel}
                  asOf={asOf}
                  extra={(() => {
                    const p = r.points.find((x) => x.week_start === sel.week);
                    return p ? p.corrected[sel.metric] - p.recomputed[sel.metric] : 0;
                  })()}
                  onClose={() => setSel(null)}
                />
              )}

              <H2>definitions</H2>
              <dl className="space-y-3 text-xs">
                {Object.entries(r.definitions).map(([k, v]) => (
                  <div key={k}>
                    <dt className="font-semibold">{k}</dt>
                    <dd>
                      <pre className="whitespace-pre-wrap break-words text-muted-foreground">{v}</pre>
                    </dd>
                  </div>
                ))}
              </dl>
            </>
          );
        }}
      </Load>

      <H2
        right={
          <Button variant="ghost" size="xs" onClick={() => setAllChecks((a) => !a)}>
            {allChecks ? "show diffs only" : "show all weeks"}
          </Button>
        }
      >
        verification: reported vs recomputed
      </H2>
      <Load q={ver} rows={4}>
        {(rows) => {
          const bad = rows.filter((c) => !c.ok);
          const list = allChecks ? rows : bad;
          return (
            <>
              <div className="mb-2">
                {bad.length === 0 ? <State v="ok" /> : <State v="failed" />}{" "}
                {bad.length === 0 ? `0 diffs in ${rows.length} checks` : `${bad.length} diffs in ${rows.length} checks`}
              </div>
              {list.length === 0 ? (
                <div className="text-muted-foreground">– nothing to show</div>
              ) : (
                <div className="overflow-x-auto">
                  <table className="w-full min-w-[480px] text-left text-xs">
                    <thead className="text-muted-foreground">
                      <tr>
                        {["week", "metric", "reported", "recomputed", "diff", "", "note"].map((h, i) => (
                          <th key={i} className="py-1 pr-4 font-normal">
                            {h}
                          </th>
                        ))}
                      </tr>
                    </thead>
                    <tbody>
                      {list.map((c, i) => (
                        <tr key={i}>
                          <td className="py-0.5 pr-4">{c.week_start}</td>
                          <td className="pr-4">{c.metric}</td>
                          <td className="pr-4">{c.reported}</td>
                          <td className="pr-4">{c.recomputed}</td>
                          <td className={`pr-4 ${c.diff ? "font-bold" : ""}`}>{c.diff}</td>
                          <td className="pr-4">
                            <State v={c.ok ? "ok" : "failed"} glyphOnly />
                          </td>
                          <td className="text-muted-foreground">{c.note}</td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              )}
            </>
          );
        }}
      </Load>
    </>
  );
}

function Drill({ sel, asOf, extra, onClose }: { sel: Sel; asOf: string | undefined; extra: number; onClose: () => void }) {
  const q = useApi<S["MqlRow"][]>(`/api/weekly/${sel.week}/mqls`, { series: sel.metric, as_of: asOf });
  return (
    <section aria-label="mqls behind the bar">
      <H2 right={<Button variant="ghost" size="xs" onClick={onClose}>close ✕</Button>}>
        MQLs behind week {sel.week} · {sel.metric}
      </H2>
      {extra > 0 && (
        <div className="mb-2 text-xs">
          + {extra} {sel.metric === "created" ? "submissions that never became an MQL" : "MQLs with seller activity but no status change"}
          <span className="text-muted-foreground"> (in the corrected bar, no MQL row to list)</span>
        </div>
      )}
      <Load q={q} rows={4} empty="no MQLs in this week" isEmpty={(d) => d.length === 0}>
        {(rows) => {
          const shown = rows;
          return (
            <>
              <div className="mb-1 text-xs text-muted-foreground">
                {shown.length} MQLs {sel.metric}, as recomputed from the source rows
              </div>
              <div className="max-h-80 overflow-auto">
                <table className="w-full min-w-[560px] text-left text-xs">
                  <thead className="sticky top-0 bg-background text-muted-foreground">
                    <tr>
                      {["mql", "created", "contact", "form", "prio", "window ends", "worked"].map((h) => (
                        <th key={h} className="py-1 pr-4 font-normal">
                          {h}
                        </th>
                      ))}
                    </tr>
                  </thead>
                  <tbody>
                    {shown.map((m) => (
                      <tr key={m.mql_id}>
                        <td className="py-0.5 pr-4 font-semibold">
                          <L href={`/events/${encodeURIComponent(m.mql_id)}`}>{m.mql_id}</L>
                        </td>
                        <td className="whitespace-nowrap pr-4 text-muted-foreground">{fmtDt(m.mql_timestamp)}</td>
                        <td className="pr-4">{m.contact_id}</td>
                        <td className="pr-4">{m.form_id ?? <Muted>–</Muted>}</td>
                        <td className="pr-4">{m.priority}</td>
                        <td className="whitespace-nowrap pr-4 text-muted-foreground">{fmtDt(m.window_end)}</td>
                        <td className="whitespace-nowrap">{m.worked ? <State v="ok" glyphOnly /> : <State v="pending" glyphOnly />} {m.worked_at ? fmtDt(m.worked_at) : ""}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </>
          );
        }}
      </Load>
    </section>
  );
}
