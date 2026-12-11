-- Round 6, Tier 1. Owner: Session 2. Idempotent.
-- Who acknowledged and resolved an incident (the name typed in the browser), the monitoring window that follows
-- a confirmed fix, and the kind of incident (a prevention_breach is raised by a check that was live).
ALTER TABLE incidents ADD COLUMN IF NOT EXISTS acknowledged_by  text;
ALTER TABLE incidents ADD COLUMN IF NOT EXISTS resolved_by      text;
ALTER TABLE incidents ADD COLUMN IF NOT EXISTS monitoring_until timestamptz;
ALTER TABLE incidents ADD COLUMN IF NOT EXISTS kind             text NOT NULL DEFAULT 'incident';
ALTER TABLE incidents ADD COLUMN IF NOT EXISTS check_id         text;
