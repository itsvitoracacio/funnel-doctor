"use client";

import { useApi, useClock, useQueryState } from "@/lib/hooks";
import { Button } from "@/components/ui/button";
import type { S } from "@/lib/api";
import { fmtDt, usd } from "@/lib/time";
import { L, Load, State, Title } from "@/components/bits";
import { SlaText } from "@/components/incident-strip";

export default function Incidents() {
  const { asOf } = useClock();
  const q = useApi<S["IncidentSummary"][]>("/api/incidents", { as_of: asOf });
  const qs = useQueryState();
  const showResolved = qs.get("resolved") === "1";
  return (
    <>
      <Title sub="grouped by cause and entity; status is derived from the as-of time">incidents</Title>
      <Load q={q} empty="no incidents at this time" isEmpty={(d) => d.length === 0}>
        {(all) => {
          const d = showResolved ? all : all.filter((i) => i.status !== "resolved");
          const hidden = all.length - d.length;
          return (
          <div className="overflow-x-auto">
            <div className="mb-2 flex items-center gap-3 text-xs text-muted-foreground">
              <span>{d.length} {showResolved ? "incidents" : "open or acknowledged"}</span>
              {(hidden > 0 || showResolved) && (
                <Button variant="ghost" size="xs" onClick={() => qs.set({ resolved: showResolved ? null : "1" })}>
                  {showResolved ? "hide resolved" : `show ${hidden} resolved`}
                </Button>
              )}
            </div>
            {d.length === 0 && <div className="py-3 text-muted-foreground">– no open incidents at this time</div>}
            {d.length > 0 && (
            <table className="w-full min-w-[760px] text-left">
              <thead className="text-xs text-muted-foreground">
                <tr>
                  {["incident", "severity", "status", "items", "value", "sla", "opened"].map((h) => (
                    <th key={h} className="py-1 pr-4 font-normal">
                      {h}
                    </th>
                  ))}
                </tr>
              </thead>
              <tbody>
                {d.map((i) => (
                  <tr key={i.incident_id} className="align-baseline hover:bg-muted/50">
                    <td className="py-1 pr-4">
                      <L href={`/incidents/${i.incident_id}`} className="font-semibold">
                        {i.title}
                      </L>
                      <div className="text-xs text-muted-foreground">
                        {i.incident_id} · step {i.step}
                      </div>
                    </td>
                    <td className={`pr-4 ${i.severity === "critical" ? "font-bold" : ""}`}>{i.severity}</td>
                    <td className="pr-4">
                      <State v={i.status} />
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
    </>
  );
}
