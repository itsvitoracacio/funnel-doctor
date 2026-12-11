import type { components } from "@/lib/api-types";

export type S = components["schemas"];
export type Step = S["StepResult"]["step"];
export type StepStatus = S["StepResult"]["status"];

export const API = process.env.NEXT_PUBLIC_API_URL ?? "http://localhost:8000";

export const STEPS: { id: Step; short: string }[] = [
  { id: "capture", short: "cap" },
  { id: "mql_created", short: "mql" },
  { id: "routed", short: "rte" },
  { id: "notified", short: "ntf" },
  { id: "sales_activity", short: "act" },
  { id: "status_updated", short: "sts" },
];

/** Step names are nouns everywhere in the UI, never past-tense outcomes. */
export const STEP_LABEL: Record<string, string> = {
  capture: "Capture",
  mql_created: "MQL creation",
  routed: "Routing",
  notified: "Notification",
  sales_activity: "Sales activity",
  status_updated: "Status update",
};
export const stepLabel = (s?: string | null) => (s ? (STEP_LABEL[s] ?? s) : "");

export async function api<T>(
  path: string,
  params?: Record<string, string | number | undefined | null>,
  init?: RequestInit,
): Promise<T> {
  const url = new URL(path, API);
  for (const [k, v] of Object.entries(params ?? {})) {
    if (v !== undefined && v !== null && v !== "") url.searchParams.set(k, String(v));
  }
  const res = await fetch(url, {
    ...init,
    headers: { "content-type": "application/json", ...init?.headers },
  });
  if (!res.ok) {
    const body = await res.text().catch(() => "");
    throw new Error(`${res.status} ${res.statusText}${body ? `: ${body.slice(0, 200)}` : ""}`);
  }
  return res.json() as Promise<T>;
}

export function post<T>(path: string, body?: unknown): Promise<T> {
  return api<T>(path, undefined, {
    method: "POST",
    body: body === undefined ? undefined : JSON.stringify(body),
  });
}

export const refresh = () => window.dispatchEvent(new Event("fd:refresh"));

/** A failure at the status step with seller activity already logged: work happened, the status just was not moved. Not an alert. */
export const isPendingFix = (e: Pick<S["EventSummary"], "cause_id" | "steps">) =>
  e.cause_id === "generic:status_updated" && e.steps.sales_activity === "ok";
