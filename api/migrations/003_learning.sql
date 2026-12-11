-- Round 6, Tier 2: the learning loop (SPEC 12). Owner: Session 2. Idempotent. Emptied by POST /api/sim/reset.
-- No foreign keys into incidents on purpose: reset truncates them together.

CREATE TABLE IF NOT EXISTS checks (
  check_id     text PRIMARY KEY,           -- CHK-001 ...
  name         text NOT NULL,
  template     text NOT NULL,              -- catalog template id (app/learning/catalog.py)
  params       jsonb NOT NULL DEFAULT '{}',
  status       text NOT NULL CHECK (status IN ('baseline','proposed','active','retired')),
  active_from  timestamptz,                -- virtual time it went live; evaluated on older rows too
  proposal_id  text,
  created_at   timestamptz NOT NULL        -- virtual time of the proposal
);

CREATE TABLE IF NOT EXISTS proposals (
  proposal_id  text PRIMARY KEY,           -- PRP-001 ...
  incident_id  text,
  created_at   timestamptz NOT NULL,       -- virtual
  status       text NOT NULL CHECK (status IN ('proposed','approved','rejected')),
  decided_by   text,
  decided_at   timestamptz,
  reject_reason text,
  body         jsonb NOT NULL              -- the Proposal as the agent drafted it, with ids filled in
);
CREATE INDEX IF NOT EXISTS proposals_incident_idx ON proposals (incident_id);
