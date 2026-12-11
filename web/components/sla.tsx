"use client";

import type { S } from "@/lib/api";
import { useClock } from "@/lib/hooks";

/** 3 h, 1 d 4 h, 45 min: days, hours and minutes, the two largest non-zero units. */
export function span(ms: number) {
  const m = Math.max(0, Math.round(Math.abs(ms) / 60_000));
  const d = Math.floor(m / 1440);
  const h = Math.floor((m % 1440) / 60);
  const min = m % 60;
  const parts = [d && `${d} d`, h && `${h} h`, (min || (!d && !h)) && `${min} min`].filter(Boolean) as string[];
  return parts.slice(0, 2).join(" ");
}

/** "3 h left", "2 h over", or "ok" once the step was done in time. */
export function dueNote(due: string, done: string | null | undefined, now: string) {
  if (done) {
    const late = Date.parse(done) - Date.parse(due);
    return late > 0 ? `late ${span(late)}` : "ok";
  }
  const left = Date.parse(due) - Date.parse(now);
  return left >= 0 ? `${span(left)} left` : `${span(left)} over`;
}

export type SlaState = "within" | "breached" | "done";

/** The next due step: acknowledge while open, then resolve. */
export function nextSla(i: S["IncidentSummary"], now: string): { step: string; note: string; state: SlaState } | null {
  if (i.status === "resolved" || i.status === "archived") return null;
  if (i.status === "open") {
    const breached = Date.parse(i.sla.ack_due_at) < Date.parse(now);
    return { step: "acknowledge", note: dueNote(i.sla.ack_due_at, null, now), state: breached ? "breached" : "within" };
  }
  const breached = Date.parse(i.sla.resolve_due_at) < Date.parse(now);
  return { step: "resolve", note: dueNote(i.sla.resolve_due_at, null, now), state: breached ? "breached" : "within" };
}

export function SlaText({ i }: { i: S["IncidentSummary"] }) {
  const c = useClock();
  const now = c.asOf ?? c.sim?.frontier ?? new Date().toISOString();
  const n = nextSla(i, now);
  if (!n) return <span className="text-muted-foreground">–</span>;
  return (
    <div>
      <div>{n.step}</div>
      <div className={`text-xs ${n.state === "breached" ? "text-accent-red" : "text-muted-foreground"}`}>{n.note}</div>
    </div>
  );
}
