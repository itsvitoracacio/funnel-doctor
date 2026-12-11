-- Round 13: what `POST /api/sim/rewind` needs to know about when the engine wrote something. Owner: Session 1. Idempotent.
-- The engine stamps findings with the moment the failure was observable, which can be days before the tick that
-- attached them (a form joins a group and brings its history). Dates alone cannot say which tick wrote a row, so the
-- database records the frontier at write time: a row written during the tick of day T carries the frontier of day T-1.
-- A row belongs to a tick after day D's end exactly when that frontier is at or after D's end.

ALTER TABLE incident_findings ADD COLUMN IF NOT EXISTS recorded_after timestamptz;

CREATE OR REPLACE FUNCTION incident_findings_stamp() RETURNS trigger AS $$
BEGIN
  IF NEW.recorded_after IS NULL THEN
    NEW.recorded_after := (SELECT frontier FROM sim_state WHERE id = 1);
  END IF;
  RETURN NEW;
END $$ LANGUAGE plpgsql;

DROP TRIGGER IF EXISTS incident_findings_stamp ON incident_findings;
CREATE TRIGGER incident_findings_stamp BEFORE INSERT ON incident_findings
  FOR EACH ROW EXECUTE FUNCTION incident_findings_stamp();

-- The state an incident had before the engine changed it (title, members, severity, SLA), with the frontier at that
-- time, so a rewind can put it back.
CREATE TABLE IF NOT EXISTS incident_revisions (
  revision_id  bigserial PRIMARY KEY,
  incident_id  text NOT NULL REFERENCES incidents ON DELETE CASCADE,
  recorded_after timestamptz,
  before       jsonb NOT NULL
);
CREATE INDEX IF NOT EXISTS incident_revisions_incident_idx ON incident_revisions (incident_id, revision_id);

CREATE OR REPLACE FUNCTION incidents_revise() RETURNS trigger AS $$
BEGIN
  INSERT INTO incident_revisions (incident_id, recorded_after, before)
  VALUES (OLD.incident_id, (SELECT frontier FROM sim_state WHERE id = 1),
          jsonb_build_object('entity_key', OLD.entity_key, 'title', OLD.title, 'severity', OLD.severity,
                             'sla_ack_hours', OLD.sla_ack_hours, 'sla_resolve_hours', OLD.sla_resolve_hours));
  RETURN NEW;
END $$ LANGUAGE plpgsql;

DROP TRIGGER IF EXISTS incidents_revise ON incidents;
CREATE TRIGGER incidents_revise BEFORE UPDATE ON incidents
  FOR EACH ROW WHEN (OLD.entity_key IS DISTINCT FROM NEW.entity_key OR OLD.title IS DISTINCT FROM NEW.title
                     OR OLD.severity IS DISTINCT FROM NEW.severity
                     OR OLD.sla_ack_hours IS DISTINCT FROM NEW.sla_ack_hours
                     OR OLD.sla_resolve_hours IS DISTINCT FROM NEW.sla_resolve_hours)
  EXECUTE FUNCTION incidents_revise();
