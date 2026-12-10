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
};

/** State = glyph + text. Failure is bold; everything else is plain or muted. */
export function State({ v, glyphOnly }: { v: string; glyphOnly?: boolean }) {
  const [g, t] = G[v] ?? ["·", v];
  const bad = v === "failed" || v === "open";
  const quiet = v === "skipped" || v === "pending" || v === "in_progress" || v === "dry_run" || v === "pending_fix";
  return (
    <span className={cn("whitespace-nowrap", bad && "font-bold text-accent-red", quiet && "text-muted-foreground")} title={t}>
      {g}
      {!glyphOnly && <span className="ml-1">{t}</span>}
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

export function Title({ children, sub }: { children: ReactNode; sub?: ReactNode }) {
  return (
    <div className="mb-4">
      <h1 className="text-lg font-semibold tracking-tight">{children}</h1>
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
