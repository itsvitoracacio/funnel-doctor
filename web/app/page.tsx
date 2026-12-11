"use client";

import { useState } from "react";
import { RefreshCw, Download, X } from "lucide-react";
import { api, refresh, STEPS, type S } from "@/lib/api";
import { useApi, useClock, useQueryState } from "@/lib/hooks";
import { fmtDt } from "@/lib/time";
import { Load, Muted, Verdict } from "@/components/bits";
import { ActivityChart } from "@/components/activity-chart";
import { EventSheet } from "@/components/detail-sheets";
import { TopActions } from "@/components/shell";
import { Button } from "@/components/ui/button";
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select";

const LIMIT = 25;
const ALL = "all";

const SHOWN: Record<string, string> = { in_progress: "within window" };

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
            {label}: {SHOWN[o] ?? o}
          </SelectItem>
        ))}
      </SelectContent>
    </Select>
  );
}

const csv = (v: unknown) => `"${String(v ?? "").replace(/"/g, '""')}"`;

export default function Monitor() {
  const { asOf } = useClock();
  const qs = useQueryState();
  const verdict = qs.get("verdict") ?? "";
  const step = qs.get("step") ?? "";
  const cause = qs.get("cause") ?? "";
  const text = qs.get("q") ?? "";
  const day = qs.get("day") ?? "";
  const selected = qs.get("event");
  const offset = Number(qs.get("offset") ?? 0) || 0;
  const [exporting, setExporting] = useState(false);

  const filters = { as_of: asOf, verdict, step, cause_id: cause, q: text, day };
  const ev = useApi<S["EventsPage"]>("/api/events", { ...filters, offset, limit: LIMIT });
  const causes = useApi<S["EventsPage"]>("/api/events", { as_of: asOf, verdict: "failed", limit: 200 });
  const causeIds = [...new Set((causes.data?.items ?? []).map((e) => e.cause_id).filter((c): c is string => !!c))].sort();
  const set = (k: string) => (v: string) => qs.set({ [k]: v, offset: null });
  const anyFilter = verdict || step || cause || text || day;

  const exportCsv = async () => {
    setExporting(true);
    try {
      const rows: S["EventSummary"][] = [];
      for (let o = 0; o < 5000; o += 200) {
        const p = await api<S["EventsPage"]>("/api/events", { ...filters, offset: o, limit: 200 });
        rows.push(...p.items);
        if (rows.length >= p.total) break;
      }
      const head = ["item_id", "timestamp", "contact", "health", "outcome", "form", "failed_step", "cause", "priority", "assigned_to", "incident", ...STEPS.map((s) => s.id)];
      const body = rows.map((e) =>
        [e.item_id, e.timestamp, e.contact_email ?? e.contact_id, e.health, e.outcome, e.form_name ?? e.form_id, e.failed_step, e.cause_id, e.priority, e.assigned_to, e.incident_id, ...STEPS.map((s) => e.steps[s.id])].map(csv).join(","),
      );
      const url = URL.createObjectURL(new Blob([[head.join(","), ...body].join("\n")], { type: "text/csv" }));
      const a = Object.assign(document.createElement("a"), { href: url, download: `inputs${day ? `-${day}` : ""}.csv` });
      a.click();
      URL.revokeObjectURL(url);
    } finally {
      setExporting(false);
    }
  };

  const open = (id: string) => qs.set({ event: id }, { push: true });

  return (
    <>
      <TopActions>
        <Button size="sm" variant="outline" onClick={refresh} aria-label="refresh">
          <RefreshCw className="size-3.5" />
          <span className="hidden sm:inline">refresh</span>
        </Button>
        <Button size="sm" variant="outline" onClick={exportCsv} disabled={exporting} aria-label="export csv">
          <Download className="size-3.5" />
          <span className="hidden sm:inline">{exporting ? "exporting…" : "export"}</span>
        </Button>
      </TopActions>

      <ActivityChart day={day} onDay={(d) => qs.set({ day: d, offset: null })} />

      <div className="mb-2 mt-5 flex flex-wrap items-center gap-2">
        <Filter label="verdict" value={verdict} onChange={set("verdict")} options={["failed", "in_progress", "healthy"]} />
        <Filter label="step" value={step} onChange={set("step")} options={STEPS.map((s) => s.id)} />
        <Filter label="cause" value={cause} onChange={set("cause")} options={causeIds} />
        {day && (
          <Button variant="outline" size="xs" onClick={() => qs.set({ day: null, offset: null })}>
            day {day} <X className="size-3" />
          </Button>
        )}
        {anyFilter && (
          <Button variant="ghost" size="xs" onClick={() => qs.set({ verdict: null, step: null, cause: null, q: null, day: null, offset: null })}>
            clear
          </Button>
        )}
      </div>

      <Load q={ev} rows={8} empty="no inputs match these filters" isEmpty={(d) => d.items.length === 0}>
        {(d) => (
          <>
            <div className="overflow-x-auto">
              <table className="w-full min-w-[900px] text-left">
                <thead className="text-xs uppercase tracking-wide text-muted-foreground">
                  <tr>
                    {["time", "input", "contact id", "priority", "health", "outcome", "failed step", "cause"].map((h) => (
                      <th key={h} className="whitespace-nowrap px-4 py-2 font-normal">
                        {h}
                      </th>
                    ))}
                  </tr>
                </thead>
                <tbody>
                  {d.items.map((e) => (
                    <tr
                      key={e.item_id}
                      tabIndex={0}
                      onClick={() => open(e.item_id)}
                      onKeyDown={(k) => k.key === "Enter" && open(e.item_id)}
                      className={`cursor-pointer align-middle hover:bg-muted/50 focus-visible:bg-muted/50 focus-visible:outline-none ${selected === e.item_id ? "bg-muted" : ""}`}
                    >
                      <td className="w-44 whitespace-nowrap px-4 py-3 text-muted-foreground">{fmtDt(e.timestamp)}</td>
                      <td className="whitespace-nowrap px-4 font-semibold">{e.item_id}</td>
                      <td className="whitespace-nowrap px-4">{e.contact_id}</td>
                      <td className="px-4">{e.priority ?? <Muted>–</Muted>}</td>
                      <td className="px-4">
                        <Verdict v={e.health} />
                      </td>
                      <td className="px-4">
                        <Verdict v={e.outcome} />
                      </td>
                      <td className="whitespace-nowrap px-4">{e.failed_step ?? <Muted>–</Muted>}</td>
                      <td className="whitespace-nowrap px-4">{e.cause_id?.replace("generic:", "gen:") ?? <Muted>–</Muted>}</td>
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
      <EventSheet />
    </>
  );
}
