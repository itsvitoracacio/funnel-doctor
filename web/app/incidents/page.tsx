"use client";

import { useApi, useClock } from "@/lib/hooks";
import type { S } from "@/lib/api";
import { fmtDt, usd } from "@/lib/time";
import { L, Load, State, Title } from "@/components/bits";
import { SlaText } from "@/components/incident-strip";

export default function Incidents() {
  const { asOf } = useClock();
  const q = useApi<S["IncidentSummary"][]>("/api/incidents", { as_of: asOf });
  return (
    <>
      <Title sub="grouped by cause and entity; status is derived from the as-of time">incidents</Title>
      <Load q={q} empty="no incidents at this time" isEmpty={(d) => d.length === 0}>
        {(d) => (
          <div className="overflow-x-auto">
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
          </div>
        )}
      </Load>
    </>
  );
}
