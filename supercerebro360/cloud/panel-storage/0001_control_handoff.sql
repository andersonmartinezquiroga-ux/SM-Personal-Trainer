-- Isolated owner-private Site handoff state. Not a Supabase migration or new job executor.
CREATE TABLE control_handoff (
  sequence INTEGER PRIMARY KEY,
  key TEXT NOT NULL UNIQUE,
  state TEXT NOT NULL CHECK(state IN ('requested','completed')),
  command_id INTEGER UNIQUE,
  CHECK ((state='requested' AND command_id IS NULL) OR
         (state='completed' AND command_id IS NOT NULL AND typeof(command_id)='integer' AND command_id > 0))
);

CREATE UNIQUE INDEX control_handoff_one_request ON control_handoff(state)
WHERE state='requested';
