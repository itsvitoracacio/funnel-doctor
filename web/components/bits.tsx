"use client";

import Link from "next/link";
import type { ReactNode } from "react";
import { useHref, type Async } from "@/lib/hooks";
import type { StepStatus } from "@/lib/api";
import { cn } from "@/lib/utils";
import { Skeleton } from "@/components/ui/skeleton";

/** Internal link that keeps ?as_of= */
export function L({ href, className, children }: { href: string; className?: string; children: ReactNode }) {
  const h = useHref();
  return (
    <Link href={h(href)} className={cn("underline-offset-4 hover:underline", className)}>
      {children}
    </Link>
  );
}

const G: Record<string, [string, string]> = {
  ok: ["✓", "ok"],
  healthy: ["✓", "healthy"],
  sent: ["✓", "sent"],
  resolved: ["✓", "resolved"],
  failed: ["✗", "failed"],
  open: ["✗", "open"],
  pending: ["…", "pending"],
  in_progress: ["…", "in progress"],
  dry_run: ["…", "dry run"],
  acknowledged: ["…", "acknowledged"],
  skipped: ["–", "skipped"],
  pending_fix: ["…", "pending fix"],
  within_window: ["…", "within window"],
  worked: ["✓", "worked"],
  not_applicable: ["–", "not applicable"],
  proposed: ["…", "proposed"],
  approved: ["✓", "approved"],
  rejected: ["✗", "rejected"],
  applied: ["✓", "applied"],
  awaiting_confirmation: ["…", "awaiting confirmation"],
  confirmed: ["✓", "confirmed"],
  supported: ["✓", "supported"],
  refuted: ["✗", "refuted"],
  inconclusive: ["…", "inconclusive"],
  unworked: ["✗", "unworked"],
  excluded: ["–", "expected non-MQL"],
  monitoring: ["…", "monitoring"],
  archived: ["–", "archived"],
  prevention_breach: ["✗", "prevention breach"],
};

/** State = glyph + text. Failure is bold; everything else is plain or muted. */
export function State({ v, glyphOnly }: { v: string; glyphOnly?: boolean }) {
  const [g, t] = G[v] ?? ["·", v];
  const bad = v === "failed" || v === "open";
  const quiet = v === "skipped" || v === "pending" || v === "in_progress" || v === "dry_run" || v === "pending_fix" || v === "archived" || v === "within_window";
  return (
    <span className={cn("whitespace-nowrap", bad && "font-bold text-accent-red", quiet && "text-muted-foreground")} title={t}>
      {g}
      {!glyphOnly && <span className="ml-1">{t}</span>}
    </span>
  );
}

const VERDICT_COLOR: Record<string, string> = {
  healthy: "var(--verdict-ok-text)",
  in_progress: "var(--verdict-wip-text)",
  pending_fix: "var(--verdict-wip-text)",
  failed: "var(--accent-red)",
  open: "var(--accent-red)",
  sent: "var(--verdict-ok-text)",
  dry_run: "var(--verdict-wip-text)",
  acknowledged: "var(--verdict-wip-text)",
  resolved: "var(--verdict-ok-text)",
  ok: "var(--verdict-ok-text)",
  approved: "var(--verdict-ok-text)",
  applied: "var(--verdict-ok-text)",
  confirmed: "var(--verdict-ok-text)",
  supported: "var(--verdict-ok-text)",
  proposed: "var(--verdict-wip-text)",
  awaiting_confirmation: "var(--verdict-wip-text)",
  inconclusive: "var(--muted-foreground)",
  rejected: "var(--accent-red)",
  refuted: "var(--accent-red)",
  pending: "var(--muted-foreground)",
  not_applicable: "var(--muted-foreground)",
  within_window: "var(--verdict-wip-text)",
  worked: "var(--verdict-ok-text)",
  unworked: "var(--accent-red)",
  excluded: "var(--muted-foreground)",
  monitoring: "var(--verdict-wip-text)",
  archived: "var(--muted-foreground)",
};

/** Verdict as a colored dot + word. Color carries the meaning: green healthy, amber in progress, red failed. */
export function Verdict({ v }: { v: string }) {
  const t = G[v]?.[1] ?? v;
  return (
    <span className={cn("inline-flex items-center gap-1.5 whitespace-nowrap leading-none", "")} style={{ color: VERDICT_COLOR[v] }}>
      <span className="size-1.5 rounded-full bg-current" />
      {t}
    </span>
  );
}

