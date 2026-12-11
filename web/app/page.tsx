"use client";

import { useEffect, useState } from "react";
import { X } from "lucide-react";
import { api, STEPS, stepLabel, type S } from "@/lib/api";
import { useClock, useQueryState, type Async } from "@/lib/hooks";
import { fmtDt } from "@/lib/time";
import { Load, Muted, Verdict } from "@/components/bits";
import { ActivityChart } from "@/components/activity-chart";
import { EventSheet } from "@/components/detail-sheets";
import { HeaderFilter, csvParam, type Opt } from "@/components/header-filter";
import { Button } from "@/components/ui/button";

const PRIORITIES: Opt[] = [{ v: "P1", label: "P1" }, { v: "P2", label: "P2" }];
const HEALTH: Opt[] = [{ v: "healthy", label: "healthy" }, { v: "failed", label: "failed" }];
const OUTCOME: Opt[] = [
  { v: "within_window", label: "within window" },
  { v: "worked", label: "worked" },
  { v: "unworked", label: "unworked" },
];
const FSTEPS: Opt[] = STEPS.filter((s) => s.id !== "capture").map((s) => ({ v: s.id, label: stepLabel(s.id) }));

/** Every input for the day and text filters, all pages: the API caps a page at 200 and has no health, outcome or priority filters yet. */
function useAllEvents(params: Record<string, string>): Async<S["EventsPage"]["items"]> {
  const key = JSON.stringify(params);
  const [st, setSt] = useState<{ key: string; data: S["EventsPage"]["items"] | null; error: string | null }>({ key: "", data: null, error: null });
  const [tick, setTick] = useState(0);
  useEffect(() => {
    const f = () => setTick((t) => t + 1);
    window.addEventListener("fd:refresh", f);
    return () => window.removeEventListener("fd:refresh", f);
  }, []);
  useEffect(() => {
    let live = true;
    (async () => {
      try {
        const rows: S["EventsPage"]["items"] = [];
        for (let o = 0; o < 20000; o += 200) {
          const p = await api<S["EventsPage"]>("/api/events", { ...JSON.parse(key), offset: o, limit: 200 });
          rows.push(...p.items);
          if (rows.length >= p.total || p.items.length === 0) break;
        }
        if (live) setSt({ key, data: rows, error: null });
      } catch (e) {
        if (live) setSt({ key, data: null, error: (e as Error).message });
      }
    })();
    return () => {
      live = false;
    };
  }, [key, tick]);
  const loading = st.key !== key;
  return { data: loading ? null : st.data, error: loading ? null : st.error, loading, reload: () => setTick((t) => t + 1) };
}

export default function Monitor() {
  const { asOf } = useClock();
  const qs = useQueryState();
  const text = qs.get("q") ?? "";
  const day = qs.get("day") ?? "";
  const selected = qs.get("event");
  const fPriority = csvParam(qs.get("priority"));
  const fHealth = csvParam(qs.get("health"));
  const fOutcome = csvParam(qs.get("outcome"));
  const fStep = csvParam(qs.get("fstep"));
  const fIncident = qs.get("incident") ?? "";
  const set = (k: string) => (v: string[]) => qs.set({ [k]: v.join(",") || null });

  const ev = useAllEvents({ as_of: asOf ?? "", q: text, day });
  const anyFilter = text || day || fIncident || fPriority.length || fHealth.length || fOutcome.length || fStep.length;
  const inSel = (sel: string[], v: string | null | undefined) => sel.length === 0 || sel.includes(v ?? "");

  const open = (id: string) => qs.set({ event: id }, { push: true });

  const th = "whitespace-nowrap px-4 py-2 text-left font-normal";
  return (
    <div className="flex h-[calc(100svh-11.25rem)] min-h-80 flex-col">
      <ActivityChart day={day} onDay={(d) => qs.set({ day: d })} />

      {anyFilter && (
        <div className="mb-2 mt-3 flex flex-wrap items-center gap-2 text-xs">
          {day && (
            <Button variant="outline" size="xs" onClick={() => qs.set({ day: null })}>
              day {day} <X className="size-3" />
            </Button>
          )}
          {fIncident && (
            <Button variant="outline" size="xs" onClick={() => qs.set({ incident: null })}>
              {fIncident} <X className="size-3" />
            </Button>
          )}
          <Button variant="ghost" size="xs" onClick={() => qs.set({ q: null, day: null, incident: null, priority: null, health: null, outcome: null, fstep: null })}>
            clear filters
          </Button>
        </div>
      )}

      <Load q={ev} rows={8} empty="no inputs match these filters" isEmpty={(d) => d.length === 0}>
        {(all) => {
          const rows = all.filter((e) => inSel(fPriority, e.priority) && inSel(fHealth, e.health) && inSel(fOutcome, e.outcome) && inSel(fStep, e.failed_step) && (!fIncident || (e.incident_ids ?? []).includes(fIncident)));
          return (
            <>
              <div className="mt-3 min-h-0 flex-1 overflow-auto">
                <table className="w-full min-w-[900px] text-left">
                  <thead className="sticky top-0 z-10 bg-background text-xs uppercase tracking-wide text-muted-foreground">
                    <tr>
                      <th className={th}>time</th>
                      <th className={th}>input</th>
                      <th className={th}>contact id</th>
                      <th className={th}>
                        <HeaderFilter label="priority" options={PRIORITIES} selected={fPriority} onChange={set("priority")} />
                      </th>
                      <th className={th}>
                        <HeaderFilter label="health" options={HEALTH} selected={fHealth} onChange={set("health")} />
                      </th>
                      <th className={th}>
                        <HeaderFilter label="outcome" options={OUTCOME} selected={fOutcome} onChange={set("outcome")} />
                      </th>
                      <th className={th}>
                        <HeaderFilter label="failed step" options={FSTEPS} selected={fStep} onChange={set("fstep")} />
                      </th>
                      <th className={th}>incident</th>
                    </tr>
                  </thead>
                  <tbody>
                    {rows.map((e) => (
                      <tr
                        key={e.item_id}
                        tabIndex={0}
                        onClick={() => open(e.item_id)}
                        onKeyDown={(k) => k.key === "Enter" && open(e.item_id)}
                        className={`cursor-pointer align-middle hover:bg-hover focus-visible:bg-hover focus-visible:outline-none ${selected === e.item_id ? "bg-hover" : ""}`}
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
                        <td className="whitespace-nowrap px-4">{e.failed_step ? stepLabel(e.failed_step) : <Muted>–</Muted>}</td>
                        <td className="whitespace-nowrap px-4">{(e.incident_ids ?? []).length ? (e.incident_ids ?? []).join(", ") : <Muted>–</Muted>}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
                {rows.length === 0 && <div className="px-4 py-6 text-muted-foreground">– no inputs match these filters</div>}
              </div>
              <div className="pt-2 text-xs text-muted-foreground">{rows.length === all.length ? `${rows.length} inputs` : `${rows.length} of ${all.length} inputs`}</div>
            </>
          );
        }}
      </Load>
      <EventSheet />
    </div>
  );
}
