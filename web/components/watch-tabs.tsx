"use client";

import { useQueryState, useClock } from "@/lib/hooks";
import { fmtDay } from "@/lib/time";
import { useOpportunities, useWatchlist, type WatchItem } from "@/lib/watch";
import { Load } from "@/components/bits";
import { Th } from "@/components/header-filter";
import { Button } from "@/components/ui/button";

const STATUSES: WatchItem["status"][] = ["suspected", "promoted", "dismissed"];
const pct = (x: number) => `${Math.round(x * 100)}%`;

const MockNote = () => <div className="mb-2 text-xs text-muted-foreground">Sample data: the endpoint is not live yet.</div>;

export function WatchlistTab() {
  const { asOf, sim } = useClock();
  const qs = useQueryState();
  const status = qs.get("wstatus");
  const mode = (sim as { detection_mode?: "seeded" | "learning" } | null)?.detection_mode;
  const q = useWatchlist(asOf, status);
  const openInput = (id: string) => qs.set({ event: id }, { push: true });
  return (
    <div className="pt-4">
      <div className="mb-3 flex flex-wrap items-center gap-2 text-xs">
        <span className="text-muted-foreground">status</span>
        {[null, ...STATUSES].map((s) => (
          <Button key={s ?? "all"} size="xs" variant={status === s ? "outline" : "ghost"} aria-pressed={status === s} onClick={() => qs.set({ wstatus: s })}>
            {s ?? "all"}
          </Button>
        ))}
      </div>
      {q.mock && <MockNote />}
      <Load
        q={q}
        empty={status ? `no ${status} items` : mode === "learning" ? "nothing on the watchlist yet" : "The watchlist belongs to learning mode. Seeded mode keeps no list of suspected patterns."}
        isEmpty={(d) => d.length === 0}
      >
        {(rows) => (
          <div className="overflow-x-clip">
            <table className="w-full min-w-[860px] text-left">
              <thead className="text-xs uppercase tracking-wide text-muted-foreground">
                <tr>
                  <Th>segment</Th>
                  <Th>starts</Th>
                  <Th>after start</Th>
                  <Th>before</Th>
                  <Th>rating</Th>
                  <Th>status</Th>
                </tr>
              </thead>
              <tbody>
                {rows.map((w) => (
                  <tr key={w.id} className="align-top">
                    <td className="px-4 py-3">
                      <div className="font-semibold">{w.segment.where_text}</div>
                      <div className="mt-0.5 text-xs text-muted-foreground">{w.rationale}</div>
                    </td>
                    <td className="whitespace-nowrap px-4 py-3">{fmtDay(w.start_date)}</td>
                    <td className="whitespace-nowrap px-4 py-3">
                      {w.unworked_after} of {w.n_after} unworked
                    </td>
                    <td className="whitespace-nowrap px-4 py-3 text-muted-foreground">{pct(w.share_before)} unworked</td>
                    <td className="px-4 py-3">{w.confidence.toFixed(2)}</td>
                    <td className="px-4 py-3">
                      <span className="border border-border px-1.5 py-1 leading-none">{w.status}</span>
                      {w.status === "promoted" && w.promoted_incident_id && (
                        <div className="mt-1.5 text-xs">
                          <button type="button" className="underline-offset-4 hover:underline" onClick={() => qs.set({ tab: null, incident: w.promoted_incident_id }, { push: true })}>
                            {w.promoted_incident_id}
                          </button>
                        </div>
                      )}
                      {w.status === "dismissed" && (
                        <div className="mt-1.5 max-w-64 text-xs leading-snug text-muted-foreground">
                          {w.dismissed_reason}
                          {w.disproved_by_item_id && (
                            <>
                              {" "}
                              Disproved by{" "}
                              <button type="button" className="text-foreground underline-offset-4 hover:underline" onClick={() => openInput(w.disproved_by_item_id!)}>
                                {w.disproved_by_item_id}
                              </button>
                              .
                            </>
                          )}
                        </div>
                      )}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </Load>
    </div>
  );
}

export function OpportunitiesTab() {
  const { asOf } = useClock();
  const qs = useQueryState();
  const q = useOpportunities(asOf);
  return (
    <div className="pt-4">
      <Load q={q} empty="nothing unlogged at this time" isEmpty={(d) => d.weeks.length === 0}>
        {(d) => (
          <div className="overflow-x-clip">
            <h2 className="text-base font-medium">Not logged</h2>
            <div className="mb-2 text-xs text-muted-foreground">
              Worked, but the status was never updated. {d.total} inputs had sales activity inside the window and no status change. Updating their status automatically would close them.
            </div>
            <table className="w-full min-w-[640px] text-left">
              <thead className="text-xs uppercase tracking-wide text-muted-foreground">
                <tr>
                  <Th>week of</Th>
                  <Th>inputs</Th>
                  <Th>samples</Th>
                </tr>
              </thead>
              <tbody>
                {[...d.weeks].reverse().map((w) => (
                  <tr key={w.week_start} className="align-top">
                    <td className="whitespace-nowrap px-4 py-3">{fmtDay(w.week_start)}</td>
                    <td className="px-4 py-3">{w.count}</td>
                    <td className="px-4 py-3">
                      <div className="flex flex-wrap gap-x-3 gap-y-1">
                        {w.sample_items.map((s) => (
                          <button key={s.item_id} type="button" className="underline-offset-4 hover:underline" title={s.contact_email ?? undefined} onClick={() => qs.set({ event: s.item_id }, { push: true })}>
                            {s.item_id}
                          </button>
                        ))}
                      </div>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </Load>
    </div>
  );
}
