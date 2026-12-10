"""Plain typed rows returned by the as-of data layer. All datetimes are timezone-aware UTC."""

from dataclasses import dataclass
from datetime import date, datetime


@dataclass(frozen=True)
class Mql:
    mql_id: str
    contact_id: str
    mql_timestamp: datetime
    form_id: str | None  # trigger_form_id; None for list imports
    submission_id: str | None
    source: str  # 'list_import' or a form source
    priority: str  # 'P1' | 'P2'
    window_end: datetime


@dataclass(frozen=True)
class InputItem:
    """A form submission or a list-import MQL: the thing the six-step pipeline checks."""

    item_id: str  # submission_id, or mql_id for list imports
    item_type: str  # 'form_submission' | 'list_import'
    timestamp: datetime
    contact_id: str
    form_id: str | None
    mql_id: str | None  # the MQL it created, if that MQL exists at as_of
    priority: str


@dataclass(frozen=True)
class Worked:
    """Whether an MQL counts as worked at a virtual moment (status moved off 'MQL' inside its window)."""

    mql_id: str
    window_end: datetime
    worked: bool
    worked_at: datetime | None
    changed_by: str | None  # AD | AE | routing tool, from mql_status_history.changed_by


@dataclass(frozen=True)
class Notification:
    mql_id: str
    channel: str
    recipient: str
    sent_at: datetime
    delivered: bool
    error: str | None


@dataclass(frozen=True)
class TerritoryChange:
    account_id: str
    old_ad: str
    new_ad: str
    effective_date: date


@dataclass(frozen=True)
class ChangelogEntry:
    date: date
    owner: str
    change: str
