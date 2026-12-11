"use client";

import { useState } from "react";
import { useApi, useClock } from "@/lib/hooks";
import type { S } from "@/lib/api";
import { H2, Load, Title } from "@/components/bits";
import { XmrChart, type Hot } from "@/components/xmr-chart";
import { Tooltip, TooltipContent, TooltipTrigger } from "@/components/ui/tooltip";

const MEANING = {
  reported: "The numbers the team's own weekly report gave for that week. A week only gets a reported number once it has ended.",
  corrected:
    "The same week, recounted from the source rows. It adds people who filled in the form but never became an MQL, and MQLs a seller worked on without ever moving the status.",
};

/** Small drawings of the chart's marks, so the legend looks like the chart. */
function Glyph({ kind, color }: { kind: "dot" | "hollow" | "out" | "run" | "limit"; color?: string }) {
  const c = color ?? "var(--foreground)";
  return (
    <svg width="16" height="14" viewBox="0 0 16 14" aria-hidden className="shrink-0">
      {kind === "limit" && <line x1="1" x2="15" y1="7" y2="7" stroke={c} strokeWidth="1" strokeDasharray="4 3" />}
      {kind === "run" && <circle cx="8" cy="7" r="6" fill="none" stroke={c} strokeWidth="1.5" />}
      {kind === "out" && <circle cx="8" cy="7" r="6.5" fill="var(--accent-red)" fillOpacity="0.25" stroke="var(--accent-red)" strokeWidth="1.5" />}
      {(kind === "dot" || kind === "hollow" || kind === "run" || kind === "out") && (
        <circle cx="8" cy="7" r="3" fill={kind === "hollow" ? "var(--background)" : c} stroke={c} strokeWidth="1.5" />
      )}
    </svg>
  );
}

export default function Weekly() {
  const { asOf } = useClock();
  const rep = useApi<S["WeeklyReport"]>("/api/weekly", { as_of: asOf });
  const [hot, setHot] = useState<Hot>(null);
  const enter = (h: Hot) => ({ onMouseEnter: () => setHot(h), onMouseLeave: () => setHot(null) });

  return (
    <>
      <Title sub="Each dot is a week. The dashed lines are the limits of normal variation (the average, plus or minus 2.66 times the average change from one week to the next). A dot outside them, or 8 weeks in a row on one side of the solid average line, is a real change, not noise.">weekly</Title>
      <Load q={rep} rows={6} empty="no weeks at this time" isEmpty={(d) => d.points.length === 0}>
        {(r) => {
          const pts = (metric: "created" | "worked" | "pct") =>
            r.points.map((p) => ({
              week: p.week_start,
              open: p.status === "window_open",
              reported: p.reported ? (metric === "pct" ? p.reported.worked_pct : p.reported[metric]) : null,
              corrected: metric === "pct" ? p.corrected.worked_pct : p.corrected[metric],
            }));
          return (
            <>
              <div className="mt-6 flex flex-wrap items-center gap-x-5 gap-y-1 text-xs">
                {(["reported", "corrected"] as const).map((k) => (
                  <Tooltip key={k}>
                    <TooltipTrigger asChild>
                      <span className="inline-flex cursor-help items-center gap-1.5 underline decoration-dotted underline-offset-4" {...enter(k)}>
                        <Glyph kind="dot" color={`var(--series-${k})`} />
                        {k}
                      </span>
                    </TooltipTrigger>
                    <TooltipContent className="max-w-sm text-left">{MEANING[k]}</TooltipContent>
                  </Tooltip>
                ))}
                <span className="inline-flex items-center gap-1.5 text-muted-foreground" {...enter("limits")}>
                  <Glyph kind="limit" />
                  limits of normal variation
                </span>
                <span className="inline-flex items-center gap-1.5 text-muted-foreground">
                  <Glyph kind="hollow" />
                  week still open
                </span>
                <span className="inline-flex items-center gap-1.5 text-accent-red">
                  <Glyph kind="out" />
                  outside the limits
                </span>
                <span className="inline-flex items-center gap-1.5 text-muted-foreground">
                  <Glyph kind="run" />8 in a row on one side
                </span>
              </div>
              <H2>created per week</H2>
              <XmrChart points={pts("created")} label="created per week, reported vs corrected" hot={hot} onHot={setHot} />
              <H2>worked per week</H2>
              <XmrChart points={pts("worked")} label="worked per week, reported vs corrected" hot={hot} onHot={setHot} />
              <H2>worked %</H2>
              <XmrChart points={pts("pct")} unit="%" label="worked percent per week, reported vs corrected" hot={hot} onHot={setHot} />
            </>
          );
        }}
      </Load>
    </>
  );
}
