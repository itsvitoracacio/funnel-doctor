"use client";

import { use, useState } from "react";
import { post, refresh, type S } from "@/lib/api";
import { useApi, useClock } from "@/lib/hooks";
import { fmtDt, usd } from "@/lib/time";
import { H2, Kv, L, Load, Muted, State, Title } from "@/components/bits";
import { Button } from "@/components/ui/button";

/** Runs of the same kind in a row ("updated" x30) become one line. */
function collapseTimeline(rows: S["TimelineEntry"][]) {
  const out: { at: string; last: string; kind: string; count: number; detail?: S["TimelineEntry"]["detail"] }[] = [];
  for (const r of rows) {
    const prev = out[out.length - 1];
    if (prev && prev.kind === r.kind) {
      prev.count += 1;
      prev.last = r.at;
    } else out.push({ at: r.at, last: r.at, kind: r.kind, count: 1, detail: r.detail });
  }
  return out;
}

function Clock({ label, due, breached, done, asOf }: { label: string; due: string; breached: boolean; done?: string | null; asOf: string }) {
  const hrs = (Date.parse(due) - Date.parse(asOf)) / 3_600_000;
  return (
    <Kv k={label}>
      due {fmtDt(due)}{" "}
      {done ? (
        <State v="ok" />
      ) : breached ? (
        <span className="font-bold text-accent-red">✗ breached {Math.abs(hrs).toFixed(0)}h ago</span>
      ) : (
        <Muted>… {hrs.toFixed(0)}h left</Muted>
      )}
    </Kv>
  );
}

