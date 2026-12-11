"""In-memory stand-in for the two tables this session writes, so tests need no database."""

from contextlib import contextmanager
from datetime import UTC, datetime
from typing import Any


class _Cur:
    def __init__(self, rows: list[dict]):
        self._rows = rows

    def fetchone(self):
        return self._rows[0] if self._rows else None

    def fetchall(self):
        return self._rows


class FakeConn:
    def __init__(self):
        self.diagnoses: list[dict[str, Any]] = []
        self.deliveries: list[dict[str, Any]] = []

    @contextmanager
    def transaction(self):
        yield

    def execute(self, sql: str, params: tuple = ()):
        s = " ".join(sql.split())
        if s.startswith("SELECT") and "FROM diagnoses" in s and "context_hash" in s:
            iid, h = params
            return _Cur([r for r in self.diagnoses if r["incident_id"] == iid and r["context_hash"] == h])
        if s.startswith("SELECT") and "FROM diagnoses" in s:
            return _Cur([r for r in reversed(self.diagnoses) if r["incident_id"] == params[0]][:1])
        if s.startswith("INSERT INTO diagnoses"):
            iid, h, reason, root, fix, conf, source, model, trace = params
            row = dict(
                incident_id=iid, context_hash=h, reason=reason, root_cause=root, probable_solution=fix,
                confidence=conf, source=source, model=model, trace_url=trace,
            )  # fmt: skip
            old = next(
                (r for r in self.diagnoses if r["incident_id"] == iid and r["context_hash"] == h), None
            )
            if old is None:
                self.diagnoses.append(row)
            elif old["source"] == "template":
                old.update(row)
            return _Cur([])
        if s.startswith("SELECT external_ref"):
            hit = [
                r for r in self.deliveries
                if r["incident_id"] == params[0] and r["channel"] == "slack" and r["status"] == "sent"
                and r["external_ref"]
            ]  # fmt: skip
            return _Cur(hit[:1])
        if s.startswith("SELECT payload FROM alert_deliveries"):
            hit = [
                r for r in self.deliveries
                if r["incident_id"] == params[0] and r["channel"] == "slack" and r["status"] in ("sent", "dry_run")
            ]  # fmt: skip
            return _Cur(hit[-1:])
        if s.startswith("SELECT 1 FROM alert_deliveries"):
            iid, kind, at, channel, statuses = params
            hit = [
                r for r in self.deliveries
                if (r["incident_id"], r["kind"], r["virtual_at"], r["channel"]) == (iid, kind, at, channel)
                and r["status"] in statuses
            ]  # fmt: skip
            return _Cur(hit[:1])
        if s.startswith("INSERT INTO alert_deliveries"):
            iid, kind, channel, target, at, status, error, payload, ref = params
            row = dict(
                delivery_id=len(self.deliveries) + 1, incident_id=iid, kind=kind, channel=channel, target=target,
                virtual_at=at, sent_at_real=datetime.now(UTC), status=status, error=error, external_ref=ref,
                payload=payload.obj if hasattr(payload, "obj") else payload,
            )  # fmt: skip
            self.deliveries.append(row)
            return _Cur([row])
        raise AssertionError(f"unexpected SQL: {s[:80]}")
