"use client";

import { useState } from "react";
import { useApi, useClock } from "@/lib/hooks";
import { isPendingFix, STEP_LABEL, stepLabel, type S } from "@/lib/api";
import { fmtDt } from "@/lib/time";
import { KeyValues, L, Label, Load, Muted, Verdict, type KvRow } from "@/components/bits";
import { Tooltip, TooltipContent, TooltipTrigger } from "@/components/ui/tooltip";
import { cn } from "@/lib/utils";

type Step = S["StepResult"];

/** A captured input is the precondition for being listed at all, so the capture step is never shown. */
const shown = (e: S["EventDetail"]) => e.steps_detail.filter((s) => s.step !== "capture");
/** Steps that have not happened yet have nothing to trace. */
const happened = (s: Step) => s.status === "ok" || s.status === "failed";

const dotCls = (st: Step["status"]) =>
  st === "ok" ? "bg-foreground" : st === "failed" ? "bg-accent-red" : "border border-muted-foreground bg-background";

export type Dot = { id: string; label: string; status: "ok" | "failed" | "pending" | "skipped"; title?: string };

/** One line of dots: solid = done, red and pulsing = failed, hollow = not reached. Click a dot to act on it. */
export function Dots({ items, onPick }: { items: Dot[]; onPick?: (id: string) => void }) {
  return (
    <div className="flex">
      {items.map((s, n) => (
        <button
          key={s.id}
          type="button"
          onClick={() => onPick?.(s.id)}
          className="relative flex flex-1 flex-col items-center gap-1.5 text-center"
          title={s.title ?? `${s.label}: ${s.status}`}
        >
          {n < items.length - 1 && <span className={cn("absolute left-1/2 top-[7px] h-px w-full", s.status === "ok" ? "bg-foreground" : "bg-border")} />}
          <span className="relative z-10 flex size-3.5 items-center justify-center">
            {s.status === "failed" && <span className="absolute inset-0 animate-[ring-out_1.6s_ease-out_infinite] rounded-full bg-accent-red/40 motion-reduce:animate-none" />}
            <span className={cn("relative size-3 rounded-full", dotCls(s.status))} />
          </span>
          <span className={cn("text-[11px] leading-tight", s.status === "failed" ? "font-bold text-accent-red" : "text-muted-foreground")}>{s.label}</span>
        </button>
      ))}
    </div>
  );
}

const NAME = STEP_LABEL;

type Node = { d: number; text: React.ReactNode; err?: boolean; bare?: boolean };

const first = (l?: S["Lookup"]) => {
  const r = l?.result;
  return Array.isArray(r) && r.length ? (r[0] as Record<string, unknown>) : undefined;
};
const find = (s: Step, table: string) => (s.lookups ?? []).find((l) => l.source_table === table);
const code = (v: unknown) => <code className="border border-border bg-background px-1 py-0.5">{String(v ?? "–")}</code>;

const shownValue = (k: string, v: unknown) => (/(timestamp|_at)$/.test(k) && typeof v === "string" ? fmtDt(v) : String(v));

type Col = { name: string; from?: string };

/** Every column of the record a step created, with its value, one per line, always in the same order.
 *  A column copied from another table names that table and column. */
function Fields({ cols, vals }: { cols: Col[]; vals: Record<string, unknown> }) {
  return (
    <dl className="space-y-1">
      {cols.map((c) => (
        <div key={c.name} className="flex gap-3">
          <dt className="w-40 shrink-0 text-muted-foreground">{c.name}</dt>
          <dd className="min-w-0 break-words">
            {vals[c.name] == null ? <span className="text-muted-foreground" title="value not returned by the API">–</span> : shownValue(c.name, vals[c.name])}
            {c.from && <span className="ml-2 text-muted-foreground">{c.from}</span>}
          </dd>
        </div>
      ))}
    </dl>
  );
}

