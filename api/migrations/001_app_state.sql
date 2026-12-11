-- App-state tables. Owned by Session 1 (data). Idempotent. Never dropped by `scripts/db.sh load`.
-- No foreign keys into the source tables on purpose: `load` drops and recreates those.
-- All timestamps named *_at that describe the simulated world are VIRTUAL time (UTC), not wall-clock.
-- Columns named created_at / sent_at_real / recorded_at are wall-clock.

CREATE TABLE IF NOT EXISTS sim_state (
  id            int PRIMARY KEY DEFAULT 1 CHECK (id = 1),
  sim_start     timestamptz NOT NULL,      -- first moment of the replay (2026-04-01 00:00 UTC)
  sim_end       timestamptz NOT NULL,      -- last moment (2026-10-09 00:00 UTC)
  frontier      timestamptz NOT NULL,      -- furthest virtual time the detection engine has processed (alerts only go out up to here)
  tick_seconds  int NOT NULL DEFAULT 86400,-- detection step; one tick = one daily check
  updated_at    timestamptz NOT NULL DEFAULT now()
);
INSERT INTO sim_state (id, sim_start, sim_end, frontier)
VALUES (1, '2026-04-01T00:00:00Z', '2026-10-09T00:00:00Z', '2026-04-01T00:00:00Z')
ON CONFLICT (id) DO NOTHING;

-- One incident per (cause_id, entity_key) episode. Status is DERIVED from timestamps at read time:
--   open         opened_at <= as_of and (resolved_at is null or resolved_at > as_of) and not acknowledged by as_of
--   acknowledged acknowledged_at <= as_of and still unresolved at as_of
--   resolved     resolved_at <= as_of
CREATE TABLE IF NOT EXISTS incidents (
  incident_id        text PRIMARY KEY,
  cause_id           text NOT NULL,          -- '1a' | '2b' | '3a' | 'generic:<step>' (see SPEC.md)
  entity_key         text NOT NULL,          -- what is broken: form id, AD user id, Slack channel, ...
  step               text NOT NULL,          -- capture | mql_created | routed | notified | sales_activity | status_updated
  title              text NOT NULL,
  severity           text NOT NULL CHECK (severity IN ('critical','high','medium')),
  opened_at          timestamptz NOT NULL,
  acknowledged_at    timestamptz,
  resolved_at        timestamptz,
  resolution_kind    text CHECK (resolution_kind IN ('auto','manual')),
  sla_ack_hours      int NOT NULL,
  sla_resolve_hours  int NOT NULL,
  created_at         timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX IF NOT EXISTS incidents_opened_idx ON incidents (opened_at);

-- Every failed item that belongs to an incident. Counts and value at any as_of = rows with found_at <= as_of.
CREATE TABLE IF NOT EXISTS incident_findings (
  incident_id  text NOT NULL REFERENCES incidents ON DELETE CASCADE,
  item_id      text NOT NULL,                -- submission_id (S...) or mql_id (M...)
  item_type    text NOT NULL CHECK (item_type IN ('form_submission','list_import')),
  found_at     timestamptz NOT NULL,
  value_usd    numeric NOT NULL DEFAULT 0,
  PRIMARY KEY (incident_id, item_id)
);

-- Append-only timeline (virtual time): detected, diagnosed, alert_sent, alert_failed, ack, sla_breach, updated, resolved.
CREATE TABLE IF NOT EXISTS incident_events (
  event_id     bigserial PRIMARY KEY,
  incident_id  text NOT NULL REFERENCES incidents ON DELETE CASCADE,
  at           timestamptz NOT NULL,
  kind         text NOT NULL,
  detail       jsonb NOT NULL DEFAULT '{}',
  created_at   timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX IF NOT EXISTS incident_events_incident_idx ON incident_events (incident_id, at);

-- Agent output, cached by hash of the evidence it saw. The demo can run on cached rows when the LLM is slow.
CREATE TABLE IF NOT EXISTS diagnoses (
  diagnosis_id      bigserial PRIMARY KEY,
  incident_id       text NOT NULL REFERENCES incidents ON DELETE CASCADE,
  context_hash      text NOT NULL,
  reason            text NOT NULL,
  root_cause        text NOT NULL,
  probable_solution text NOT NULL,
  confidence        real,
  source            text NOT NULL CHECK (source IN ('llm','template','cache')),
  model             text,
  trace_url         text,                    -- LangSmith run URL
  created_at        timestamptz NOT NULL DEFAULT now(),
  UNIQUE (incident_id, context_hash)
);

-- Every attempt to tell a human something, including failures. `virtual_at` = simulated moment, `sent_at_real` = wall-clock.
CREATE TABLE IF NOT EXISTS alert_deliveries (
  delivery_id   bigserial PRIMARY KEY,
  incident_id   text REFERENCES incidents ON DELETE CASCADE,   -- NULL for system alerts (watchdog)
  kind          text NOT NULL CHECK (kind IN ('opened','sla_breach','update','resolved','system')),
  channel       text NOT NULL CHECK (channel IN ('slack','email')),
  target        text NOT NULL,               -- '#funnel-doctor-alerts', an email address
  virtual_at    timestamptz,
  sent_at_real  timestamptz NOT NULL DEFAULT now(),
  status        text NOT NULL CHECK (status IN ('sent','failed','dry_run')),
  error         text,
  payload       jsonb NOT NULL DEFAULT '{}',
  external_ref  text                         -- Slack message ts / email id, for threading
);
CREATE INDEX IF NOT EXISTS alert_deliveries_incident_idx ON alert_deliveries (incident_id);

-- Written by the deep health check. The watchdog (GitHub Actions) calls it on a schedule.
CREATE TABLE IF NOT EXISTS heartbeats (
  heartbeat_id  bigserial PRIMARY KEY,
  recorded_at   timestamptz NOT NULL DEFAULT now(),
  source        text NOT NULL,               -- 'watchdog' | 'manual' | 'ui'
  ok            boolean NOT NULL,
  checks        jsonb NOT NULL DEFAULT '{}'  -- {"db": {"ok": true, "ms": 12}, "slack": {...}, "openai": {...}, "langsmith": {...}}
);
