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

  /** Ask to advance the simulation to a day past the frontier; the frontier never moves back. */
  const advance = (day: string) => {
    const d = clampDay(day);
    if (d <= frontierDay) return;
        setSend(false);
    setErr(null);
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

  const from = addDays(frontierDay, 1);
  const days = pending ? dayIndex(pending) - dayIndex(frontierDay) : 0;

  return (
    <div
      role="group"
      aria-label="time travel"
      className="flex flex-wrap items-center gap-x-2 gap-y-2 text-xs"
    >
      <div
        role="group"
        aria-label="as of"
        className="flex flex-wrap items-center gap-x-2 gap-y-2"
      >
        <span className="text-muted-foreground">as of</span>
        <Button
          variant="ghost"
          size="xs"
          aria-label="previous Monday"
          onClick={() => go(prevMonday(c.day))}
          disabled={c.day <= SIM_START}
        >
          « Mon
        </Button>
        <Button
          variant="ghost"
          size="xs"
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
          className="h-7 w-36 px-2 text-xs md:text-xs"
        />
        <Button
          variant="ghost"
          size="xs"
          aria-label="next day"
          onClick={() => go(addDays(c.day, 1))}
          disabled={c.day >= SIM_END}
        >
          day ›
        </Button>
        <Button
          variant="ghost"
          size="xs"
          aria-label="next Monday"
          onClick={() => go(nextMonday(c.day))}
          disabled={c.day >= SIM_END}
        >
          Mon »
        </Button>
      </div>
      <span
        aria-hidden
        className="mx-1 hidden h-5 w-px self-center bg-border sm:block"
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
          aria-label="frontier previous Monday"
          disabled
          title="the frontier cannot move back"
        >
          « Mon
        </Button>
        <Button
          variant="ghost"
          size="xs"
          aria-label="frontier previous day"
          disabled
          title="the frontier cannot move back"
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
          className="h-7 w-36 px-2 text-xs md:text-xs"
        />
        <Button
          variant="ghost"
          size="xs"
          aria-label="frontier next day"
          onClick={() => advance(addDays(frontierDay, 1))}
          disabled={frontierDay >= SIM_END}
        >
          day ›
        </Button>
        <Button
          variant="ghost"
          size="xs"
          aria-label="frontier next Monday"
          onClick={() => advance(nextMonday(frontierDay))}
          disabled={frontierDay >= SIM_END}
        >
          Mon »
        </Button>
      </div>
      <div className="flex basis-full flex-wrap items-center gap-x-2 gap-y-2 empty:hidden">
        {c.explicit && (
          <Button variant="ghost" size="xs" onClick={c.clear}>
            now
          </Button>
        )}
      </div>
      {pending && (
        <div
          role="alertdialog"
          aria-label="confirm advance"
          className="flex basis-full flex-wrap items-center gap-x-4 gap-y-2 border border-border bg-muted/40 px-3 py-2"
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
            <Button size="xs" onClick={confirm} disabled={busy}>
              {busy ? "… advancing" : "advance"}
            </Button>
            <Button
              size="xs"
              variant="ghost"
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
          className="basis-full break-all font-bold text-accent-red"
        >
          ✗ {err}
        </span>
      )}
    </div>
  );
}