export function StepGlyph({ s }: { s: StepStatus | undefined }) {
  return (
    <span className="inline-block w-8 text-center">
      <State v={s ?? "skipped"} glyphOnly />
    </span>
  );
}

/** The breadcrumb names the page; this line only explains it. */
export function Title({ children, sub }: { children: ReactNode; sub?: ReactNode }) {
  return (
    <div className="mb-4">
      <h1 className="sr-only">{children}</h1>
      {sub && <div className="text-xs text-muted-foreground">{sub}</div>}
    </div>
  );
}

export function H2({ children, right }: { children: ReactNode; right?: ReactNode }) {
  return (
    <div className="mb-2 mt-8 flex items-baseline justify-between">
      <h2 className="text-sm font-semibold">{children}</h2>
      {right && <div className="text-xs text-muted-foreground">{right}</div>}
    </div>
  );
}

export const Muted = ({ children }: { children: ReactNode }) => (
  <span className="text-muted-foreground">{children}</span>
);

/** Loading, error and empty states for one request. */
export function Load<T>({
  q,
  empty,
  isEmpty,
  rows = 4,
  children,
}: {
  q: Async<T>;
  empty?: string;
  isEmpty?: (d: T) => boolean;
  rows?: number;
  children: (d: T) => ReactNode;
}) {
  if (q.error)
    return (
      <div role="alert" className="py-3 text-sm">
        <span className="font-bold text-accent-red">✗ error</span> <span className="break-all">{q.error}</span>{" "}
        <button className="underline underline-offset-4" onClick={q.reload}>
          retry
        </button>
      </div>
    );
  if (q.loading || q.data === null)
    return (
      <div className="space-y-2 py-2" aria-busy="true" aria-label="loading">
        {Array.from({ length: rows }).map((_, i) => (
          <Skeleton key={i} className="h-4 w-full rounded-sm" />
        ))}
      </div>
    );
  if (isEmpty?.(q.data)) return <div className="py-3 text-muted-foreground">– {empty ?? "nothing here"}</div>;
  return <>{children(q.data)}</>;
}

export function Kv({ k, children }: { k: string; children: ReactNode }) {
  return (
    <div className="flex gap-3">
      <dt className="w-28 shrink-0 text-muted-foreground">{k}</dt>
      <dd className="min-w-0 break-words">{children}</dd>
    </div>
  );
}

/** Small uppercase section label used in side panels and detail pages. */
export function Label({ children, right }: { children: ReactNode; right?: ReactNode }) {
  return (
    <div className="mb-2.5 mt-7 flex items-baseline justify-between text-xs font-semibold uppercase tracking-wider text-foreground">
      <h3>{children}</h3>
      {right && <span className="font-normal normal-case tracking-normal">{right}</span>}
    </div>
  );
}

/** A bordered section with its title inside. `flush` lets rows run edge to edge (for hover backgrounds). */
export function Box({ title, right, flush, children }: { title: string; right?: ReactNode; flush?: boolean; children: ReactNode }) {
  return (
    <section className="mt-7 border border-border">
      <div className={cn("flex items-baseline justify-between px-3.5 pt-3.5", "pb-3")}>
        <h3 className="text-xs font-semibold uppercase tracking-wider text-foreground">{title}</h3>
        {right && <span className="text-xs text-muted-foreground">{right}</span>}
      </div>
      <div className={flush ? "pb-2" : "px-3.5 pb-3.5"}>{children}</div>
    </section>
  );
}

export type KvRow = { label: string; value: React.ReactNode; from?: string };

/** Two columns: label on the left, value on the right. A row with `from` was read from another table: its label and value are muted and the source (table.column) sits under the label. An empty value is a dash. */
export function KeyValues({ rows }: { rows: KvRow[] }) {
  return (
    <dl className="grid grid-cols-[11rem_minmax(0,1fr)] gap-x-6 gap-y-2.5 text-xs">
      {rows.map((r) => {
        const empty = r.value == null || r.value === "";
        return (
          <div key={r.label} className="contents">
            <dt className={r.from ? "text-muted-foreground" : "font-semibold"}>
              {r.label}
              {r.from && <div className="mt-0.5 font-mono text-[10px] font-normal leading-none">{r.from}</div>}
            </dt>
            <dd className={cn("min-w-0 break-words", (r.from || empty) && "text-muted-foreground")} title={empty ? "value not returned by the API" : undefined}>
              {empty ? "–" : r.value}
            </dd>
          </div>
        );
      })}
    </dl>
  );
}
