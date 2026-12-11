"use client";

import { createContext, useCallback, useContext, useEffect, useRef, useState } from "react";
import { usePathname, useRouter, useSearchParams } from "next/navigation";
import { api, type S } from "@/lib/api";
import { addDays, asOfIso, clampDay } from "@/lib/time";

export type Clock = {
  sim: S["SimState"] | null;
  /** The day being viewed (YYYY-MM-DD). */
  day: string;
  /** Value to send as `as_of`; undefined means "the frontier" (the API default). */
  asOf: string | undefined;
  setDay: (d: string) => void;
  clear: () => void;
  /** Explicit as_of in the URL, if any. */
  explicit: boolean;
  deliver: boolean;
  setDeliver: (b: boolean) => void;
  reloadSim: () => Promise<void>;
};

export const ClockCtx = createContext<Clock | null>(null);
export const useClock = () => {
  const c = useContext(ClockCtx);
  if (!c) throw new Error("ClockCtx missing");
  return c;
};

/** Keeps as_of on internal links so every view stays linkable. */
export function useHref() {
  const sp = useSearchParams();
  const as = sp.get("as_of");
  return useCallback(
    (path: string) => (as ? `${path}${path.includes("?") ? "&" : "?"}as_of=${as}` : path),
    [as],
  );
}

/** Read and write URL query params without losing the others. */
export function useQueryState() {
  const sp = useSearchParams();
  const pathname = usePathname();
  const router = useRouter();
  const set = useCallback(
    (patch: Record<string, string | null>, opts?: { push?: boolean }) => {
      const next = new URLSearchParams(sp.toString());
      for (const [k, v] of Object.entries(patch)) {
        if (v === null || v === "") next.delete(k);
        else next.set(k, v);
      }
      const qs = next.toString();
      const url = qs ? `${pathname}?${qs}` : pathname;
      if (opts?.push) router.push(url, { scroll: false });
      else router.replace(url, { scroll: false });
    },
    [sp, pathname, router],
  );
  return { get: (k: string) => sp.get(k), set };
}

export function useClockState(): Clock {
  const sp = useSearchParams();
  const { set } = useQueryState();
  const [sim, setSim] = useState<S["SimState"] | null>(null);
  const [deliver, setDeliver] = useState(false);

  const reloadSim = useCallback(async () => {
    try {
      setSim(await api<S["SimState"]>("/api/sim"));
    } catch {
      setSim(null);
    }
  }, []);
  useEffect(() => {
    const load = () => void reloadSim();
    const t = setTimeout(load, 0);
    window.addEventListener("fd:refresh", load);
    return () => {
      clearTimeout(t);
      window.removeEventListener("fd:refresh", load);
    };
  }, [reloadSim]);

  const raw = sp.get("as_of");
  const param = raw ? clampDay(raw.slice(0, 10)) : null;
  const frontierDay = sim ? sim.frontier.slice(0, 10) : "2026-09-30";
  const day = param ?? frontierDay;
  return {
    sim,
    day,
    asOf: param ? asOfIso(param) : undefined,
    explicit: !!param,
    setDay: (d) => set({ as_of: clampDay(d), offset: null }),
    clear: () => set({ as_of: null, offset: null }),
    deliver,
    setDeliver,
    reloadSim,
  };
}

export { addDays };

export type Async<T> = { data: T | null; error: string | null; loading: boolean; reload: () => void };

/** Fetch on mount and whenever the key changes or `fd:refresh` fires. Errors are values, not throws. */
export function useApi<T>(
  path: string | null,
  params?: Record<string, string | number | undefined | null>,
): Async<T> {
  const key = path ? path + JSON.stringify(params ?? {}) : null;
  const [state, setState] = useState<{ key: string | null; data: T | null; error: string | null }>({
    key: null,
    data: null,
    error: null,
  });
  const [tick, setTick] = useState(0);
  const latest = useRef(0);

  useEffect(() => {
    if (!path) return;
    const id = ++latest.current;
    api<T>(path, params)
      .then((data) => id === latest.current && setState({ key, data, error: null }))
      .catch((e: Error) => id === latest.current && setState({ key, data: null, error: e.message }));
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [key, tick]);

  useEffect(() => {
    const f = () => setTick((t) => t + 1);
    window.addEventListener("fd:refresh", f);
    return () => window.removeEventListener("fd:refresh", f);
  }, []);

  const fresh = state.key === key;
  return {
    data: fresh ? state.data : null,
    error: fresh ? state.error : null,
    loading: !!path && !(fresh && (state.data !== null || state.error !== null)),
    reload: () => setTick((t) => t + 1),
  };
}
