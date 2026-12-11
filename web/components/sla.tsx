"use client";

import type { S } from "@/lib/api";
import { State } from "@/components/bits";

export function SlaText({ i }: { i: S["IncidentSummary"] }) {
  if (i.status === "resolved") return <State v="resolved" />;
  const breached = i.status === "open" ? i.sla.ack_breached || i.sla.resolve_breached : i.sla.resolve_breached;
  return breached ? (
    <span className="font-bold text-accent-red">✗ SLA breached</span>
  ) : (
    <span className="text-muted-foreground">✓ within SLA</span>
  );
}
