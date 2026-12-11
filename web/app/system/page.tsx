"use client";

import { useState } from "react";
import { post, refresh, type S } from "@/lib/api";
import { useApi, useClock, useQueryState } from "@/lib/hooks";
import { SIM_END, fmtDt } from "@/lib/time";
import { advanceTo } from "@/components/time-bar";
import { H2, Kv, Load, Muted, State, Title } from "@/components/bits";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { HowItWorks } from "@/components/how-it-works";
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs";

function Checks({ c }: { c: Record<string, unknown> }) {
  return (
    <span className="flex flex-wrap gap-x-3">
      {Object.entries(c).map(([k, v]) => {
        const ok = typeof v === "object" && v !== null && "ok" in v ? Boolean((v as { ok: unknown }).ok) : Boolean(v);
        return (
          <span key={k}>
            <State v={ok ? "ok" : "failed"} glyphOnly /> {k}
          </span>
        );
      })}
    </span>
  );
}

const Blurb = ({ children }: { children: React.ReactNode }) => <p className="-mt-1 mb-3 text-xs text-muted-foreground">{children}</p>;
const Expect = ({ children }: { children: React.ReactNode }) => <span className="ml-3 text-xs text-muted-foreground">{children}</span>;

export default function System() {
  const qs = useQueryState();
  const tab = qs.get("tab") === "how" ? "how" : "system";
  return (
    <>
      <Title sub="health of the system itself, and the simulation clock">system</Title>
      <Tabs value={tab} onValueChange={(v) => qs.set({ tab: v === "how" ? "how" : null })}>
        <TabsList>
          <TabsTrigger value="system">System</TabsTrigger>
          <TabsTrigger value="how">How it works</TabsTrigger>
        </TabsList>
        <TabsContent value="system">
          <SystemTab />
        </TabsContent>
        <TabsContent value="how">
          <HowItWorks />
        </TabsContent>
      </Tabs>
    </>
  );
}

