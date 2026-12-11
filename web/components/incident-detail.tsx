"use client";

import { useState } from "react";
import { post, refresh, type S } from "@/lib/api";
import { useApi, useClock } from "@/lib/hooks";
import { getActor } from "@/lib/actor";
import { fmtDt, usd } from "@/lib/time";
import { Box, L, Load, Muted, Verdict } from "@/components/bits";
import { When } from "@/components/event-detail";
import { LoopTab } from "@/components/proposal";
import { dueNote } from "@/components/sla";
import { Button } from "@/components/ui/button";
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs";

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

export function useIncident(id: string | null) {
  const { asOf } = useClock();
  return useApi<S["IncidentDetail"]>(id ? `/api/incidents/${id}` : null, { as_of: asOf });
}

/** The next action is the black button; the other one is outlined and disabled. Resolve waits for acknowledge. */
export function IncidentActions({ i }: { i: S["IncidentDetail"] }) {
  const [busy, setBusy] = useState<string | null>(null);
  const [err, setErr] = useState<string | null>(null);
  const act = async (what: "acknowledge" | "resolve") => {
    setBusy(what);
    setErr(null);
    try {
      await post(`/api/incidents/${i.incident_id}/${what}`, { actor: getActor() || null });
      refresh();
    } catch (e) {
      setErr((e as Error).message);
    } finally {
      setBusy(null);
    }
  };
  const canAck = i.status === "open";
  const canResolve = i.status === "acknowledged";
  const btn = "h-7 rounded-none px-2.5 font-mono text-xs";
  return (
    <div className="flex items-center gap-2">
      {err && (
        <span role="alert" className="max-w-48 truncate text-accent-red" title={err}>
          ✗ {err}
        </span>
      )}
      <Button size="sm" variant={canAck ? "default" : "outline"} className={btn} disabled={!canAck || !!busy} onClick={() => act("acknowledge")}>
        {busy === "acknowledge" ? "… acknowledging" : "Acknowledge"}
      </Button>
      <Button size="sm" variant={canResolve ? "default" : "outline"} className={btn} disabled={!canResolve || !!busy} onClick={() => act("resolve")}>
        {busy === "resolve" ? "… resolving" : "Resolve"}
      </Button>
    </div>
  );
}

/** One incident can carry several entities (a joined key); list them wrapped, one chip each, never one long line. */
function Entities({ k }: { k: string }) {
  const parts = k.split(/\s*[,;|]\s*/).filter(Boolean);
  return (
    <div className="flex min-w-0 flex-wrap items-baseline gap-x-2 gap-y-1.5 text-xs">
      <span className="text-muted-foreground">{parts.length > 1 ? "entities" : "entity"}</span>
      {parts.map((p) => (
        <span key={p} className="max-w-full break-all border border-border px-1.5 py-0.5 font-mono">
          {p}
        </span>
      ))}
    </div>
  );
}

/** Header: name, severity and status; the ids and numbers beside the two actions; then the due dates, each with who did it underneath. */
export function IncidentHeader({ i }: { i: S["IncidentDetail"] }) {
  const clock = useClock();
  const now = clock.asOf ?? clock.sim?.frontier ?? new Date().toISOString();
  const ackDone = i.acknowledged_at ?? (i.resolved_at ? i.resolved_at : null);
  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center gap-x-3 gap-y-2 leading-none">
        <span className="text-base font-semibold leading-snug">{i.title}</span>
        <span className="border border-border px-1.5 py-1 text-xs leading-none">{i.severity}</span>
        <span className="border border-border px-1.5 py-1 text-xs leading-none">
          <Verdict v={i.status} />
        </span>
        {i.kind === "prevention_breach" && <span className="border border-accent-red bg-accent-red/10 px-1.5 py-1 text-xs leading-none text-accent-red">prevention breach</span>}
      </div>
      <Entities k={i.entity_key} />
      <div className="flex flex-wrap items-end justify-between gap-x-8 gap-y-4">
        <div className="flex flex-wrap items-end gap-x-8 gap-y-4">
          <When k="incident" v={i.incident_id} />
          <When k="items" v={String(i.affected_count)} />
          <When k="at stake" v={usd(i.value_at_stake_usd)} />
        </div>
        <IncidentActions i={i} />
      </div>
      <div className="grid grid-cols-3 gap-x-6 gap-y-5">
        <When k="opened" v={fmtDt(i.opened_at)} />
        <When k="acknowledge by" v={fmtDt(i.sla.ack_due_at)} sub={dueNote(i.sla.ack_due_at, ackDone, now)} />
        <When k="resolve by" v={fmtDt(i.sla.resolve_due_at)} sub={dueNote(i.sla.resolve_due_at, i.resolved_at, now)} />
        <div />
        <When k="acknowledged" v={i.acknowledged_at ? fmtDt(i.acknowledged_at) : "–"} sub={i.acknowledged_at ? (i.acknowledged_by ?? "unknown") : undefined} />
        <When k="resolved" v={i.resolved_at ? fmtDt(i.resolved_at) : "–"} sub={i.resolved_at ? (i.resolved_by ?? "unknown") : undefined} />
      </div>
      {i.monitoring_until && <When k="monitoring until" v={fmtDt(i.monitoring_until)} />}
    </div>
  );
}