export default function IncidentPage({ params }: PageProps<"/incidents/[id]">) {
  const { id } = use(params);
  const clock = useClock();
  const q = useApi<S["IncidentDetail"]>(`/api/incidents/${id}`, { as_of: clock.asOf });
  const [busy, setBusy] = useState<string | null>(null);
  const [err, setErr] = useState<string | null>(null);
  const act = async (what: "acknowledge" | "resolve") => {
    setBusy(what);
    setErr(null);
    try {
      await post(`/api/incidents/${id}/${what}`, {});
      refresh();
    } catch (e) {
      setErr((e as Error).message);
    } finally {
      setBusy(null);
    }
  };
  const now = clock.asOf ?? clock.sim?.frontier ?? new Date().toISOString();

  return (
    <>
      <L href="/incidents" className="text-xs text-muted-foreground">
        ← incidents
      </L>
      <div className="mt-2" />
      <Load q={q} rows={8}>
        {(i) => (
          <>
            <Title sub={i.incident_id}>{i.title}</Title>
            <div className="mb-4 flex flex-wrap items-baseline gap-x-4 gap-y-1">
              <State v={i.status} />
              <span className={i.severity === "critical" ? "font-bold" : ""}>{i.severity}</span>
              <span>{i.affected_count} items</span>
              <span>{usd(i.value_at_stake_usd)} at stake</span>
              <span className="text-muted-foreground">
                cause {i.cause_id} · step {i.step} · {i.entity_key}
              </span>
            </div>
            <div className="flex gap-2">
              <Button size="sm" variant="outline" disabled={i.status !== "open" || !!busy} onClick={() => act("acknowledge")}>
                {busy === "acknowledge" ? "… acknowledging" : "acknowledge"}
              </Button>
              <Button size="sm" variant="outline" disabled={i.status === "resolved" || !!busy} onClick={() => act("resolve")}>
                {busy === "resolve" ? "… resolving" : "resolve"}
              </Button>
            </div>
            {err && <div role="alert" className="mt-2 break-all font-bold text-accent-red">✗ {err}</div>}
            {clock.explicit && <div className="mt-1 text-xs text-muted-foreground">actions apply at the simulation frontier, not at the as-of date</div>}

            <H2>diagnosis</H2>
            {i.diagnosis ? (
              <dl className="space-y-1">
                <Kv k="reason">{i.diagnosis.reason}</Kv>
                <Kv k="root cause">{i.diagnosis.root_cause}</Kv>
                <Kv k="solution">{i.diagnosis.probable_solution}</Kv>
                <Kv k="confidence">{i.diagnosis.confidence != null ? `${Math.round(i.diagnosis.confidence * 100)}%` : "–"}</Kv>
                <Kv k="source">
                  {i.diagnosis.source}
                  {i.diagnosis.model ? ` · ${i.diagnosis.model}` : ""}
                  {i.diagnosis.trace_url && (
                    <>
                      {" · "}
                      <a href={i.diagnosis.trace_url} target="_blank" rel="noreferrer" className="underline underline-offset-4">
                        trace ↗
                      </a>
                    </>
                  )}
                </Kv>
              </dl>
            ) : (
              <div className="text-muted-foreground">… no diagnosis yet</div>
            )}

            <H2>sla clock</H2>
            <dl className="space-y-1">
              <Kv k="opened">{fmtDt(i.opened_at)}</Kv>
              <Clock label="acknowledge" due={i.sla.ack_due_at} breached={i.sla.ack_breached} done={i.acknowledged_at ?? i.resolved_at} asOf={now} />
              <Clock label="resolve" due={i.sla.resolve_due_at} breached={i.sla.resolve_breached} done={i.resolved_at} asOf={now} />
            </dl>

            <H2 right={`${i.sample_items?.length ?? 0} shown of ${i.affected_count}`}>affected sample</H2>
            {(i.sample_items ?? []).length === 0 ? (
              <div className="text-muted-foreground">– none</div>
            ) : (
              <ul className="space-y-0.5 text-xs">
                {i.sample_items!.map((e) => (
                  <li key={e.item_id}>
                    <L href={`/events/${encodeURIComponent(e.item_id)}`} className="font-semibold">
                      {e.item_id}
                    </L>{" "}
                    <Muted>
                      {fmtDt(e.timestamp)} · {e.account_name ?? "no account"} · {e.contact_email ?? e.contact_id}
                    </Muted>
                  </li>
                ))}
              </ul>
            )}

            <H2>alert deliveries</H2>
            {(i.deliveries ?? []).length === 0 ? (
              <div className="text-muted-foreground">– no alerts sent</div>
            ) : (
              <div className="overflow-x-auto">
                <table className="w-full min-w-[560px] text-left text-xs">
                  <thead className="text-muted-foreground">
                    <tr>
                      {["when", "kind", "channel", "target", "status", "error"].map((h) => (
                        <th key={h} className="py-1 pr-4 font-normal">
                          {h}
                        </th>
                      ))}
                    </tr>
                  </thead>
                  <tbody>
                    {i.deliveries!.map((d) => (
                      <tr key={d.delivery_id} className="align-baseline">
                        <td className="whitespace-nowrap py-0.5 pr-4 text-muted-foreground">{fmtDt(d.virtual_at ?? d.sent_at_real)}</td>
                        <td className="pr-4">{d.kind}</td>
                        <td className="pr-4">{d.channel}</td>
                        <td className="pr-4">{d.target}</td>
                        <td className="pr-4">
                          <State v={d.status} />
                        </td>
                        <td className="break-all">{d.error ?? ""}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}

            <H2>timeline</H2>
            {(i.timeline ?? []).length === 0 ? (
              <div className="text-muted-foreground">– no events</div>
            ) : (
              <ul className="space-y-0.5 text-xs">
                {collapseTimeline(i.timeline!).map((t, n) => (
                  <li key={n}>
                    <span className="inline-block w-40 text-muted-foreground">{fmtDt(t.at)}</span>
                    <span className="font-semibold">{t.kind}</span>
                    {t.count > 1 && <span> ×{t.count}</span>}{" "}
                    <Muted>{t.count === 1 && t.detail && Object.keys(t.detail).length ? JSON.stringify(t.detail) : ""}</Muted>
                    {t.count > 1 && t.last !== t.at && <Muted>until {fmtDt(t.last)}</Muted>}
                  </li>
                ))}
              </ul>
            )}
          </>
        )}
      </Load>
    </>
  );
}
