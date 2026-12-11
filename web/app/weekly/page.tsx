"use client";

import { useState } from "react";
import { useApi, useClock } from "@/lib/hooks";
import type { S } from "@/lib/api";
import { fmtDt } from "@/lib/time";
import { H2, L, Load, Muted, State, Title } from "@/components/bits";
import { Button } from "@/components/ui/button";
import { XmrChart } from "@/components/xmr-chart";
import { Tooltip, TooltipContent, TooltipTrigger } from "@/components/ui/tooltip";

type Sel = { week: string; series: "reported" | "corrected"; metric: "created" | "worked" };

export default function Weekly() {
  const { asOf } = useClock();
  const rep = useApi<S["WeeklyReport"]>("/api/weekly", { as_of: asOf });
  const ver = useApi<S["WeeklyCheck"][]>("/api/weekly/verify", { as_of: asOf });
  const [sel, setSel] = useState<Sel | null>(null);
  const [allChecks, setAllChecks] = useState(false);

  return (
    <>
      <Title sub="Each dot is a week. Dashed lines are the natural process limits (mean ± 2.66 × the average week-to-week change); a dot outside them, or 8 in a row on one side of the solid center line, is a real change, not noise. Click a dot to see its MQLs.">weekly</Title>
      <Load q={rep} rows={6} empty="no weeks at this time" isEmpty={(d) => d.points.length === 0}>
        {(r) => {
          const pts = (metric: "created" | "worked" | "pct") =>
            r.points.map((p) => ({
              week: p.week_start,
              open: p.status === "window_open",
              reported: p.reported ? (metric === "pct" ? p.reported.worked_pct : p.reported[metric]) : null,
              corrected: metric === "pct" ? p.corrected.worked_pct : p.corrected[metric],
            }));
          const defs = r.definitions as Record<string, string>;
          const pick = (metric: "created" | "worked") => (week: string, series: "reported" | "corrected") => setSel({ week, series, metric });
          return (
            <>
              <div className="mt-6 flex flex-wrap items-center gap-x-5 gap-y-1 text-xs">
                {(["reported", "corrected"] as const).map((k) => (
                  <Tooltip key={k}>
                    <TooltipTrigger asChild>
                      <span className="inline-flex cursor-help items-center gap-1.5 underline decoration-dotted underline-offset-4">
                        <span className="inline-block size-2" style={{ background: `var(--series-${k})` }} />
                        {k}
                      </span>
                    </TooltipTrigger>
                    <TooltipContent className="max-w-sm whitespace-pre-wrap text-left">{defs[k]}</TooltipContent>
                  </Tooltip>
                ))}
                <span className="text-muted-foreground">○ hollow dot = week window still open (not in the limits)</span>
                <span className="text-accent-red">● red = outside limits</span>
                <span className="text-muted-foreground">◯ ring = 8 in a row on one side</span>
              </div>
              <H2>created per week</H2>
              <XmrChart points={pts("created")} label="created per week, reported vs corrected" onPick={pick("created")} />
              <H2>worked per week</H2>
              <XmrChart points={pts("worked")} label="worked per week, reported vs corrected" onPick={pick("worked")} />
              <H2>worked %</H2>
              <XmrChart points={pts("pct")} unit="%" label="worked percent per week, reported vs corrected" />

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
