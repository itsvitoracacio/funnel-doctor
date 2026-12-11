import type { S } from "@/lib/api";

/** Plain-language names and one-line meanings for the check templates (api/app/learning/catalog.py). */
export const TEMPLATE: Record<string, { name: string; flags: string }> = {
  delivery_failed: { name: "Alert delivery failed", flags: "MQLs whose alert was sent and failed to deliver." },
  import_without_alert: { name: "List import with no alert", flags: "MQLs created by a list import that never got an alert." },
  slow_notification: { name: "Alert sent late", flags: "MQLs whose alert went out hours after the MQL was created." },
  notified_before_routed: { name: "Alert sent before routing", flags: "MQLs whose alert was sent before an owner was assigned." },
  owner_inactive: { name: "Owner inactive at assignment", flags: "MQLs assigned to someone who had already left the team." },
  owner_is_old_ad: { name: "Owner is the old AD", flags: "MQLs assigned to the previous owner of an account after a territory change." },
  routed_to_system_queue: { name: "Routed to the system queue", flags: "MQLs that went to the system queue instead of a person." },
  mql_not_routed: { name: "MQL never routed", flags: "MQLs with no owner assigned after the grace period." },
  slow_routing: { name: "Routed late", flags: "MQLs that waited too long for an owner." },
  account_without_owner: { name: "Contact has no account", flags: "MQLs whose contact has no account, so no owner can be found from a territory." },
  form_without_mql: { name: "Form submission without an MQL", flags: "Form submissions that never became an MQL." },
  freemail_without_mql: { name: "Free-mail submission without an MQL", flags: "Submissions from free-mail addresses that never became an MQL." },
  customer_without_mql: { name: "Customer submission without an MQL", flags: "Submissions from existing customers that never became an MQL." },
  activity_without_status_update: { name: "Activity logged, status not updated", flags: "MQLs a seller worked on without ever moving the status." },
};

const human = (s: string) => s.replace(/_/g, " ");

export function templateName(id: string | undefined, fallback?: string) {
  return (id && TEMPLATE[id]?.name) || human(id ?? fallback ?? "check");
}

const yes = (v: string) => v === "true";

/** One cut condition as a sentence: "Contact has no account". */
export function condSentence(c: S["CutCondition"]): string {
  const v = c.value;
  const t = (a: string, b: string) => (yes(v) ? a : b);
  switch (c.dimension) {
    case "has_account":
      return t("Contact has an account", "Contact has no account");
    case "free_email":
      return t("Email is a free-mail address", "Email is not a free-mail address");
    case "account_has_territory_change":
      return t("Account had a territory change", "Account had no territory change");
    case "owner_inactive_at_assignment":
      return t("Owner had already left when assigned", "Owner was still active when assigned");
    case "owner_is_old_ad":
      return t("Owner is the account's previous owner", "Owner is not the account's previous owner");
    case "notification_delivered":
      return t("Alert was delivered", "Alert was not delivered");
    case "form_id":
      return `Form is ${v}`;
    case "item_type":
      return `Input is a ${human(v)}`;
    case "priority":
      return `Priority is ${v}`;
    case "weekday":
      return `Submitted on a ${v}`;
    case "week":
      return `Submitted in week ${v}`;
    case "hour_band":
      return `Submitted in the ${v}`;
    case "fit_tier":
      return `Fit tier is ${v}`;
    case "customer_status":
      return `Customer status is ${human(v)}`;
    case "mql_source":
      return `MQL source is ${human(v)}`;
    case "assigned_to":
      return `Owner is ${v}`;
    case "assigned_by":
      return `Assigned by ${v}`;
    case "routing_reason":
      return `Routing reason is ${human(v)}`;
    case "notification_channel":
      return `Alert channel is ${v}`;
    case "notification_error":
      return `Alert error is ${v}`;
    default:
      return `${human(c.dimension)} is ${human(v)}`;
  }
}

export const condText = (conds: S["CutCondition"][]) => conds.map(condSentence).join(" and ");

const pct = (n: number) => `${Math.round(n * 1000) / 10}%`;
export { pct };

const STRUCTURAL = new Set(["has_account", "free_email", "account_has_territory_change", "owner_inactive_at_assignment", "owner_is_old_ad", "notification_delivered"]);

/** Why a runner-up cut ranked below the chosen one. Ranking: purity (rounded to 2 places), then support, then fewer conditions. */
export function whyLower(alt: S["Cut"], best: S["Cut"]): string {
  const r = (c: S["Cut"]) => Math.round((c.support / Math.max(1, c.total)) * 100) / 100;
  if (r(alt) < r(best)) return `less pure: ${pct(alt.purity)} of its inputs went unworked, against ${pct(best.purity)}`;
  if (alt.support < best.support) return `explains fewer unworked inputs: ${alt.support} against ${best.support}`;
  if (alt.conditions.length > best.conditions.length) return `needs ${alt.conditions.length} conditions where ${best.conditions.length} was enough`;
  const structural = (c: S["Cut"]) => c.conditions.every((x) => STRUCTURAL.has(x.dimension));
  if (structural(best) && !structural(alt)) return "same purity and size, but it describes an attribute value, not a structural feature";
  return "same purity and size; the chosen cut came first in the search order";
}

export const rowsText = (n: number | null | undefined) => (n == null ? "an unknown number of rows" : `${n} ${n === 1 ? "row" : "rows"}`);
