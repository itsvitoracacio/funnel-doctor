"use client";

import { RefreshCw } from "lucide-react";
import { useApi, useClock, useQueryState } from "@/lib/hooks";
import { Button } from "@/components/ui/button";
import { refresh, type S } from "@/lib/api";
import { fmtDt, usd } from "@/lib/time";
import { Load, Verdict } from "@/components/bits";
import { SlaText } from "@/components/sla";
import { IncidentSheet } from "@/components/detail-sheets";
import { TopActions } from "@/components/shell";

export default function Incidents() {
  const { asOf } = useClock();
  const q = useApi<S["IncidentSummary"][]>("/api/incidents", { as_of: asOf });
  const qs = useQueryState();
  const showResolved = qs.get("resolved") === "1";
  const text = (qs.get("q") ?? "").trim().toLowerCase();
  const selected = qs.get("incident");
  const open = (id: string) => qs.set({ incident: id }, { push: true });
  return (
    <>
      <TopActions>
        <Button size="sm" variant="outline" onClick={refresh} aria-label="refresh">
          <RefreshCw className="size-3.5" />
          <span className="hidden sm:inline">refresh</span>
        </Button>
      </TopActions>
      <Load q={q} empty="no incidents at this time" isEmpty={(d) => d.length === 0}>
        {(all) => {
          const byStatus = showResolved ? all : all.filter((i) => i.status !== "resolved" && i.status !== "archived");
          const d = text
            ? byStatus.filter((i) => [i.incident_id, i.title, i.cause_id, i.entity_key, i.step].some((v) => String(v ?? "").toLowerCase().includes(text)))
            : byStatus;
          const hidden = all.length - byStatus.length;
          return (
            <div className="overflow-x-auto">
              <div className="mb-2 flex items-center gap-3 text-xs text-muted-foreground">
                <span>
                  {d.length} {showResolved ? "incidents" : "open or acknowledged"}
                  {text && ` matching “${text}”`}
                </span>
                {(hidden > 0 || showResolved) && (
                  <Button variant="ghost" size="xs" onClick={() => qs.set({ resolved: showResolved ? null : "1" })}>
                    {showResolved ? "hide resolved" : `show ${hidden} resolved`}
                  </Button>
                )}
              </div>
              {d.length === 0 && <div className="py-3 text-muted-foreground">– {text ? "no incidents match this search" : "no open incidents at this time"}</div>}
              {d.length > 0 && (
                <table className="w-full min-w-[760px] text-left">
                  <thead className="text-xs text-muted-foreground">
                    <tr>
                      {["incident", "severity", "status", "items", "value", "sla", "opened"].map((h) => (
                        <th key={h} className="py-1.5 pr-4 font-normal">
                          {h}
                        </th>
                      ))}
                    </tr>
                  </thead>
                  <tbody>
                    {d.map((i) => (
                      <tr
                        key={i.incident_id}
                        tabIndex={0}
                        onClick={() => open(i.incident_id)}
                        onKeyDown={(k) => k.key === "Enter" && open(i.incident_id)}
                        className={`cursor-pointer align-middle hover:bg-muted/50 focus-visible:bg-muted/50 focus-visible:outline-none ${selected === i.incident_id ? "bg-muted" : ""}`}
                      >
                        <td className="py-3 pr-4">
                          <div className="font-semibold">{i.title}</div>
                          <div className="text-xs text-muted-foreground">
                            {i.incident_id} · step {i.step}{i.kind === "prevention_breach" && <span className="ml-2 font-semibold text-accent-red">prevention breach</span>}
                          </div>
                        </td>
                        <td className={`pr-4 ${i.severity === "critical" ? "font-bold" : ""}`}>{i.severity}</td>
                        <td className="pr-4">
                          <Verdict v={i.status} />
                        </td>
                        <td className="pr-4">{i.affected_count}</td>
                        <td className="pr-4">{usd(i.value_at_stake_usd)}</td>
                        <td className="pr-4">
                          <SlaText i={i} />
                        </td>
                        <td className="whitespace-nowrap text-muted-foreground">{fmtDt(i.opened_at)}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              )}
            </div>
          );
        }}
      </Load>
      <IncidentSheet />
    </>
  );
}