const MQL_COLS = (form: boolean): Col[] => {
  const fs = (c: string) => (form ? `form_submissions.${c}` : undefined);
  return [
    { name: "mql_id" },
    { name: "mql_timestamp" },
    { name: "priority" },
    { name: "status_today" },
    { name: "contact_id", from: fs("contact_id") },
    { name: "trigger_form_id", from: fs("form_id") },
    { name: "trigger_submission_id", from: fs("submission_id") },
    { name: "source", from: fs("source") },
    { name: "owner_at_mql", from: "accounts.ad_owner" },
    { name: "current_owner", from: "accounts.ad_owner" },
  ];
};
const ROUTING_COLS: Col[] = [
  { name: "routing_id" },
  { name: "mql_id" },
  { name: "assigned_at" },
  { name: "assigned_by" },
  { name: "reason" },
  { name: "assigned_to", from: "accounts.ad_owner" },
];

/** What the step did, in order: each read of another table, then the event it produced, indented by dependency. */
function traceOf(e: S["EventDetail"], s: Step): Node[] {
  const out: Node[] = [];
  const fail = s.status === "failed" && s.reason ? s.reason : null;
  const err = (d: number) => fail && out.push({ d, text: fail, err: true });
  if (s.step === "mql_created") {
    const m = first(find(s, "mql_events"));
    out.push({ d: 0, text: <>Submission {code(e.item_id)} matched with contact {code(e.contact_id)} on {code("contact_id")}.</> });
    out.push({ d: 1, text: <>Read {code("first_name")} and {code("last_name")} from the contact.</> });
    out.push({ d: 0, text: <>MQL creation event{m ? <> {code(m.mql_id)}</> : null}.</> });
    if (m) {
      const v = { ...m, mql_id: e.mql_id, priority: e.priority, contact_id: e.contact_id, trigger_form_id: e.form_id, trigger_submission_id: e.item_type === "form_submission" ? e.item_id : undefined };
      out.push({ d: 1, bare: true, text: <Fields cols={MQL_COLS(e.item_type === "form_submission")} vals={v} /> });
    }
    err(1);
  } else if (s.step === "routed") {
    const r = first(find(s, "routing_log"));
    out.push({ d: 0, text: <>Contact {code(e.contact_id)} matched with account {code(e.account_id)} on {code("account_id")}.</> });
    out.push({ d: 1, text: <>Read {code("ad_owner")} from the account.</> });
    out.push({ d: 0, text: <>Routing event{r ? <> to {code(r.assigned_to)}</> : null}.</> });
    if (r) {
      const v = { ...r, mql_id: e.mql_id };
      out.push({ d: 1, bare: true, text: <Fields cols={ROUTING_COLS} vals={v} /> });
    }
    err(2);
  } else if (s.step === "notified") {
    const n = first(find(s, "notifications_log"));
    out.push({ d: 0, text: <>Notification event{n ? <> to {code(n.channel)}</> : null}.</> });
    if (n) out.push({ d: 1, text: <>Notification log: {code(`recipient ${n.recipient}`)} {code(`delivered ${n.delivered}`)}</> });
    err(2);
  } else if (s.step === "sales_activity") {
    const a = find(s, "ad_activity");
    out.push({ d: 0, text: <>Activity of contact {code(e.contact_id)} looked up in the response window.</> });
    out.push({ d: 1, text: <>{Array.isArray(a?.result) ? a.result.length : 0} activity rows found.</> });
    err(1);
  } else if (s.step === "status_updated") {
    const h = first(find(s, "mql_status_history"));
    out.push({ d: 0, text: <>Status history of MQL {code(e.mql_id)} looked up.</> });
    out.push({ d: 1, text: h ? <>First change off MQL: {code(h.new_status)} by {code(h.changed_by_user)}.</> : <>No change off MQL yet.</> });
    err(1);
  } else {
    for (const l of s.lookups ?? []) out.push({ d: 0, text: <>{l.name} {code(l.source_table)}</> });
    err(1);
  }
  return out;
}

/** Each top-level node with the nodes under it, so a whole group highlights on hover. */
const groupsOf = (nodes: Node[]) =>
  nodes.reduce<Node[][]>((g, n) => {
    if (n.d === 0 || !g.length) g.push([n]);
    else g[g.length - 1].push(n);
    return g;
  }, []);

