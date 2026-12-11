"""Which table columns a segment may use, grouped by what they describe (SPEC 12 step 3).

The groups are data: add a column here and the proposer sees it, with no change to any prompt. The account is the most
structural group: a lead with no account has none of the account's properties, which is one fact (`has_account`).
Date columns and outcome columns never appear.
"""

from __future__ import annotations

ACCOUNT = (
    "Account (the company the lead belongs to). Every property here belongs to the account: a lead with no account "
    "has none of them, so they are all empty together and that is one fact, not many. has_account says whether the "
    "lead has one"
)
CONTACT = "Contact (the person)"
ORIGIN = "Where it came from"
ASSIGNMENT = "How it was assigned (incidental, use only if nothing above explains it)"
SYSTEM = "What the system did with it (routing and alert)"

GROUPS: dict[str, tuple[str, ...]] = {
    ACCOUNT: (
        "has_account",
        "fit_tier",
        "customer_status",
        "segment",
        "region",
        "account_country",
        "employee_band",
        "products_owned",
        "account_owner",
        "account_owner_name",
        "ad_owner",
        "cs_owner",
    ),
    CONTACT: (
        "lifecycle_stage",
        "contact_country",
        "seniority",
        "function",
        "title",
        "is_free_email",
        "email_domain",
    ),
    ORIGIN: (
        "item_type",
        "form_id",
        "form_source",
        "product_interest",
        "campaign_id",
        "campaign_type",
        "campaign_channel",
        "campaign_region",
        "campaign_product",
        "mql_source",
        "priority",
    ),
    ASSIGNMENT: ("owner_at_mql", "assigned_to", "assigned_ad_name", "assigned_ad_region"),
}

# Only for inputs that failed a system step: the columns that describe the failing steps.
STEP_GROUPS: dict[str, tuple[str, ...]] = {
    **GROUPS,
    SYSTEM: (
        "matched_by",
        "routing_reason",
        "assigned_by",
        "assigned_ad_gone_at_assignment",
        "assigned_to_is_old_ad",
        "alert_channel",
        "alert_delivered",
        "alert_error",
        "n_territory_changes",
    ),
}


def groups_for(target: str) -> dict[str, tuple[str, ...]]:
    return STEP_GROUPS if target == "step" else GROUPS


def columns_for(target: str) -> list[str]:
    return [c for cols in groups_for(target).values() for c in cols]


def guide(target: str) -> str:
    return "\n".join(f"- {k}: {', '.join(v)}" for k, v in groups_for(target).items())
