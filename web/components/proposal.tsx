"use client";

import { useState } from "react";
import { post, refresh, type S } from "@/lib/api";
import { useApi, useClock } from "@/lib/hooks";
import { getActor } from "@/lib/actor";
import { fmtDt } from "@/lib/time";
import { Box, L, Verdict } from "@/components/bits";
import { Field } from "@/components/event-detail";
import { Button } from "@/components/ui/button";

const cond = (c: S["CutCondition"]) => `${c.dimension} = ${c.value}`;
const pct = (n: number) => `${Math.round(n * 1000) / 10}%`;
const lookup = (l: S["Lookup"]) => (
  <>
    {l.name} <code className="bg-muted px-1">{l.source_table}</code>
    {l.query && (
      <>
        {" · "}
        <code>{l.query}</code>
      </>
    )}
    {l.result !== undefined && l.result !== null && (
      <>
        {" → "}
        <code>{JSON.stringify(l.result).slice(0, 160)}</code>
      </>
    )}
  </>
);

/** Approve and reject a part (reject asks for a reason), or mark the fix as done. */
function PartActions({ p, part }: { p: S["Proposal"]; part: "prevention" | "fix" }) {
  const [busy, setBusy] = useState<string | null>(null);
  const [err, setErr] = useState<string | null>(null);
  const [rejecting, setRejecting] = useState(false);
  const [reason, setReason] = useState("");
  const status = p[part]?.status;
  const act = async (what: string, path: string, body: object) => {
    setBusy(what);
    setErr(null);
    try {
      await post(`/api/proposals/${p.proposal_id}/${path}`, { actor: getActor() || "unknown", part, ...body });
      setRejecting(false);
      setReason("");
      refresh();
    } catch (e) {
      setErr((e as Error).message);
    } finally {
      setBusy(null);
    }
  };
  const decide = status === "proposed" && p.scoped && p.status !== "rejected";
  if (!decide && status !== "awaiting_confirmation" && !err) return null;
  return (
    <div className="space-y-2 px-3.5 pb-3.5 pt-1">
      <div className="flex flex-wrap items-center gap-2">
        {decide && (
          <>
            <Button size="sm" className="rounded-none" disabled={!!busy} onClick={() => act("approve", "approve", {})}>
              {busy === "approve" ? "… approving" : "approve"}
            </Button>
            <Button size="sm" variant="outline" className="rounded-none" disabled={!!busy} onClick={() => setRejecting((r) => !r)}>
              reject
            </Button>
          </>
        )}
        {status === "awaiting_confirmation" && (
          <Button size="sm" className="rounded-none" disabled={!!busy} onClick={() => act("confirm", "confirm", {})}>
            {busy === "confirm" ? "… marking" : "mark fixed"}
          </Button>
        )}
      </div>
      {rejecting && (
        <form
          className="flex gap-2"
          onSubmit={(e) => {
            e.preventDefault();
            if (reason.trim()) act("reject", "reject", { reason: reason.trim() });
          }}
        >
          <input
            autoFocus
            aria-label={`reason for rejecting the ${part}`}
            value={reason}
            onChange={(e) => setReason(e.target.value)}
            placeholder="why reject? (required)"
            className="h-8 min-w-0 flex-1 border border-input bg-transparent px-2 text-xs outline-none focus-visible:border-ring"
          />
          <Button type="submit" size="sm" variant="outline" className="rounded-none" disabled={!reason.trim() || !!busy}>
            {busy === "reject" ? "… rejecting" : "confirm reject"}
          </Button>
        </form>
      )}
      {err && (
        <div role="alert" className="border border-accent-red/30 bg-accent-red/10 px-2 py-1 text-xs text-accent-red">
          ✗ {err}
        </div>
      )}
    </div>
  );
}

