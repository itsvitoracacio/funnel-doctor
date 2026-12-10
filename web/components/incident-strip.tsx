"use client";

import { useApi, useClock } from "@/lib/hooks";
import type { S } from "@/lib/api";
import { L, Load, State } from "@/components/bits";
import { usd } from "@/lib/time";

export function SlaText({ i }: { i: S["IncidentSummary"] }) {
  if (i.status === "resolved") return <State v="resolved" />;
  const breached = i.status === "open" ? i.sla.ack_breached || i.sla.resolve_breached : i.sla.resolve_breached;
  return breached ? (
    <span className="font-bold text-accent-red">✗ SLA breached</span>
  ) : (
    <span className="text-muted-foreground">✓ within SLA</span>
  );
}

export function IncidentStrip() {
  const { asOf } = useClock();
  const q = useApi<S["IncidentSummary"][]>("/api/incidents", { as_of: asOf });
  return (
    <section aria-label="open incidents" className="mb-8">
      <div className="mb-1 flex items-baseline justify-between">
        <h2 className="text-sm font-semibold">open incidents</h2>
        <L href="/incidents" className="text-xs text-muted-foreground">
          all →
        </L>
      </div>
      <Load q={q} rows={2} empty="no incidents at this time" isEmpty={(d) => d.filter((i) => i.status !== "resolved").length === 0}>
        {(d) => (
          <ul className="space-y-1">
            {d
              .filter((i) => i.status !== "resolved")
              .map((i) => (
                <li key={i.incident_id} className="grid grid-cols-[1rem_minmax(0,1fr)] gap-x-2 sm:grid-cols-[1rem_minmax(0,28rem)_17rem_1fr]">
                  <span className={i.severity === "critical" ? "font-bold text-accent-red" : "text-muted-foreground"}>
                    {i.severity === "critical" ? "✗" : "·"}
                  </span>
                  <L href={`/incidents/${i.incident_id}`} className="truncate font-semibold">
                    {i.title}
                  </L>
                  <span className="col-start-2 text-xs text-muted-foreground sm:col-start-auto">
                    {i.severity} · {i.affected_count} items · {usd(i.value_at_stake_usd)}
                  </span>
                  <span className="col-start-2 text-xs sm:col-start-auto">
                    <SlaText i={i} />
                  </span>
                </li>
              ))}
          </ul>
        )}
      </Load>
    </section>
  );
}
