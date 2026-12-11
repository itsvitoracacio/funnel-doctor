"use client";

import type { S } from "@/lib/api";
import { useApi, type Async } from "@/lib/hooks";

/** GET /api/watchlist item (round 13 contract). Replace with `S["WatchItem"]` once S3's endpoint is in `api-types.ts`. */
export type WatchItem = {
  id: string;
  segment: S["Cut"] & { where_text: string };
  start_date: string;
  n_after: number;
  unworked_after: number;
  share_before: number;
  confidence: number;
  rationale: string;
  status: "suspected" | "promoted" | "dismissed";
  first_seen_at: string;
  last_checked_at: string;
  dismissed_at: string | null;
  dismissed_reason: string | null;
  disproved_by_item_id: string | null;
  promoted_incident_id: string | null;
};

/** GET /api/opportunities (round 13 contract; the exact shape is pending S2, see docs/requests/s4-opportunities-shape.md). */
export type Opportunities = {
  total: number;
  weeks: { week_start: string; count: number; samples: { item_id: string; email?: string | null; last_activity_at?: string | null }[] }[];
};

const cut = (where_text: string, support: number, total: number, starts_at: string, conditions: S["Cut"]["conditions"]): WatchItem["segment"] => ({
  where_text,
  conditions,
  support,
  total,
  purity: support / total,
  starts_at,
  chance_matches: 0,
});

/** Mock data, used only while the endpoints are not served (404). */
const MOCK_WATCH: WatchItem[] = [
  {
    id: "W-0007",
    segment: cut("Form is Newsletter signup and Free email is true", 31, 31, "2026-06-30", [
      { dimension: "form_id", value: "frm_newsletter" },
      { dimension: "free_email", value: "true" },
    ]),
    start_date: "2026-06-30",
    n_after: 31,
    unworked_after: 31,
    share_before: 0.12,
    confidence: 0.82,
    rationale: "Every input since 30 Jun is unworked and the share before was 12%: a visible change at the date.",
    status: "promoted",
    first_seen_at: "2026-07-13T06:00:00Z",
    last_checked_at: "2026-07-27T06:00:00Z",
    dismissed_at: null,
    dismissed_reason: null,
    disproved_by_item_id: null,
    promoted_incident_id: "INC-3a-mql-emea",
  },
  {
    id: "W-0011",
    segment: cut("Account tier is D or not set, and Priority is not P1", 9, 9, "2026-07-01", [
      { dimension: "account_tier", value: "D or none" },
      { dimension: "priority", value: "not P1" },
    ]),
    start_date: "2026-07-01",
    n_after: 9,
    unworked_after: 9,
    share_before: 0.31,
    confidence: 0.64,
    rationale: "Nine inputs, all unworked, still below the 15 needed to promote.",
    status: "suspected",
    first_seen_at: "2026-07-24T06:00:00Z",
    last_checked_at: "2026-10-08T06:00:00Z",
    dismissed_at: null,
    dismissed_reason: null,
    disproved_by_item_id: null,
    promoted_incident_id: null,
  },
  {
    id: "W-0013",
    segment: cut("Lead source is Partner referral", 6, 6, "2026-08-12", [{ dimension: "lead_source", value: "partner_referral" }]),
    start_date: "2026-08-12",
    n_after: 6,
    unworked_after: 6,
    share_before: 0.2,
    confidence: 0.55,
    rationale: "Small and recent; the date fits a change in assignment.",
    status: "suspected",
    first_seen_at: "2026-08-26T06:00:00Z",
    last_checked_at: "2026-10-08T06:00:00Z",
    dismissed_at: null,
    dismissed_reason: null,
    disproved_by_item_id: null,
    promoted_incident_id: null,
  },
  {
    id: "W-0009",
    segment: cut("Country is Brazil", 7, 7, "2026-07-08", [{ dimension: "country", value: "BR" }]),
    start_date: "2026-07-08",
    n_after: 8,
    unworked_after: 7,
    share_before: 0.4,
    confidence: 0.51,
    rationale: "Seven of eight unworked after the date.",
    status: "dismissed",
    first_seen_at: "2026-07-20T06:00:00Z",
    last_checked_at: "2026-07-22T06:00:00Z",
    dismissed_at: "2026-07-22T06:00:00Z",
    dismissed_reason: "A seller worked an input inside the segment after its start date.",
    disproved_by_item_id: "itm_00412",
    promoted_incident_id: null,
  },
];

const MOCK_OPP: Opportunities = {
  total: 23,
  weeks: [
    { week_start: "2026-09-28", count: 6, samples: ["itm_01021", "itm_01034", "itm_01040", "itm_01047", "itm_01052"].map((item_id) => ({ item_id })) },
    { week_start: "2026-09-21", count: 9, samples: ["itm_00977", "itm_00981", "itm_00990", "itm_00998", "itm_01003"].map((item_id) => ({ item_id })) },
    { week_start: "2026-09-14", count: 5, samples: ["itm_00921", "itm_00925", "itm_00930", "itm_00938", "itm_00941"].map((item_id) => ({ item_id })) },
    { week_start: "2026-09-07", count: 3, samples: ["itm_00880", "itm_00884", "itm_00890"].map((item_id) => ({ item_id })) },
  ],
};

/** Serve the real endpoint; fall back to the mock only when it does not exist yet (404). */
function useWithMock<T>(real: Async<T>, mock: () => T): Async<T> & { mock: boolean } {
  const missing = !!real.error && real.error.startsWith("404");
  return missing ? { data: mock(), error: null, loading: false, reload: real.reload, mock: true } : { ...real, mock: false };
}

export function useWatchlist(asOf: string | undefined, status: string | null) {
  const real = useApi<WatchItem[]>("/api/watchlist", { as_of: asOf, status });
  return useWithMock(real, () => MOCK_WATCH.filter((w) => (!status || w.status === status) && (!asOf || w.first_seen_at <= asOf)));
}

export function useOpportunities(asOf: string | undefined) {
  const real = useApi<Opportunities>("/api/opportunities", { as_of: asOf });
  return useWithMock(real, () => ({ ...MOCK_OPP, weeks: MOCK_OPP.weeks.filter((w) => !asOf || w.week_start <= asOf.slice(0, 10)) }));
}
