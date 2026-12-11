"use client";

import { useApi, useClock, useQueryState } from "@/lib/hooks";
import { Button } from "@/components/ui/button";
import { stepLabel, type S } from "@/lib/api";
import { fmtDt, usd } from "@/lib/time";
import { Load, Verdict } from "@/components/bits";
import { Th, ThFilter, csvParam, type Opt } from "@/components/header-filter";
import { SlaText, nextSla } from "@/components/sla";
import { EventSheet, IncidentSheet } from "@/components/detail-sheets";
import { OpportunitiesTab, WatchlistTab } from "@/components/watch-tabs";
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs";

const SEVERITY: Opt[] = ["critical", "high", "medium"].map((v) => ({ v, label: v }));
const STATUS: Opt[] = ["open", "acknowledged", "monitoring", "resolved", "archived"].map((v) => ({ v, label: v }));
const SLA: Opt[] = [
  { v: "within", label: "within" },
  { v: "breached", label: "breached" },
];
const PROPOSAL: Opt[] = [
  { v: "none", label: "none" },
  { v: "proposed", label: "proposed" },
  { v: "prevention", label: "prevention approved" },
  { v: "fix", label: "fix awaiting" },
  { v: "rejected", label: "rejected" },
];

/** One word for where an incident's proposal stands. */
function proposalState(p: S["Proposal"] | undefined): string {
  if (!p) return "none";
  if (p.status === "rejected") return "rejected";
  if (p.fix?.status === "awaiting_confirmation") return "fix";
  if (p.prevention && ["applied", "confirmed"].includes(p.prevention.status)) return "prevention";
  return "proposed";
}

export default function Incidents() {
  const { asOf, sim } = useClock();
  const q = useApi<S["IncidentSummary"][]>("/api/incidents", { as_of: asOf });
  const props = useApi<S["Proposal"][]>("/api/proposals", { as_of: asOf });
  const qs = useQueryState();
  const showResolved = qs.get("resolved") === "1";
  const text = (qs.get("q") ?? "").trim().toLowerCase();
  const selected = qs.get("incident");
  const open = (id: string) => qs.set({ incident: id }, { push: true });
  const fSev = csvParam(qs.get("severity"));
  const fStatus = csvParam(qs.get("status"));
  const fSla = csvParam(qs.get("sla"));
  const fProp = csvParam(qs.get("proposal"));
  const set = (k: string) => (v: string[]) => qs.set({ [k]: v.join(",") || null });
  const now = asOf ?? sim?.frontier ?? new Date().toISOString();
  const byIncident = new Map((props.data ?? []).map((p) => [p.incident_id, p]));
  const tab = qs.get("tab") === "watchlist" || qs.get("tab") === "opportunities" ? qs.get("tab")! : "incidents";
  return (
    <>
      <Tabs value={tab} onValueChange={(v) => qs.set({ tab: v === "incidents" ? null : v })}>
        <TabsList>
          <TabsTrigger value="incidents">Incidents</TabsTrigger>
          <TabsTrigger value="watchlist">Watchlist</TabsTrigger>
          <TabsTrigger value="opportunities">Opportunities</TabsTrigger>
        </TabsList>
        <TabsContent value="incidents" className="pt-4">
      <Load q={q} empty="no incidents at this time" isEmpty={(d) => d.length === 0}>
        {(all) => {
          const hiddenByDefault = (i: S["IncidentSummary"]) => i.status === "resolved" || i.status === "archived";
          const base = fStatus.length || showResolved ? all : all.filter((i) => !hiddenByDefault(i));
          const d = base.filter((i) => {
            if (text && ![i.incident_id, i.title, i.cause_id, i.entity_key, i.step].some((v) => String(v ?? "").toLowerCase().includes(text))) return false;
            if (fSev.length && !fSev.includes(i.severity)) return false;
            if (fStatus.length && !fStatus.includes(i.status)) return false;
            if (fSla.length) {
              const n = nextSla(i, now);
              if (!n || !fSla.includes(n.state)) return false;
            }
            if (fProp.length && !fProp.includes(proposalState(byIncident.get(i.incident_id)))) return false;
            return true;
          });
          const hidden = all.length - base.length;
          return (
            <div className="overflow-x-clip">
              <div className="mb-2 flex items-center gap-3 text-xs text-muted-foreground">
                <span>
                  {d.length} incidents{text && ` matching “${text}”`}
                </span>
                {fStatus.length === 0 && (hidden > 0 || showResolved) && (
                  <Button variant="ghost" size="xs" onClick={() => qs.set({ resolved: showResolved ? null : "1" })}>
                    {showResolved ? "hide resolved" : `show ${hidden} resolved`}
                  </Button>
                )}
              </div>
              <table className="w-full min-w-[820px] text-left">
                <thead className="text-xs uppercase tracking-wide text-muted-foreground">
                  <tr>
                    <Th>opened</Th>
                    <Th>incident</Th>
                    <ThFilter label="severity" options={SEVERITY} selected={fSev} onChange={set("severity")} />
                    <ThFilter label="status" options={STATUS} selected={fStatus} onChange={set("status")} />
                    <ThFilter label="proposal" options={PROPOSAL} selected={fProp} onChange={set("proposal")} />
                    <Th>items</Th>
                    <Th>value</Th>
                    <ThFilter label="sla" options={SLA} selected={fSla} onChange={set("sla")} />
                  </tr>
                </thead>
                <tbody>
                  {d.length === 0 && (
                    <tr>
                      <td colSpan={8} className="px-4 py-3 text-muted-foreground">
                        0 incidents
                      </td>
                    </tr>
                  )}
                  {d.map((i) => (
                    <tr
                      key={i.incident_id}
                      tabIndex={0}
                      onClick={() => open(i.incident_id)}
                      onKeyDown={(k) => k.key === "Enter" && open(i.incident_id)}
                      className={`cursor-pointer align-middle hover:bg-hover focus-visible:bg-hover focus-visible:outline-none ${selected === i.incident_id ? "bg-hover" : ""}`}
                    >
                      <td className="w-44 whitespace-nowrap px-4 py-3 text-muted-foreground">{fmtDt(i.opened_at)}</td>
                      <td className="px-4 py-3">
                        <div className="font-semibold">
                          {i.incident_id} · {stepLabel(i.step)}
                          {i.kind === "prevention_breach" && <span className="ml-2 font-normal text-accent-red">prevention breach</span>}
                        </div>
                        <div className="text-xs text-muted-foreground">{i.title}</div>
                      </td>
                      <td className="px-4">{i.severity}</td>
                      <td className="px-4">
                        <Verdict v={i.status} />
                      </td>
                      <td className="whitespace-nowrap px-4 text-muted-foreground">{PROPOSAL.find((o) => o.v === proposalState(byIncident.get(i.incident_id)))?.label}</td>
                      <td className="px-4">{i.affected_count}</td>
                      <td className="px-4">{usd(i.value_at_stake_usd)}</td>
                      <td className="whitespace-nowrap px-4">
                        <SlaText i={i} />
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          );
        }}
      </Load>
        </TabsContent>
        <TabsContent value="watchlist">
          <WatchlistTab />
        </TabsContent>
        <TabsContent value="opportunities">
          <OpportunitiesTab />
        </TabsContent>
      </Tabs>
      <IncidentSheet />
      <EventSheet />
    </>
  );
}