export function IncidentBody({ i }: { i: S["IncidentDetail"] }) {
  const rows = collapseTimeline(i.timeline ?? []);
  const row = "px-3.5 py-2 hover:bg-hover";
  const sample = i.sample_items ?? [];
  const deliveries = i.deliveries ?? [];
  return (
    <>
      <Tabs defaultValue="loop" className="mt-7">
        <TabsList>
          <TabsTrigger value="loop">Proposal</TabsTrigger>
          <TabsTrigger value="sample">Affected sample</TabsTrigger>
          <TabsTrigger value="timeline">Timeline</TabsTrigger>
          <TabsTrigger value="alerts">Alerts</TabsTrigger>
        </TabsList>

        <TabsContent value="loop">
          <LoopTab i={i} />
        </TabsContent>

        <TabsContent value="sample">
          <Box
            title="affected sample"
            right={
              <>
                {sample.length} of {i.affected_count}
                {" · "}
                <L href={`/?incident=${encodeURIComponent(i.incident_id)}`} className="underline underline-offset-4">
                  see all in monitor →
                </L>
              </>
            }
            flush
          >
            {sample.length === 0 ? (
              <div className="px-3.5 py-2 text-xs text-muted-foreground">– none</div>
            ) : (
              <ul className="text-xs">
                {sample.map((e) => (
                  <li key={e.item_id}>
                    <div className={`flex items-baseline gap-3 ${row}`}>
                      <span className="w-16 shrink-0 font-semibold">{e.item_id}</span>
                      <span className="shrink-0 text-muted-foreground">{fmtDt(e.timestamp)}</span>
                      <span className="min-w-0 truncate text-muted-foreground">
                        {e.account_name ?? "no account"} · {e.contact_email ?? e.contact_id}
                      </span>
                    </div>
                  </li>
                ))}
              </ul>
            )}
          </Box>
        </TabsContent>

        <TabsContent value="timeline">
          <Box title="timeline" flush>
            {rows.length === 0 ? (
              <div className="px-3.5 py-2 text-xs text-muted-foreground">– no events</div>
            ) : (
              <ul className="text-xs">
                {rows.map((t, n) => (
                  <li key={n} className={row}>
                    <div className="flex flex-wrap items-baseline gap-x-3">
                      <span className="w-32 shrink-0 text-muted-foreground">{fmtDt(t.at)}</span>
                      <span className="font-semibold">
                        {t.kind}
                        {t.count > 1 && ` ×${t.count}`}
                      </span>
                      {t.count > 1 && t.last !== t.at && <Muted>until {fmtDt(t.last)}</Muted>}
                    </div>
                    {t.count === 1 && t.detail && Object.keys(t.detail).length > 0 && (
                      <div className="mt-1.5 space-y-0.5 pl-[8.75rem] font-mono text-muted-foreground">
                        {Object.entries(t.detail).map(([k, v]) => (
                          <div key={k} className="break-words">
                            {k}: {typeof v === "string" ? v : JSON.stringify(v)}
                          </div>
                        ))}
                      </div>
                    )}
                  </li>
                ))}
              </ul>
            )}
          </Box>
        </TabsContent>

        <TabsContent value="alerts">
          <Box title="alert deliveries" flush>
            {deliveries.length === 0 ? (
              <div className="px-3.5 py-2 text-xs text-muted-foreground">– no alerts sent</div>
            ) : (
              <table className="w-full text-left text-xs">
                <thead className="text-[10px] uppercase tracking-wide text-muted-foreground">
                  <tr>
                    <th className="px-3.5 pb-2 pt-1 font-normal">time</th>
                    <th className="px-3.5 pb-2 pt-1 font-normal">alert type</th>
                    <th className="px-3.5 pb-2 pt-1 font-normal">destination</th>
                    <th className="px-3.5 pb-2 pt-1 font-normal">status</th>
                  </tr>
                </thead>
                <tbody>
                  {deliveries.map((d) => (
                    <tr key={d.delivery_id} className="align-top hover:bg-hover">
                      <td className="whitespace-nowrap px-3.5 py-2.5 text-muted-foreground">{fmtDt(d.virtual_at ?? d.sent_at_real)}</td>
                      <td className="px-3.5 py-2.5">{d.kind}</td>
                      <td className="px-3.5 py-2.5">
                        <div>{d.target && d.target !== "(unset)" ? d.target : <span className="text-muted-foreground">not configured</span>}</div>
                        <div className="text-muted-foreground">{d.channel}</div>
                      </td>
                      <td className="px-3.5 py-2.5">
                        <Verdict v={d.status} />
                        {d.error && <div className="mt-1.5 text-accent-red">{d.error}</div>}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            )}
          </Box>
        </TabsContent>
      </Tabs>
    </>
  );
}

export function IncidentLoaded({ id, children }: { id: string; children: (i: S["IncidentDetail"]) => React.ReactNode }) {
  const q = useIncident(id);
  return (
    <Load q={q} rows={8}>
      {children}
    </Load>
  );
}
