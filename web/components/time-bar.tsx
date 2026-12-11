"use client";

import { useEffect, useRef, useState } from "react";
import { useClock } from "@/lib/hooks";
import { post, refresh, type S } from "@/lib/api";
import { SIM_END, SIM_START, TOTAL_DAYS, addDays, asOfIso, dayIndex, dayMs, toDay } from "@/lib/time";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Slider } from "@/components/ui/slider";

/** Advance the simulation up to the end of `day`. */
export async function advanceTo(day: string, deliver: boolean) {
  await post<S["AdvanceResult"]>("/api/sim/advance", { to: asOfIso(day), deliver });
  refresh();
}

const SPEEDS = [
  { label: "½×", ms: 1800 },
  { label: "1×", ms: 900 },
  { label: "2×", ms: 450 },
  { label: "4×", ms: 225 },
];

/** The time-travel controls: week stepper, slider, date, play + speed, advance, deliver. */
export function TimeBar() {
  const c = useClock();
  const [playing, setPlaying] = useState(false);
  const [speed, setSpeed] = useState(1);
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState<string | null>(null);
  const [slider, setSlider] = useState<number | null>(null);
  const dayRef = useRef(c.day);
  useEffect(() => {
    dayRef.current = c.day;
  }, [c.day]);
  const frontierDay = c.sim?.frontier.slice(0, 10) ?? SIM_END;
  const pastFrontier = !!c.sim && asOfIso(c.day) > c.sim.frontier;

  const doAdvance = async (day: string) => {
    setBusy(true);
    setErr(null);
    try {
      await advanceTo(day, c.deliver);
    } catch (e) {
      setErr((e as Error).message);
      return false;
    } finally {
      setBusy(false);
    }
    return true;
  };

  useEffect(() => {
    if (!playing) return;
    const id = setInterval(async () => {
      const next = addDays(dayRef.current, 1);
      if (next > SIM_END) return setPlaying(false);
      if (c.sim && asOfIso(next) > c.sim.frontier && !(await doAdvance(next))) return setPlaying(false);
      c.setDay(next);
    }, SPEEDS[speed].ms);
    return () => clearInterval(id);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [playing, speed, c.sim, c.deliver]);

  return (
    <div role="group" aria-label="time travel" className="flex flex-wrap items-center gap-x-3 gap-y-2 text-xs">
      <span className="text-muted-foreground">as of</span>
      <Button variant="ghost" size="xs" aria-label="back one week" onClick={() => c.setDay(addDays(c.day, -7))} disabled={c.day <= SIM_START}>
        ◂ wk
      </Button>
      <Input
        type="date"
        aria-label="as of date"
        min={SIM_START}
        max={SIM_END}
        value={c.day}
        onChange={(e) => e.target.value && c.setDay(e.target.value)}
        className="h-7 w-36 px-2 text-xs md:text-xs"
      />
      <Button variant="ghost" size="xs" aria-label="forward one week" onClick={() => c.setDay(addDays(c.day, 7))} disabled={c.day >= SIM_END}>
        wk ▸
      </Button>
      <Slider
        aria-label="as of day"
        className="min-w-32 flex-1 basis-40"
        min={0}
        max={TOTAL_DAYS}
        step={1}
        value={[slider ?? dayIndex(c.day)]}
        onValueChange={(v) => setSlider(v[0])}
        onValueCommit={(v) => {
          setSlider(null);
          c.setDay(toDay(dayMs(SIM_START) + v[0] * 86_400_000));
        }}
      />
      <Button
        variant={playing ? "secondary" : "ghost"}
        size="xs"
        aria-label={playing ? "pause" : "play one day at a time"}
        onClick={() => setPlaying((p) => !p)}
        disabled={!playing && c.day >= SIM_END}
      >
        {playing ? "❚❚ pause" : "▶ play"}
      </Button>
      <Button variant="ghost" size="xs" aria-label="play speed" onClick={() => setSpeed((s) => (s + 1) % SPEEDS.length)}>
        {SPEEDS[speed].label}
      </Button>
      <Button
        variant="outline"
        size="xs"
        disabled={!pastFrontier || busy}
        onClick={() => doAdvance(c.day)}
        title={pastFrontier ? `advance the simulation from ${frontierDay} to ${c.day}` : "as of is not past the frontier"}
      >
        {busy ? "… advancing" : "advance"}
      </Button>
      <label className="flex items-center gap-1 text-muted-foreground" title="send real alerts while advancing">
        <input type="checkbox" checked={c.deliver} onChange={(e) => c.setDeliver(e.target.checked)} />
        deliver
      </label>
      {c.explicit && (
        <Button variant="ghost" size="xs" onClick={c.clear}>
          now
        </Button>
      )}
      {err && (
        <span role="alert" className="basis-full break-all font-bold text-accent-red">
          ✗ {err}
        </span>
      )}
    </div>
  );
}
