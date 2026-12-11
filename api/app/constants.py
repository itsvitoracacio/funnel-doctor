"""Shared constants. Source of truth for the numbers the EDA established (see eda/ and db/root_causes.sql)."""

from datetime import UTC, datetime

SIM_START = datetime(2026, 4, 1, tzinfo=UTC)
SIM_END = datetime(2026, 10, 9, tzinfo=UTC)  # last tick 2026-10-08 23:59:59 UTC

# Value of one lead on a tier A, B or C account: $5.36M from 41 opportunities over 157 worked leads.
# Tier D, not-scored and no-account leads count $0. See the Prioritization tab of the EDA.
VALUE_PER_LEAD_USD = 34_166

P1_FORM_PREFIXES = (
    "frm_demo",
    "frm_partner",
)  # 24-hour response window; everything else (and imports) is P2 = 5 weekdays

FREEMAIL_DOMAINS = ("gmail.com", "yahoo.com", "outlook.com", "hotmail.com", "proton.me", "icloud.com")

# Regression oracle: the detection rules must reproduce these counts of items (db/root_causes.sql, rc.flag_long).
ORACLE_CAUSE_COUNTS = {"1a": 48, "2b": 28, "3a": 61}

# Learning mode, segment method (SPEC 12 steps 3 and 4).
WATCH_MIN = 5  # inputs after its start date before a segment can be listed
WATCH_CONFIDENCE = 0.5  # the rater's score a segment needs to go on the watchlist
PROMOTE_MIN = 15  # unworked inputs after its start date before a watch item opens an incident
OVERLAP_DROP = 0.85  # a segment that shares this much with a kept one is dropped
