"use client";

import { useEffect, useState } from "react";
import { useApi, useClock, useQueryState } from "@/lib/hooks";
import { STEPS, isPendingFix, type S } from "@/lib/api";
import { fmtDt } from "@/lib/time";
import { L, Load, Muted, State, StepGlyph, Title } from "@/components/bits";
import { IncidentStrip } from "@/components/incident-strip";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select";

const LIMIT = 25;
const ALL = "all";

function Filter({ label, value, onChange, options }: { label: string; value: string; onChange: (v: string) => void; options: string[] }) {
  return (
    <Select value={value || ALL} onValueChange={(v) => onChange(v === ALL ? "" : v)}>
      <SelectTrigger size="sm" aria-label={label} className="h-7 min-w-28 text-xs">
        <SelectValue />
      </SelectTrigger>
      <SelectContent>
        <SelectItem value={ALL}>{label}: all</SelectItem>
        {options.map((o) => (
          <SelectItem key={o} value={o}>
            {label}: {o}
          </SelectItem>
        ))}
      </SelectContent>
    </Select>
  );
}

export default function Monitor() {
  const { asOf } = useClock();
  const qs = useQueryState();
  const verdict = qs.get("verdict") ?? "";
  const step = qs.get("step") ?? "";
  const cause = qs.get("cause") ?? "";
  const text = qs.get("q") ?? "";
  const offset = Number(qs.get("offset") ?? 0) || 0;
  const [draft, setDraft] = useState(text);
  useEffect(() => {
    if (draft === text) return;
    const t = setTimeout(() => qs.set({ q: draft, offset: null }), 350);
    return () => clearTimeout(t);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [draft]);

  const ev = useApi<S["EventsPage"]>("/api/events", {
    as_of: asOf,
    verdict,
    step,
    cause_id: cause,
    q: text,
    offset,
    limit: LIMIT,
  });
  const causes = useApi<S["EventsPage"]>("/api/events", { as_of: asOf, verdict: "failed", limit: 200 });
  const causeIds = [...new Set((causes.data?.items ?? []).map((e) => e.cause_id).filter((c): c is string => !!c))].sort();
  const set = (k: string) => (v: string) => qs.set({ [k]: v, offset: null });

  return (
    <>
      <Title sub="every input, newest first, checked at six steps">monitor</Title>
      <IncidentStrip />
      <div className="mb-3 flex flex-wrap items-center gap-2">
        <Filter label="verdict" value={verdict} onChange={set("verdict")} options={["failed", "in_progress", "healthy"]} />
        <Filter label="step" value={step} onChange={set("step")} options={STEPS.map((s) => s.id)} />
        <Filter label="cause" value={cause} onChange={set("cause")} options={causeIds} />
        <Input
          aria-label="search"
          placeholder="search email, account, id…"
          value={draft}
          onChange={(e) => setDraft(e.target.value)}
          className="h-7 w-56 text-xs md:text-xs"
        />
        {(verdict || step || cause || text) && (
          <Button variant="ghost" size="xs" onClick={() => {
              setDraft("");
              qs.set({ verdict: null, step: null, cause: null, q: null, offset: null });
            }}>
            clear
          </Button>
        )}
      </div>
      <Load q={ev} rows={8} empty="no inputs match these filters" isEmpty={(d) => d.items.length === 0}>
        {(d) => (
          <>
            <div className="overflow-x-auto">
              <table className="w-full min-w-[760px] text-left">
                <thead className="text-xs text-muted-foreground">
                  <tr>
                    <th className="py-1 pr-3 font-normal">time (utc, 2026)</th>
                    <th className="pr-3 font-normal">input</th>
                    <th className="pr-3 font-normal">account</th>
                    <th className="pr-3 font-normal">
                      <span className="flex">
                        {STEPS.map((s) => (
                          <span key={s.id} className="w-8 text-center" title={s.id}>
                            {s.short}
                          </span>
                        ))}
                      </span>
                    </th>
                    <th className="pr-3 font-normal">verdict</th>
                    <th className="pr-3 font-normal">cause</th>
                    <th className="font-normal">incident</th>
                  </tr>
                </thead>
                <tbody>
                  {d.items.map((e) => (
                    <tr key={e.item_id} className="align-baseline hover:bg-muted/50">
                      <td className="whitespace-nowrap py-1 pr-3 text-muted-foreground">{fmtDt(e.timestamp).slice(5)}</td>
                      <td className="whitespace-nowrap pr-3">
                        <L href={`/events/${encodeURIComponent(e.item_id)}`} className="font-semibold">
                          {e.item_id}
                        </L>{" "}
                        <Muted>{e.item_type === "list_import" ? "import" : (e.form_name ?? e.form_id ?? "form")}</Muted>
                      </td>
                      <td className="max-w-44 truncate pr-3">{e.account_name ?? <Muted>–</Muted>}</td>
                      <td className="whitespace-nowrap pr-3">
                        {STEPS.map((s) => (
                          <StepGlyph key={s.id} s={e.steps[s.id]} />
                        ))}
                      </td>
                      <td className="pr-3">
                        <State v={isPendingFix(e) ? "pending_fix" : e.verdict} />
                      </td>
                      <td className="whitespace-nowrap pr-3">{e.cause_id?.replace("generic:", "gen:") ?? <Muted>–</Muted>}</td>
                      <td className="whitespace-nowrap">{e.incident_id ? <L href={`/incidents/${e.incident_id}`}>{e.incident_id.replace("INC-", "").replace("generic-", "gen-")}</L> : <Muted>–</Muted>}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
            <div className="mt-3 flex items-center gap-3 text-xs text-muted-foreground">
              <Button variant="ghost" size="xs" disabled={offset <= 0} onClick={() => qs.set({ offset: String(Math.max(0, offset - LIMIT)) })}>
                ◂ prev
              </Button>
              <span>
                {d.offset + 1}–{d.offset + d.items.length} of {d.total}
              </span>
              <Button variant="ghost" size="xs" disabled={offset + LIMIT >= d.total} onClick={() => qs.set({ offset: String(offset + LIMIT) })}>
                next ▸
              </Button>
            </div>
          </>
        )}
      </Load>
    </>
  );
}