/** A step as a trace row: name (with a Failed tag when it failed) and time; expands to what the step did. */
function TraceStep({ e, s, n, open, onToggle }: { e: S["EventDetail"]; s: Step; n: number; open: boolean; onToggle: () => void }) {
  const failed = s.status === "failed";
  return (
    <div id={`step-${s.step}`} className="border-b border-border/60 last:border-0">
      <button type="button" onClick={onToggle} className="flex w-full items-center gap-2 px-3 py-2.5 text-left hover:bg-hover">
        <span className="w-3 shrink-0 text-xs text-muted-foreground">{open ? "▾" : "▸"}</span>
        <span className={cn("text-[13px]", failed ? "font-bold text-accent-red" : "font-semibold")}>
          {n + 1}. {NAME[s.step] ?? s.label}
        </span>
        {failed && <span className="rounded-none border border-accent-red/60 bg-accent-red/10 px-1.5 py-0.5 text-[10px] font-bold uppercase leading-none text-accent-red">failed</span>}
        {s.at && <span className="ml-auto text-xs text-muted-foreground">{fmtDt(s.at).slice(11)}</span>}
      </button>
      {open && (
        <div className="pb-3">
          {groupsOf(traceOf(e, s)).map((g, gi) => (
            <div key={gi} className={cn("ml-9 mr-3 px-2 py-2 hover:bg-hover", gi > 0 && "mt-0.5")}>
              {g.map((x, i) => (
                <div
                  key={i}
                  style={{ marginLeft: x.d * 20, marginTop: i === 0 ? 0 : 8 }}
                  className={cn("text-xs leading-snug", x.err && "rounded-none border border-accent-red/30 bg-accent-red/10 px-2 py-1 text-accent-red")}
                >
                  {x.d > 0 && !x.err && !x.bare && <span className="mr-1.5 text-muted-foreground">↳</span>}
                  {x.text}
                </div>
              ))}
            </div>
          ))}
        </div>
      )}
    </div>
  );
}

export function useEvent(id: string | null) {
  const { asOf } = useClock();
  return useApi<S["EventDetail"]>(id ? `/api/events/${encodeURIComponent(id)}` : null, { as_of: asOf });
}

export function When({ k, v, sub }: { k: string; v: React.ReactNode; sub?: React.ReactNode }) {
  return (
    <div className="whitespace-nowrap">
      <div className="text-[10px] uppercase leading-none tracking-wide text-muted-foreground">{k}</div>
      <div className="mt-1.5 text-xs leading-none tabular-nums">{v}</div>
      {sub !== undefined && <div className="mt-1.5 text-[11px] leading-none text-muted-foreground">{sub}</div>}
    </div>
  );
}

export function Field({ k, children }: { k: string; children: React.ReactNode }) {
  return (
    <div className="min-w-0">
      <dt className="text-[10px] uppercase tracking-wide text-muted-foreground">{k}</dt>
      <dd className="mt-0.5 text-xs">{children}</dd>
    </div>
  );
}

/** Click to copy. The tooltip says what a click does; a "copied!" confirmation appears next to the value. */
export function Copy({ value, children }: { value: string; children?: React.ReactNode }) {
  const [done, setDone] = useState(false);
  return (
    <>
      <Tooltip>
        <TooltipTrigger asChild>
          <button
            type="button"
            onClick={() => {
              navigator.clipboard?.writeText(value);
              setDone(true);
              setTimeout(() => setDone(false), 1500);
            }}
            className="-mx-1 px-1 text-left hover:bg-hover"
          >
            {children ?? value}
          </button>
        </TooltipTrigger>
        <TooltipContent>click to copy</TooltipContent>
      </Tooltip>
      {done && <span className="ml-1.5 text-xs font-semibold" style={{ color: "var(--verdict-ok-text)" }}>copied!</span>}
    </>
  );
}

