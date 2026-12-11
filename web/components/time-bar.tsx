"use client";

import { useState } from "react";
import { useClock } from "@/lib/hooks";
import { post, refresh, type S } from "@/lib/api";
import {
  SIM_END,
  SIM_START,
  addDays,
  asOfIso,
  clampDay,
  dayIndex,
  dayMs,
} from "@/lib/time";
import { cn } from "@/lib/utils";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";

/** Advance the simulation up to the end of `day`. */
export async function advanceTo(day: string, deliver: boolean) {
  await post<S["AdvanceResult"]>("/api/sim/advance", {
    to: asOfIso(day),
    deliver,
  });
  refresh();
}

/** Move the frontier back to the end of `day`; everything the engine did after it is erased. */
export async function rewindTo(day: string) {
  await post<S["SimState"]>("/api/sim/rewind", { to: asOfIso(day) });
  refresh();
}

/** Days since Monday: 0 for a Monday. */
const sinceMonday = (d: string) => (new Date(dayMs(d)).getUTCDay() + 6) % 7;
export const prevMonday = (d: string) => addDays(d, -(sinceMonday(d) || 7));
export const nextMonday = (d: string) => addDays(d, 7 - sinceMonday(d));

/** The time-travel controls: previous/next Monday and day, date. Going past the frontier asks first. */
export function TimeBar() {
  const c = useClock();
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState<string | null>(null);
  const [pending, setPending] = useState<string | null>(null);
  const [back, setBack] = useState<string | null>(null);
  const [send, setSend] = useState(false);
  const frontierDay = c.sim?.frontier.slice(0, 10) ?? SIM_END;

  /** Move the view; past the frontier it stops and asks before advancing the simulation. */
  const go = (day: string) => {
    const d = clampDay(day);
    if (c.sim && asOfIso(d) > c.sim.frontier) {
            setSend(false);
      setErr(null);
      setPending(d);
    } else {
      setPending(null);
      c.setDay(d);
    }
  };

  /** Ask to advance the simulation to a day past the frontier. */
  const advance = (day: string) => {
    const d = clampDay(day);
    if (d <= frontierDay) return;
        setSend(false);
    setErr(null);
    setBack(null);
    setPending(d);
  };

  const confirm = async () => {
    if (!pending) return;
    setBusy(true);
    setErr(null);
    try {
      await advanceTo(pending, send);
      c.setDay(pending);
      setPending(null);
    } catch (e) {
      setErr((e as Error).message);
    } finally {
      setBusy(false);
    }
  };

  /** Ask before erasing everything after `day`. */
  const rewind = (day: string) => {
    setPending(null);
    setErr(null);
    setBack(day);
  };

  const confirmBack = async () => {
    if (!back) return;
    setBusy(true);
    setErr(null);
    try {
      await rewindTo(back);
      if (c.day > back) c.setDay(back);
      setBack(null);
    } catch (e) {
      setErr((e as Error).message);
    } finally {
      setBusy(false);
    }
  };

  const backMonday = prevMonday(frontierDay);
  const backDay = addDays(frontierDay, -1);
  const from = addDays(frontierDay, 1);
  const days = pending ? dayIndex(pending) - dayIndex(frontierDay) : 0;

  return (
    <div
      role="group"
      aria-label="time travel"
      className="flex flex-col gap-2 text-xs"
    >
      <div className="flex flex-wrap items-center gap-x-2 gap-y-2">
      <div
        role="group"
        aria-label="as of"
        className="flex flex-wrap items-center gap-x-2 gap-y-2"
      >
        <span className="text-muted-foreground">as of</span>
        <Button
          variant="ghost"
          size="xs"
          className="rounded-none"
          aria-label="previous Monday"
          onClick={() => go(prevMonday(c.day))}
          disabled={c.day <= SIM_START}
        >
          « Mon
        </Button>
        <Button
          variant="ghost"
          size="xs"
          className="rounded-none"
          aria-label="previous day"
          onClick={() => go(addDays(c.day, -1))}
          disabled={c.day <= SIM_START}
        >
          ‹ day
        </Button>
        <Input
          type="date"
          aria-label="as of date"
          min={SIM_START}
          max={SIM_END}
          value={c.day}
          onChange={(e) => e.target.value && go(e.target.value)}
          className="h-7 w-36 rounded-none px-2 text-xs md:text-xs"
        />
        <Button
          variant="ghost"
          size="xs"
          className="rounded-none"
          aria-label="next day"
          onClick={() => go(addDays(c.day, 1))}
          disabled={c.day >= SIM_END}
        >
          day ›
        </Button>
        <Button
          variant="ghost"
          size="xs"
          className="rounded-none"
          aria-label="next Monday"
          onClick={() => go(nextMonday(c.day))}
          disabled={c.day >= SIM_END}
        >
          Mon »
        </Button>
        <Button
          size="xs"
          aria-label="back to now"
          aria-hidden={!c.explicit}
          tabIndex={c.explicit ? 0 : -1}
          onClick={c.clear}
          className={cn("rounded-none", !c.explicit && "invisible")}
        >
          now
        </Button>
      </div>
      <span
        aria-hidden
        className="mx-1 hidden h-5 w-px self-center bg-border lg:block"
      />
      <div
        role="group"
        aria-label="frontier"
        className="flex flex-wrap items-center gap-x-2 gap-y-2"
      >
        <span className="text-muted-foreground">frontier</span>
        <Button
          variant="ghost"
          size="xs"
          className="rounded-none"
          aria-label="frontier previous Monday"
          onClick={() => rewind(backMonday)}
          disabled={backMonday < SIM_START}
          title={`move the frontier back to ${backMonday} (erases what came after)`}
        >
          « Mon
        </Button>
        <Button
          variant="ghost"
          size="xs"
          className="rounded-none"
          aria-label="frontier previous day"
          onClick={() => rewind(backDay)}
          disabled={backDay < SIM_START}
          title={`move the frontier back to ${backDay} (erases what came after)`}
        >
          ‹ day
        </Button>
        <Input
          type="date"
          aria-label="frontier date"
          min={frontierDay}
          max={SIM_END}
          value={frontierDay}
          onChange={(e) => e.target.value && advance(e.target.value)}
          className="h-7 w-36 rounded-none px-2 text-xs md:text-xs"
        />
        <Button
          variant="ghost"
          size="xs"
          className="rounded-none"
          aria-label="frontier next day"
          onClick={() => advance(addDays(frontierDay, 1))}
          disabled={frontierDay >= SIM_END}
        >
          day ›
        </Button>
        <Button
          variant="ghost"
          size="xs"
          className="rounded-none"
          aria-label="frontier next Monday"
          onClick={() => advance(nextMonday(frontierDay))}
          disabled={frontierDay >= SIM_END}
        >
          Mon »
        </Button>
      </div>
      </div>
      {back && (
        <div
          role="alertdialog"
          aria-label="confirm rewind"
          className="flex flex-wrap items-center gap-x-4 gap-y-2 border border-border bg-muted/40 px-3 py-2"
        >
          <span>
            This erases everything after <b className="font-semibold">{back}</b>. Alerts will be sent again when you advance.
          </span>
          <span className="ml-auto flex gap-2">
            <Button size="xs" className="rounded-none" onClick={confirmBack} disabled={busy}>
              {busy ? "… rewinding" : "rewind"}
            </Button>
            <Button size="xs" variant="ghost" className="rounded-none" onClick={() => setBack(null)} disabled={busy}>
              cancel
            </Button>
          </span>
        </div>
      )}
      {pending && (
        <div
          role="alertdialog"
          aria-label="confirm advance"
          className="flex flex-wrap items-center gap-x-4 gap-y-2 border border-border bg-muted/40 px-3 py-2"
        >
          <span>
            Advance the simulation{" "}
            <b className="font-semibold">
              {from === pending ? from : `${from} to ${pending}`}
            </b>{" "}
            ({days} {days === 1 ? "day" : "days"} past the frontier,{" "}
            {frontierDay})?
          </span>
          <label className="flex items-center gap-1.5">
            <input
              type="checkbox"
              checked={send}
              onChange={(e) => setSend(e.target.checked)}
            />
            send alerts
          </label>
          <span
            className={
              send ? "font-semibold text-accent-red" : "text-muted-foreground"
            }
          >
            {send
              ? "real Slack and email alerts will go out"
              : "alerts off: nothing is sent"}
          </span>
          <span className="ml-auto flex gap-2">
            <Button size="xs" className="rounded-none" onClick={confirm} disabled={busy}>
              {busy ? "… advancing" : "advance"}
            </Button>
            <Button
              size="xs"
              variant="ghost"
              className="rounded-none"
              onClick={() => setPending(null)}
              disabled={busy}
            >
              cancel
            </Button>
          </span>
        </div>
      )}
      {err && (
        <span
          role="alert"
          className="break-all font-bold text-accent-red"
        >
          ✗ {err}
        </span>
      )}
    </div>
  );
}
