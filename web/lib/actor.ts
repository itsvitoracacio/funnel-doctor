"use client";

import { useSyncExternalStore } from "react";

const KEY = "fd:actor";
const subs = new Set<() => void>();

/** The name the person typed on first load; sent as `actor` on every action. */
export const getActor = () => (typeof window === "undefined" ? "" : (window.localStorage.getItem(KEY) ?? ""));

export function setActor(name: string) {
  window.localStorage.setItem(KEY, name.trim());
  subs.forEach((f) => f());
}

/** null until the browser has answered (server render), "" when no name is stored yet. */
export function useActor(): string | null {
  return useSyncExternalStore(
    (cb) => {
      subs.add(cb);
      window.addEventListener("storage", cb);
      return () => {
        subs.delete(cb);
        window.removeEventListener("storage", cb);
      };
    },
    getActor,
    () => null,
  );
}
