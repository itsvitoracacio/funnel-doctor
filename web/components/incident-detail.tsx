"use client";

import { useState } from "react";
import { post, refresh, type S } from "@/lib/api";
import { useApi, useClock } from "@/lib/hooks";
import { getActor } from "@/lib/actor";
import { fmtDt, usd } from "@/lib/time";
import { Box, L, Load, Muted, State, Verdict } from "@/components/bits";
import { Field, When } from "@/components/event-detail";
import { ProposalBox } from "@/components/proposal";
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

/** One SLA deadline as a meta block: when it is due, and whether it is met, breached or still running. */
function SlaWhen({ label, due, breached, done, asOf }: { label: string; due: string; breached: boolean; done?: string | null; asOf: string }) {
  const hrs = (Date.parse(due) - Date.parse(asOf)) / 3_600_000;
  return (
    <When
      k={label}
      v={
        <>
          {fmtDt(due)}{" "}
          {done ? (
            <State v="ok" />
          ) : breached ? (
            <span className="font-bold text-accent-red">✗ {Math.abs(hrs).toFixed(0)}h over</span>
          ) : (
            <Muted>{hrs.toFixed(0)}h left</Muted>
          )}
        </>
      }
    />
  );
}

export function useIncident(id: string | null) {
  const { asOf } = useClock();
  return useApi<S["IncidentDetail"]>(id ? `/api/incidents/${id}` : null, { as_of: asOf });
}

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
  return (
    <>
      {err && (
        <span role="alert" className="max-w-48 truncate font-bold text-accent-red" title={err}>
          ✗ {err}
        </span>
      )}
      <Button size="sm" variant="outline" disabled={i.status !== "open" || !!busy} onClick={() => act("acknowledge")}>
        {busy === "acknowledge" ? "… acknowledging" : "acknowledge"}
      </Button>
      <Button size="sm" variant="outline" disabled={i.status === "resolved" || !!busy} onClick={() => act("resolve")}>
        {busy === "resolve" ? "… resolving" : "resolve"}
      </Button>
    </>
  );
}

/** Heading: the incident name, then severity and status; then two meta rows: id, items, at stake; opened and the two SLA deadlines. */
export function IncidentHeader({ i }: { i: S["IncidentDetail"] }) {
  const clock = useClock();
  const now = clock.asOf ?? clock.sim?.frontier ?? new Date().toISOString();
  return (
    <div className="space-y-7">
      <div className="flex flex-wrap items-center gap-x-3 gap-y-2 leading-none">
        <div className="text-base font-semibold leading-none">{i.title}</div>
        <span className={`border px-1.5 py-1 text-xs leading-none ${i.severity === "critical" ? "border-accent-red font-semibold text-accent-red" : "border-border"}`}>{i.severity}</span>
        <span className="text-xs leading-none">
          <Verdict v={i.status} />
        </span>
        {i.kind === "prevention_breach" && (
          <span className="border border-accent-red bg-accent-red/10 px-1.5 py-1 text-xs font-semibold leading-none text-accent-red">prevention breach</span>
        )}
      </div>
      <div className="space-y-5">
      <div className="flex flex-wrap items-end gap-x-10 gap-y-5">
        <When k="incident id" v={i.incident_id} />
        <When k="items" v={String(i.affected_count)} />
        <When k="at stake" v={usd(i.value_at_stake_usd)} />
      </div>
      <div className="flex flex-wrap items-end gap-x-10 gap-y-5">
        <When k="opened" v={fmtDt(i.opened_at)} />
        <SlaWhen label="acknowledge by" due={i.sla.ack_due_at} breached={i.sla.ack_breached} done={i.acknowledged_at ?? i.resolved_at} asOf={now} />
        <SlaWhen label="resolve by" due={i.sla.resolve_due_at} breached={i.sla.resolve_breached} done={i.resolved_at} asOf={now} />
      </div>
      {(i.acknowledged_at || i.resolved_at || i.monitoring_until) && (
        <div className="flex flex-wrap items-end gap-x-10 gap-y-5">
          {i.acknowledged_at && <When k="acknowledged" v={[i.acknowledged_by, fmtDt(i.acknowledged_at)].filter(Boolean).join(" · ")} />}
          {i.resolved_at && <When k="resolved" v={[i.resolved_by, fmtDt(i.resolved_at)].filter(Boolean).join(" · ")} />}
          {i.monitoring_until && <When k="monitoring until" v={fmtDt(i.monitoring_until)} />}
        </div>
      )}
      </div>
    </div>
  );
}

