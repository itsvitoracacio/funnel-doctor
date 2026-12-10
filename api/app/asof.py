"""As-of rules: how to see the source tables as they were at a virtual moment.

The source CSVs were pulled on 2026-10-08, so several columns describe *today*, not the past.
Treat each item below as a trap. Every query behind an `as_of` parameter must follow this file.
"""

# Event tables: a row exists at `as_of` only if its timestamp column is <= as_of.
EVENT_TIMESTAMP_COLUMN: dict[str, str] = {
    "form_submissions": "timestamp",
    "mql_events": "mql_timestamp",
    "mql_status_history": "changed_at",
    "routing_log": "assigned_at",
    "notifications_log": "sent_at",
    "ad_activity": "timestamp",
}

# Traps (derive the past, never read the "today" column):
#   mql_events.status_today / current_owner   -> status as of X = last mql_status_history.new_status with changed_at <= X
#   accounts.ad_owner                          -> current owner (after the 2026-09-01 moves). Owner as of X: apply
#                                                 territory_changes in reverse for rows with effective_date > X.
#   team.active                                -> today. Active as of X = (end_date IS NULL OR end_date > X::date).
#   territory_changes                          -> a row applies at X if effective_date <= X::date.
#   marketing_ops_changelog                    -> visible at X if date <= X::date.
#   contacts.lifecycle_stage                   -> today; do not use for the past.
#   notifications_log.delivered / error        -> known at sent_at (the failure is observable immediately).
#   weekly_report                              -> the team's own numbers; a week is only "reported" after it ends.
#
# Response windows (db/root_causes.sql, function rc.add_bdays): P1 = 24 hours; P2 = 5 weekdays (Mon-Fri), same time of
# day; a Saturday or Sunday start counts as Monday 00:00. A window still open at `as_of` means "in progress", never "failed".
