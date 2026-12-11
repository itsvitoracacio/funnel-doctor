-- Round 13: the watchlist and the model-call cache of the learning loop (SPEC 12). Owner: Session 3. Idempotent.
-- `watch_items` is derived: reset empties it and a rewind erases what is stamped after the target day.
-- `llm_cache` is not derived: a model call is a pure function of its inputs, so reset keeps it.

CREATE TABLE IF NOT EXISTS watch_items (
  id                    text PRIMARY KEY,           -- WCH-001 ...
  target                text NOT NULL CHECK (target IN ('sales', 'step')),  -- which inputs it is about
  segment_key           text NOT NULL,              -- normalized WHERE clause: a segment is listed once
  segment               jsonb NOT NULL,             -- WatchSegment
  where_clause          text NOT NULL,
  start_date            date NOT NULL,
  n_after               integer NOT NULL,
  unworked_after        integer NOT NULL,
  share_before          double precision,
  confidence            double precision NOT NULL,
  rationale             text NOT NULL,
  status                text NOT NULL CHECK (status IN ('suspected', 'promoted', 'dismissed')),
  first_seen_at         timestamptz NOT NULL,       -- virtual
  last_checked_at       timestamptz NOT NULL,       -- virtual
  dismissed_at          timestamptz,
  dismissed_reason      text,
  disproved_by_item_id  text,
  promoted_at           timestamptz,
  promoted_incident_id  text
);
CREATE UNIQUE INDEX IF NOT EXISTS watch_items_key_idx ON watch_items (target, segment_key);

CREATE TABLE IF NOT EXISTS llm_cache (
  key        text PRIMARY KEY,                      -- hash of kind, model and prompt
  kind       text NOT NULL,                         -- propose, refine, rate
  model      text NOT NULL,
  response   jsonb NOT NULL,
  trace_url  text,
  created_at timestamptz NOT NULL DEFAULT now()
);