function SystemTab() {
  const clock = useClock();
  const health = useApi<S["Health"]>("/api/health");
  const beats = useApi<S["Heartbeat"][]>("/api/health/heartbeats", { limit: 20 });
  const [to, setTo] = useState(SIM_END);
  const [msg, setMsg] = useState<string | null>(null);
  const [err, setErr] = useState<string | null>(null);
  const [busy, setBusy] = useState<string | null>(null);
  const [confirm, setConfirm] = useState(false);

  const run = async (what: string, fn: () => Promise<string>) => {
    setBusy(what);
    setErr(null);
    setMsg(null);
    try {
      setMsg(await fn());
      refresh();
    } catch (e) {
      setErr((e as Error).message);
    } finally {
      setBusy(null);
      setConfirm(false);
    }
  };

  return (
    <>
      <H2>API health</H2>
      <Blurb>Whether the API answers, and which environment and version are running.</Blurb>
      <Load q={health} rows={1}>
        {(h) => (
          <dl className="space-y-1">
            <Kv k="API health">
              <State v={h.ok ? "ok" : "failed"} />
              {!h.ok && <span className="ml-2 font-bold text-accent-red">the API reports a problem</span>}
              <Expect>expected ok</Expect>
            </Kv>
            <Kv k="Environment">
              {h.env === "prod" || h.env === "dev" ? h.env : <span className="font-bold text-accent-red">{h.env || "unknown"}</span>}
              <Expect>expected prod or dev</Expect>
            </Kv>
            <Kv k="Version">
              {/^[0-9a-f]{7,40}$/i.test(h.version ?? "") ? <code>{h.version}</code> : <span className="font-bold text-accent-red">{!h.version || h.version === "unknown" ? "unknown" : h.version}</span>}
              <Expect>expected a commit id</Expect>
            </Kv>
          </dl>
        )}
      </Load>

      <H2>simulation clock</H2>
      <Blurb>The simulated date. The frontier is the latest day the engine has processed; as-of views never show anything after it.</Blurb>
      {clock.sim ? (
        <dl className="space-y-0.5">
          <Kv k="start">{fmtDt(clock.sim.sim_start)}</Kv>
          <Kv k="end">{fmtDt(clock.sim.sim_end)}</Kv>
          <Kv k="frontier">
            <span className="font-semibold">{fmtDt(clock.sim.frontier)}</span>
            {clock.sim.frontier.slice(0, 10) < clock.sim.sim_end.slice(0, 10) && <span className="ml-2 text-muted-foreground">behind the end by {Math.round((Date.parse(clock.sim.sim_end) - Date.parse(clock.sim.frontier)) / 86_400_000)} days</span>}
            <Expect>expected: at the end once the backfill is done</Expect>
          </Kv>
          <Kv k="tick">{clock.sim.tick_seconds}s (one daily check)</Kv>
        </dl>
      ) : (
        <div className="text-muted-foreground">… loading</div>
      )}
      <div className="mt-4 flex flex-wrap items-center gap-2">
        <Input type="date" aria-label="advance to" value={to} onChange={(e) => setTo(e.target.value)} className="h-7 w-36 text-xs md:text-xs" />
        <Button
          size="sm"
          variant="outline"
          disabled={!!busy || !to}
          onClick={() =>
            run("advance", async () => {
              await advanceTo(to, clock.deliver);
              return `advanced to ${to} (deliver ${clock.deliver ? "on" : "off"})`;
            })
          }
        >
          {busy === "advance" ? "… advancing" : "advance to date"}
        </Button>
        <label className="flex items-center gap-1 text-xs text-muted-foreground">
          <input type="checkbox" checked={clock.deliver} onChange={(e) => clock.setDeliver(e.target.checked)} /> deliver alerts
        </label>
        <span className="mx-2" />
        {!confirm ? (
          <Button size="sm" variant="ghost" disabled={!!busy} onClick={() => setConfirm(true)}>
            reset…
          </Button>
        ) : (
          <span className="text-xs">
            wipe derived data and return to start?{" "}
            <Button
              size="xs"
              variant="outline"
              onClick={() =>
                run("reset", async () => {
                  await post("/api/sim/reset");
                  clock.clear();
                  return "reset to the start";
                })
              }
            >
              {busy === "reset" ? "… resetting" : "yes, reset"}
            </Button>{" "}
            <Button size="xs" variant="ghost" onClick={() => setConfirm(false)}>
              cancel
            </Button>
          </span>
        )}
      </div>
      {msg && <div className="mt-2"><State v="ok" /> {msg}</div>}
      {err && <div role="alert" className="mt-2 break-all font-bold text-accent-red">✗ {err}</div>}

      <H2
        right={
          <Button
            variant="ghost"
            size="xs"
            disabled={!!busy}
            onClick={() => run("deep", async () => ((await post<S["DeepHealth"]>("/api/health/deep?source=ui")).ok ? "deep check ok" : "deep check reported a failure"))}
          >
            {busy === "deep" ? "… checking" : "run deep check"}
          </Button>
        }
      >
        heartbeats
      </H2>
      <Blurb>Scheduled self-checks of the API, the database and the delivery path, newest first.</Blurb>
      <Load q={beats} rows={4} empty="no heartbeats recorded yet" isEmpty={(d) => d.length === 0}>
        {(rows) => {
          const day = rows.filter((b) => Date.now() - Date.parse(b.recorded_at) < 86_400_000);
          const bad = day.filter((b) => !b.ok).length;
          return (
          <div className="overflow-x-auto">
            <div className="mb-2 text-xs">
              {bad > 0 ? <span className="font-bold text-accent-red">✗ {bad} failed in the last 24 h</span> : <span>✓ 0 failed in the last 24 h</span>} <Muted>({day.length} checks)</Muted>
              <Expect>expected: 0 failed in the last 24 h</Expect>
            </div>
            <table className="w-full min-w-[560px] text-left text-xs">
              <thead className="text-muted-foreground">
                <tr>
                  {["when", "source", "ok", "checks"].map((h) => (
                    <th key={h} className="py-1 pr-4 font-normal">
                      {h}
                    </th>
                  ))}
                </tr>
              </thead>
              <tbody>
                {rows.map((b) => (
                  <tr key={b.heartbeat_id} className="align-baseline">
                    <td className="whitespace-nowrap py-0.5 pr-4 text-muted-foreground">{fmtDt(b.recorded_at)}</td>
                    <td className="pr-4">{b.source}</td>
                    <td className="pr-4">
                      <State v={b.ok ? "ok" : "failed"} />
                    </td>
                    <td>
                      <Checks c={b.checks} />
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          );
        }}
      </Load>
    </>
  );
}
