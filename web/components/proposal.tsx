"use client";

import { useState } from "react";
import { post, refresh, type S } from "@/lib/api";
import { useApi, useClock } from "@/lib/hooks";
import { getActor } from "@/lib/actor";
import { fmtDt } from "@/lib/time";
import { Box, Verdict } from "@/components/bits";
import { Field } from "@/components/event-detail";
import { Button } from "@/components/ui/button";

const cond = (c: S["CutCondition"]) => `${c.dimension} = ${c.value}`;
const pct = (n: number) => `${Math.round(n * 1000) / 10}%`;

function CutView({ cut }: { cut: S["Cut"] }) {
  return (
    <div className="space-y-3">
      <div className="flex flex-wrap gap-1.5">
        {cut.conditions.map((c, n) => (
          <code key={n} className="border border-border bg-muted px-1.5 py-1 text-xs leading-none">
            {cond(c)}
          </code>
        ))}
      </div>
      <dl className="grid grid-cols-2 gap-x-6 gap-y-3 sm:grid-cols-4">
        <Field k="support">
          {cut.support} of {cut.total}
        </Field>
        <Field k="purity">{pct(cut.purity)}</Field>
        <Field k="chance matches">{cut.chance_matches}</Field>
        <Field k="starts">{cut.starts_at ? fmtDt(cut.starts_at) : "–"}</Field>
      </dl>
    </div>
  );
}

function Part({ title, p }: { title: string; p: S["ProposalPart"] | null | undefined }) {
  if (!p) return null;
  return (
    <div className="px-3.5 py-2.5 text-xs hover:bg-foreground/[0.07]">
      <div className="flex flex-wrap items-center gap-x-3 gap-y-1 leading-none">
        <span className="font-semibold uppercase tracking-wider">{title}</span>
        <span className="text-muted-foreground">{p.owner}</span>
        <Verdict v={p.status} />
        {p.affected_rows != null && <span className="ml-auto text-muted-foreground">{p.affected_rows} rows</span>}
      </div>
      <div className="mt-2 leading-snug">{p.description}</div>
      {p.request_text && <pre className="mt-2 whitespace-pre-wrap border border-border bg-muted px-2 py-1.5 font-mono leading-snug">{p.request_text}</pre>}
      {p.done_at && (
        <div className="mt-1.5 text-muted-foreground">
          {[p.done_by, fmtDt(p.done_at)].filter(Boolean).join(" · ")}
        </div>
      )}
    </div>
  );
}