function PartView({ part }: { part: S["ProposalPart"] }) {
  return (
    <div className="px-3.5 pb-2 text-xs">
      <div className="flex flex-wrap items-center gap-x-3 gap-y-1 leading-none">
        <span className="text-muted-foreground">{part.owner}</span>
        <Verdict v={part.status} />
        {part.affected_rows != null && <span className="ml-auto text-muted-foreground">{part.affected_rows} rows</span>}
      </div>
      <div className="mt-2 leading-snug">{part.description}</div>
      {part.request_text && <pre className="mt-2 whitespace-pre-wrap border border-border bg-muted px-2 py-1.5 font-mono leading-snug">{part.request_text}</pre>}
      {part.done_at && <div className="mt-1.5 text-muted-foreground">{[part.done_by, fmtDt(part.done_at)].filter(Boolean).join(" · ")}</div>}
    </div>
  );
}

/** The four steps of the loop for one incident: Scope, Diagnosis, Prevention, Fix. */
export function LoopTab({ i }: { i: S["IncidentDetail"] }) {
  const { asOf } = useClock();
  const q = useApi<S["Proposal"]>(i.proposal_id ? `/api/proposals/${i.proposal_id}` : null, { as_of: asOf });
  const p = q.data;
  const d = i.diagnosis;
  const row = "px-3.5 py-2 text-xs hover:bg-hover";
  return (
    <>
      <Box
        title="scope"
        right={p ? <Verdict v={p.status} /> : undefined}
      >
        {!i.proposal_id ? (
          <div className="text-xs text-muted-foreground">– no proposal for this incident</div>
        ) : !p ? (
          <div className="text-xs text-muted-foreground">{q.error ? `✗ ${q.error}` : "… loading"}</div>
        ) : !p.scoped || !p.scope ? (
          <div className="text-xs leading-snug text-muted-foreground">
            <span className="mr-2 border border-border px-1.5 py-1 leading-none text-foreground">Unscoped</span>
            No pure cut of one or two conditions explains these inputs, so no check is proposed and a person takes over. A finding, not an error.
          </div>
        ) : (
          <div className="space-y-3">
            <div className="flex flex-wrap gap-1.5">
              {p.scope.conditions.map((c, n) => (
                <code key={n} className="border border-border bg-muted px-1.5 py-1 text-xs leading-none">
                  {cond(c)}
                </code>
              ))}
            </div>
            <dl className="grid grid-cols-2 gap-x-6 gap-y-3 sm:grid-cols-4">
              <Field k="support">
                {p.scope.support} of {p.scope.total}
              </Field>
              <Field k="purity">{pct(p.scope.purity)}</Field>
              <Field k="chance matches">{p.scope.chance_matches}</Field>
              <Field k="starts">{p.scope.starts_at ? fmtDt(p.scope.starts_at) : "–"}</Field>
            </dl>
            {(p.alternatives ?? []).length > 0 && <div className="text-xs text-muted-foreground">runner-up cuts: {p.alternatives.map((c) => c.conditions.map(cond).join(" + ")).join(" · ")}</div>}
          </div>
        )}
        {p && p.status !== "proposed" && (
          <div className="mt-3 text-xs text-muted-foreground">
            {p.status} by {p.decided_by ?? "unknown"}
            {p.decided_at && ` · ${fmtDt(p.decided_at)}`}
            {p.reject_reason && ` · “${p.reject_reason}”`}
          </div>
        )}
      </Box>

      <Box title="diagnosis" right={d?.confidence != null ? `confidence ${Math.round(d.confidence * 100)}%` : undefined} flush>
        <div className="px-3.5 pb-2">
          {d ? (
            <dl className="space-y-3">
              <Field k="reason">{d.reason}</Field>
              <Field k="root cause">{d.root_cause}</Field>
              <Field k="solution">{d.probable_solution}</Field>
              <Field k="source">
                {d.source}
                {d.model ? ` · ${d.model}` : ""}
                {d.trace_url && (
                  <>
                    {" · "}
                    <a href={d.trace_url} target="_blank" rel="noreferrer" className="underline underline-offset-4">
                      trace ↗
                    </a>
                  </>
                )}
              </Field>
            </dl>
          ) : (
            <div className="text-xs text-muted-foreground">… no diagnosis yet</div>
          )}
        </div>
        {(p?.hypotheses ?? []).map((h, n) => (
          <div key={n} className={`${row} border-t border-border/60`}>
            <div className="flex items-baseline gap-3">
              <span className="min-w-0 flex-1 leading-snug">{h.statement}</span>
              <Verdict v={h.verdict} />
            </div>
            {(h.evidence ?? []).map((l, k) => (
              <div key={k} className="mt-1.5 pl-3 leading-snug text-muted-foreground">
                {lookup(l)}
              </div>
            ))}
          </div>
        ))}
      </Box>

      {p && (
        <Box title="prevention" flush>
          {p.check && (
            <div className={row}>
              <div className="flex flex-wrap items-center gap-x-3 gap-y-1 leading-none">
                <span className="font-semibold">{p.check.name}</span>
                <span className="text-muted-foreground">{p.check.check_id}</span>
                <span className="ml-auto text-muted-foreground">flags {p.check.fired_count} now</span>
              </div>
              <div className="mt-1.5 text-muted-foreground">
                template <code>{p.check.template}</code> · <code>{JSON.stringify(p.check.params)}</code>
              </div>
            </div>
          )}
          {p.backtest && (
            <div className="px-3.5 py-2">
              <div className="mb-2 text-[10px] uppercase tracking-wide text-muted-foreground">backtest as of {fmtDt(p.backtest.as_of)}</div>
              <dl className="grid grid-cols-3 gap-x-6">
                <Field k="would have caught">{p.backtest.caught}</Field>
                <Field k="false positives">{p.backtest.false_positives}</Field>
                <Field k="average lead">{p.backtest.earliest_catch_lead_hours != null ? `${Math.round(p.backtest.earliest_catch_lead_hours)}h` : "–"}</Field>
              </dl>
            </div>
          )}
          {p.prevention ? <PartView part={p.prevention} /> : !p.check && <div className="px-3.5 py-2 text-xs text-muted-foreground">– none proposed</div>}
          {p.prevention && <PartActions p={p} part="prevention" />}
        </Box>
      )}

      {p && (
        <Box title="fix" flush>
          {p.fix ? <PartView part={p.fix} /> : <div className="px-3.5 py-2 text-xs text-muted-foreground">– none proposed</div>}
          {p.fix && ["awaiting_confirmation", "confirmed"].includes(p.fix.status) && (
            <div className="px-3.5 pb-2">
              <div className="mb-1 flex items-baseline justify-between text-[10px] uppercase tracking-wide text-muted-foreground">
                <span>affected rows</span>
                <L href={`/?incident=${encodeURIComponent(i.incident_id)}`} className="normal-case underline underline-offset-4">
                  see all {i.affected_count} in monitor →
                </L>
              </div>
              <ul className="text-xs">
                {(i.sample_items ?? []).map((e) => (
                  <li key={e.item_id}>
                    <L href={`/?event=${encodeURIComponent(e.item_id)}`} className="flex items-baseline gap-3 py-1.5 no-underline hover:bg-hover hover:no-underline">
                      <span className="w-16 shrink-0 font-semibold">{e.item_id}</span>
                      <span className="shrink-0 text-muted-foreground">{fmtDt(e.timestamp)}</span>
                    </L>
                  </li>
                ))}
              </ul>
            </div>
          )}
          {p.fix && <PartActions p={p} part="fix" />}
          {p.monitoring && (
            <div className="border-t border-border px-3.5 py-3 text-xs">
              <div className="mb-2 flex items-baseline justify-between">
                <span className="text-[10px] uppercase tracking-wide text-muted-foreground">monitoring</span>
                <span>
                  {p.monitoring.days_checked} of {p.monitoring.days_total} days checked ·{" "}
                  <span className={p.monitoring.breaches > 0 ? "text-accent-red" : "text-muted-foreground"}>
                    {p.monitoring.breaches} {p.monitoring.breaches === 1 ? "breach" : "breaches"}
                  </span>
                </span>
              </div>
              <div className="h-1 bg-muted">
                <div className="h-1 bg-foreground" style={{ width: `${p.monitoring.days_total ? Math.min(100, (p.monitoring.days_checked / p.monitoring.days_total) * 100) : 0}%` }} />
              </div>
            </div>
          )}
        </Box>
      )}
    </>
  );
}
