# Request: a step trace tree and the contact's name on events

From: S4 (web). To: S2 (API).

## 1. Contact name

`EventDetail` has `contact_email` and `contact_id` but no name. The side panel shows `contact_id · name` and copies the email on click. Needed: `contact_name?: string | null` (first and last name) on `EventSummary` and `EventDetail`. Until then the panel shows `contact_id · email`.

## 2. Step trace

The panel shows each step as an expandable trace: ordered nodes with an indentation depth, e.g. for MQL creation:

- depth 0: submission matched with contact (`contact_id`)
- depth 1: read `first_name`, `last_name`
- depth 0: MQL creation event
- depth 1: fields filled on the MQL

For routing: contact matched with account (`account_id`), read `ad_owner`, the routing event, the routing log (`assigned_to`, `assigned_by`, `reason`), plus the checks we set. An error is a node one level deeper than the node that failed.

Today the web builds these nodes in `components/event-detail.tsx` from `steps_detail[].lookups`, by step id. That works for the rows the API already returns but cannot show `assigned_by`, the fields filled on the MQL, or the checks as such.

Needed on `StepResult`: `trace: { depth: number; kind: "match" | "read" | "event" | "write" | "check" | "error"; text: string; fields?: string[]; ok: boolean }[]`, in display order. The web renders it directly and drops its own builder.

## 3. Checks, and when each one began to exist

The trace must not show a check on an event from before that check existed (a week-1 event predates "is the owner active?"). A check only exists once an incident's resolution adds it, and from then on a failing check alerts right away (unless that floods the owner or clashes with another alert rule).

The web has no way to know this today, so it shows no checks at all: only what the step read and produced. Needed: a checks registry (`check_id`, `description`, `introduced_by_incident`, `active_from`), and in each step's `trace` a `check` node only when `event.timestamp >= active_from`. Whether a newly active check alerts at once is an API and alerting decision, not a web one.

## 4. Full rows in the lookups

The trace shows each property of the record a step created, with its value (`contact_id = P4717`). The `mql_events` lookup returns only `mql_id`, `mql_timestamp`, `priority`; the `routing_log` lookup only `assigned_to`, `assigned_at`, `reason`. Needed: those lookups return the whole row (all `mql_events` columns; `routing_id` and `assigned_by` for `routing_log`). The web already prints every property it knows a value for and shows the bare name for the rest.