/** What the agent proposes for an incident: the scope cut, hypotheses, backtest, the two parts and the buttons that act on them. */
export function ProposalBox({ proposalId }: { proposalId: string | null | undefined }) {
  const { asOf } = useClock();
  const q = useApi<S["Proposal"]>(proposalId ? `/api/proposals/${proposalId}` : null, { as_of: asOf });
  const [busy, setBusy] = useState<string | null>(null);
  const [err, setErr] = useState<string | null>(null);
  const [rejecting, setRejecting] = useState(false);
  const [reason, setReason] = useState("");
  if (!proposalId) return null;
  if (q.error) return <Box title="proposal"><div className="text-xs font-bold text-accent-red">✗ {String(q.error)}</div></Box>;
  const p = q.data;
  if (!p) return <Box title="proposal"><div className="text-xs text-muted-foreground">… loading</div></Box>;

  const act = async (what: string, path: string, body: object) => {
    setBusy(what);
    setErr(null);
    try {
      await post(`/api/proposals/${p.proposal_id}/${path}`, body);
      setRejecting(false);
      setReason("");
      refresh();
    } catch (e) {
      setErr((e as Error).message);
    } finally {
      setBusy(null);
    }
  };
  const actor = () => getActor() || "unknown";
  const awaiting = (["prevention", "fix"] as const).filter((k) => p[k]?.status === "awaiting_confirmation");
  const canDecide = p.status === "proposed" && p.scoped;
  const m = p.monitoring;

  return (
    <Box
      title="proposal"
      right={
        <span className="inline-flex items-center gap-3">
          <Verdict v={p.status} />
          {p.trace_url && (
            <a href={p.trace_url} target="_blank" rel="noreferrer" className="underline underline-offset-4">
              trace ↗
            </a>
          )}
        </span>
      }
      flush
    >
      <div className="px-3.5 pb-3 pt-2 text-xs">
        {!p.scoped ? (
          <div className="leading-snug text-muted-foreground">
            <span className="mr-2 border border-border px-1.5 py-1 font-semibold leading-none text-foreground">Unscoped</span>
            No pure cut of one or two conditions explains these inputs, so no check is proposed and a person takes over. This is a finding, not an error.
          </div>
        ) : p.scope ? (
          <CutView cut={p.scope} />
        ) : null}
        {p.status !== "proposed" && (
          <div className="mt-3 text-muted-foreground">
            {p.status} by {p.decided_by ?? "unknown"}
            {p.decided_at && ` · ${fmtDt(p.decided_at)}`}
            {p.reject_reason && ` · “${p.reject_reason}”`}
          </div>
        )}
        {(p.alternatives ?? []).length > 0 && (
          <div className="mt-3 text-muted-foreground">
            runner-up cuts: {p.alternatives.map((c) => c.conditions.map(cond).join(" + ")).join(" · ")}
          </div>
        )}
      </div>

      {(p.hypotheses ?? []).length > 0 && (
        <div className="border-t border-border">
          <div className="px-3.5 pb-1 pt-3 text-[10px] uppercase tracking-wide text-muted-foreground">hypotheses</div>
          {p.hypotheses.map((h, n) => (
            <div key={n} className="px-3.5 py-2 text-xs hover:bg-foreground/[0.07]">
              <div className="flex items-baseline gap-3">
                <span className="min-w-0 flex-1 leading-snug">{h.statement}</span>
                <Verdict v={h.verdict} />
              </div>
              {(h.evidence ?? []).map((l, k) => (
                <div key={k} className="mt-1.5 pl-3 leading-snug text-muted-foreground">
                  {l.name} <code className="bg-muted px-1">{l.source_table}</code>
                  {l.query && <> · <code>{l.query}</code></>}
                  {l.result !== undefined && l.result !== null && <> → <code>{JSON.stringify(l.result).slice(0, 160)}</code></>}
                </div>
              ))}
            </div>
          ))}
        </div>
      )}

      {p.check && (
        <div className="border-t border-border px-3.5 py-3 text-xs">
          <div className="mb-2 text-[10px] uppercase tracking-wide text-muted-foreground">proposed check</div>
          <div className="flex flex-wrap items-center gap-x-3 gap-y-1 leading-none">
            <span className="font-semibold">{p.check.name}</span>
            <span className="text-muted-foreground">{p.check.check_id}</span>
            <Verdict v={p.check.status} />
            <span className="ml-auto text-muted-foreground">flags {p.check.fired_count} now</span>
          </div>
          <div className="mt-1.5 text-muted-foreground">
            template <code>{p.check.template}</code> · <code>{JSON.stringify(p.check.params)}</code>
          </div>
        </div>
      )}

      {p.backtest && (
        <div className="border-t border-border px-3.5 py-3">
          <div className="mb-2 text-[10px] uppercase tracking-wide text-muted-foreground">backtest as of {fmtDt(p.backtest.as_of)}</div>
          <dl className="grid grid-cols-3 gap-x-6">
            <Field k="would have caught">{p.backtest.caught}</Field>
            <Field k="false positives">{p.backtest.false_positives}</Field>
            <Field k="average lead">{p.backtest.earliest_catch_lead_hours != null ? `${Math.round(p.backtest.earliest_catch_lead_hours)}h` : "–"}</Field>
          </dl>
        </div>
      )}

      {(p.prevention || p.fix) && (
        <div className="border-t border-border">
          <Part title="prevention" p={p.prevention} />
          <Part title="fix" p={p.fix} />
        </div>
      )}

      {m && (
        <div className="border-t border-border px-3.5 py-3 text-xs">
          <div className="mb-2 flex items-baseline justify-between">
            <span className="text-[10px] uppercase tracking-wide text-muted-foreground">monitoring</span>
            <span>
              {m.days_checked} of {m.days_total} days checked ·{" "}
              <span className={m.breaches > 0 ? "font-bold text-accent-red" : "text-muted-foreground"}>{m.breaches} {m.breaches === 1 ? "breach" : "breaches"}</span>
            </span>
          </div>
          <div className="h-1 bg-muted">
            <div className="h-1 bg-foreground" style={{ width: `${m.days_total ? Math.min(100, (m.days_checked / m.days_total) * 100) : 0}%` }} />
          </div>
        </div>
      )}

      {(canDecide || awaiting.length > 0 || err) && (
        <div className="space-y-2 border-t border-border px-3.5 py-3">
          <div className="flex flex-wrap items-center gap-2">
            {canDecide && (
              <>
                <Button size="sm" disabled={!!busy} onClick={() => act("approve", "approve", { actor: actor() })}>
                  {busy === "approve" ? "… approving" : "approve"}
                </Button>
                <Button size="sm" variant="outline" disabled={!!busy} onClick={() => setRejecting((r) => !r)}>
                  reject
                </Button>
              </>
            )}
            {awaiting.map((k) => (
              <Button key={k} size="sm" variant="outline" disabled={!!busy} onClick={() => act(`confirm-${k}`, "confirm", { actor: actor(), part: k })}>
                {busy === `confirm-${k}` ? "… confirming" : `confirm ${k === "fix" ? "fixed" : "prevention done"}`}
              </Button>
            ))}
          </div>
          {rejecting && (
            <form
              className="flex gap-2"
              onSubmit={(e) => {
                e.preventDefault();
                if (reason.trim()) act("reject", "reject", { actor: actor(), reason: reason.trim() });
              }}
            >
              <input
                autoFocus
                aria-label="reason for rejecting"
                value={reason}
                onChange={(e) => setReason(e.target.value)}
                placeholder="why reject? (required)"
                className="h-8 min-w-0 flex-1 border border-input bg-transparent px-2 text-xs outline-none focus-visible:border-ring"
              />
              <Button type="submit" size="sm" variant="outline" disabled={!reason.trim() || !!busy}>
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
      )}
    </Box>
  );
}