/** The row's own values first, then each value read from another table (muted, with its source). A field the API does not return is a dash. */
function rowFields(e: S["EventDetail"]): KvRow[] {
  const lk = (step: string, table: string) => first(find(e.steps_detail.find((s) => s.step === step) ?? ({ lookups: [] } as unknown as Step), table));
  const m = lk("mql_created", "mql_events");
  const r = lk("routed", "routing_log");
  const t = (v: unknown) => (typeof v === "string" ? fmtDt(v) : (v as React.ReactNode));
  return [
    { label: "item id", value: e.item_id },
    { label: "item type", value: e.item_type === "form_submission" ? "form submission" : "list import" },
    { label: "received", value: fmtDt(e.timestamp) },
    { label: "window ends", value: e.window_end ? fmtDt(e.window_end) : null },
    { label: "contact id", value: e.contact_id },
    { label: "priority", value: e.priority },
    { label: "health", value: e.health },
    { label: "outcome", value: e.outcome },
    { label: "failed step", value: e.failed_step ? stepLabel(e.failed_step) : null },
    { label: "cause", value: e.cause_id },
    { label: "incident", value: e.incident_id },
    { label: "email", from: "contacts.email", value: e.contact_email },
    { label: "first name", from: "contacts.first_name", value: null },
    { label: "last name", from: "contacts.last_name", value: null },
    { label: "account id", from: "contacts.account_id (matched on contact id)", value: e.account_id },
    { label: "account name", from: "accounts.name", value: e.account_name },
    { label: "current owner", from: "accounts.ad_owner", value: m?.current_owner as string | undefined },
    { label: "form id", from: "form_submissions.form_id", value: e.form_id },
    { label: "form name", from: "forms.name", value: e.form_name },
    { label: "source", from: "form_submissions.source", value: m?.source as string | undefined },
    { label: "mql id", from: "mql_events.mql_id", value: e.mql_id },
    { label: "mql time", from: "mql_events.mql_timestamp", value: t(m?.mql_timestamp) },
    { label: "owner at mql", from: "accounts.ad_owner", value: m?.owner_at_mql as string | undefined },
    { label: "status today", from: "mql_events.status_today", value: m?.status_today as string | undefined },
    { label: "assigned to", from: "routing_log.assigned_to", value: e.assigned_to },
    { label: "assigned at", from: "routing_log.assigned_at", value: t(r?.assigned_at) },
    { label: "assigned by", from: "routing_log.assigned_by", value: r?.assigned_by as string | undefined },
  ];
}

/** Heading: id, priority, verdict, incident label; then when it arrived and when its window ends. No line-height anywhere, so every part centers on one axis. */
export function EventHeader({ e }: { e: S["EventDetail"] }) {
  return (
    <div className="space-y-7">
      <div className="flex flex-wrap items-center gap-x-3 gap-y-2 leading-none">
        <div className="text-base font-semibold leading-none">{e.item_id}</div>
        {e.priority && <span className="border border-border px-1.5 py-1 text-xs font-semibold leading-none">{e.priority}</span>}
        <span className="text-xs leading-none">
          <Verdict v={e.health} />
        </span>
        <span className="text-xs leading-none">
          <Verdict v={e.outcome} />
        </span>
        {e.incident_id && (
          <L
            href={`/incidents?incident=${encodeURIComponent(e.incident_id)}`}
            className="rounded-none border border-accent-red bg-accent-red/10 px-1.5 py-1 text-xs font-semibold leading-none text-accent-red no-underline hover:bg-accent-red/20 hover:no-underline"
          >
            {e.incident_id}
          </L>
        )}
      </div>
      <div className="flex items-end gap-10">
        <When k="received" v={fmtDt(e.timestamp)} />
        <When k="window ends" v={fmtDt(e.window_end)} />
      </div>
    </div>
  );
}

function SectionTitle({ children }: { children: React.ReactNode }) {
  return <h3 className="mb-3 text-xs font-semibold uppercase tracking-wider text-foreground">{children}</h3>;
}