export function IncidentBody({ i }: { i: S["IncidentDetail"] }) {
  const clock = useClock();
  const rows = collapseTimeline(i.timeline ?? []);
  const row = "px-3.5 py-2 hover:bg-foreground/[0.07]";
  const sample = i.sample_items ?? [];
  const deliveries = i.deliveries ?? [];
  return (
    <>
      {clock.explicit && <div className="mt-3 text-xs text-muted-foreground">actions apply at the simulation frontier, not at the as-of date</div>}

      <Tabs defaultValue="diagnosis" className="mt-7">
        <TabsList>
          <TabsTrigger value="diagnosis">Cause &amp; diagnosis</TabsTrigger>
          <TabsTrigger value="sample">Affected sample</TabsTrigger>
          <TabsTrigger value="activity">Timeline &amp; alerts</TabsTrigger>
        </TabsList>

        <TabsContent value="diagnosis">
          <Box title="cause">
            <dl className="grid grid-cols-2 gap-x-6 gap-y-3">
              <Field k="cause">{i.cause_id}</Field>
              <Field k="step">{i.step}</Field>
              <Field k="entity">{i.entity_key}</Field>
            </dl>
          </Box>

          <Box title="diagnosis">
            {i.diagnosis ? (
              <dl className="space-y-3">
                <Field k="reason">{i.diagnosis.reason}</Field>
                <Field k="root cause">{i.diagnosis.root_cause}</Field>
                <Field k="solution">{i.diagnosis.probable_solution}</Field>
                <div className="flex gap-16">
                  <Field k="confidence">{i.diagnosis.confidence != null ? `${Math.round(i.diagnosis.confidence * 100)}%` : "–"}</Field>
                  <Field k="source">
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
                  </Field>
                </div>
              </dl>
            ) : (
              <div className="text-xs text-muted-foreground">… no diagnosis yet</div>
            )}
          </Box>

          <ProposalBox proposalId={i.proposal_id} />
        </TabsContent>

        <TabsContent value="sample">
          <Box
            title="affected sample"
            right={
              <>
                {sample.length} shown of {i.affected_count}
                {" · "}
                <L href={`/?cause=${encodeURIComponent(i.cause_id)}`} className="underline underline-offset-4">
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
                    <L href={`/?event=${encodeURIComponent(e.item_id)}`} className={`flex items-baseline gap-3 no-underline hover:no-underline ${row}`}>
                      <span className="w-16 shrink-0 font-semibold">{e.item_id}</span>
                      <span className="shrink-0 text-muted-foreground">{fmtDt(e.timestamp)}</span>
                      <span className="min-w-0 truncate text-muted-foreground">
                        {e.account_name ?? "no account"} · {e.contact_email ?? e.contact_id}
                      </span>
                    </L>
                  </li>
                ))}
              </ul>
            )}
          </Box>
        </TabsContent>

        <TabsContent value="activity">
          <Box title="timeline" flush>
            {rows.length === 0 ? (
              <div className="px-3.5 py-2 text-xs text-muted-foreground">– no events</div>
            ) : (
              <ul className="text-xs">
                {rows.map((t, n) => (
                  <li key={n} className={`flex flex-wrap items-baseline gap-x-3 ${row}`}>
                    <span className="w-32 shrink-0 text-muted-foreground">{fmtDt(t.at)}</span>
                    <span>
                      {t.kind}
                      {t.count > 1 && ` ×${t.count}`}
                    </span>
                    <Muted>{t.count === 1 && t.detail && Object.keys(t.detail).length ? JSON.stringify(t.detail) : ""}</Muted>
                    {t.count > 1 && t.last !== t.at && <Muted>until {fmtDt(t.last)}</Muted>}
                  </li>
                ))}
              </ul>
            )}
          </Box>

          <Box title="alert deliveries" flush>
            {deliveries.length === 0 ? (
              <div className="px-3.5 py-2 text-xs text-muted-foreground">– no alerts sent</div>
            ) : (
              <ul className="text-xs">
                {deliveries.map((d) => (
                  <li key={d.delivery_id} className={row}>
                    <div className="flex flex-wrap items-baseline gap-x-3">
                      <span className="text-muted-foreground">{fmtDt(d.virtual_at ?? d.sent_at_real)}</span>
                      <span>{d.kind}</span>
                      <span>
                        {d.channel} · {d.target}
                      </span>
                      <span className="ml-auto">
                        <Verdict v={d.status} />
                      </span>
                    </div>
                    {d.error && <div className="mt-1.5 border border-accent-red/30 bg-accent-red/10 px-2 py-1 text-accent-red">{d.error}</div>}
                  </li>
                ))}
              </ul>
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
