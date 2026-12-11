-- Incidents group by root cause (SPEC 3). `group_key` identifies the group; `entity_key` lists its members.
ALTER TABLE incidents ADD COLUMN IF NOT EXISTS group_key text;