/** Every field of the row, the checkpoint line, then the step trace. */
export function EventBody({ e }: { e: S["EventDetail"] }) {
  const steps = shown(e);
  const [open, setOpen] = useState<Set<string>>(() => new Set(steps.filter((s) => s.status === "failed").map((s) => s.step)));
  const trace = steps.filter(happened);
  const toggle = (id: string) =>
    setOpen((o) => {
      const n = new Set(o);
      if (!n.delete(id)) n.add(id);
      return n;
    });
  const pick = (id: string) => {
    const opening = !open.has(id);
    toggle(id);
    if (opening) requestAnimationFrame(() => document.getElementById(`step-${id}`)?.scrollIntoView({ block: "nearest", behavior: "smooth" }));
  };
  return (
    <>
      {isPendingFix(e) && (
        <div className="mt-3 text-xs text-muted-foreground">
          a seller logged activity, but the status was not moved. The work happened; the record needs fixing. Not an alert.
        </div>
      )}
      <div className="mt-7 border border-border p-3.5">
        <SectionTitle>row</SectionTitle>
        <KeyValues rows={rowFields(e)} />
      </div>
      <Label>progress</Label>
      <Dots items={steps.map((x) => ({ id: x.step, label: stepLabel(x.step), status: x.status }))} onPick={(id) => steps.find((x) => x.step === id && happened(x)) && pick(id)} />
      <div className="mt-7 border border-border">
        <div className="px-3.5 pb-1 pt-3.5">
          <SectionTitle>trace</SectionTitle>
        </div>
        {trace.length === 0 && <Muted>no step has happened yet</Muted>}
        {trace.map((s, n) => (
          <TraceStep key={s.step} e={e} s={s} n={n} open={open.has(s.step)} onToggle={() => toggle(s.step)} />
        ))}
      </div>
      <ChecksBox checks={e.check_results ?? []} />
    </>
  );
}

/** Checks added by approved proposals, evaluated on this input too (also on inputs older than the check). Empty until a check exists. */
function ChecksBox({ checks }: { checks: S["CheckResult"][] }) {
  if (checks.length === 0) return null;
  const order = (c: S["CheckResult"]) => (c.status === "failed" ? 0 : c.status === "ok" ? 1 : 2);
  const sorted = [...checks].sort((a, b) => order(a) - order(b));
  return (
    <div className="mt-7 border border-border">
      <div className="flex items-baseline justify-between px-3.5 pb-1 pt-3.5">
        <SectionTitle>checks</SectionTitle>
        <span className="text-xs text-muted-foreground">
          {checks.filter((c) => c.status === "failed").length} failed of {checks.length}
        </span>
      </div>
      {sorted.map((c) => (
        <div key={c.check_id} className="px-3.5 py-2.5 text-xs hover:bg-hover">
          <div className="flex flex-wrap items-center gap-x-3 gap-y-1 leading-none">
            <span className="font-semibold">{c.name}</span>
            <span className="text-muted-foreground">{c.check_id}</span>
            <Verdict v={c.status} />
            <span className="ml-auto text-muted-foreground">live since {fmtDt(c.active_from)}</span>
          </div>
          {c.reason && (
            <div className={cn("mt-2", c.status === "failed" ? "border border-accent-red/30 bg-accent-red/10 px-2 py-1 text-accent-red" : "text-muted-foreground")}>{c.reason}</div>
          )}
          {(c.lookups ?? []).map((l, n) => (
            <div key={n} className="mt-2 pl-3 leading-snug">
              <div>
                {l.name} <code className="bg-muted px-1">{l.source_table}</code>
              </div>
              <div className="mt-0.5 text-muted-foreground">
                {l.query && <code>{l.query}</code>}
                {l.result !== undefined && l.result !== null && <> → <code>{JSON.stringify(l.result).slice(0, 200)}</code></>}
                {l.note && <> · {l.note}</>}
              </div>
            </div>
          ))}
        </div>
      ))}
    </div>
  );
}

export function EventLoaded({ id, children }: { id: string; children: (e: S["EventDetail"]) => React.ReactNode }) {
  const q = useEvent(id);
  return (
    <Load q={q} rows={8}>
      {children}
    </Load>
  );
}
