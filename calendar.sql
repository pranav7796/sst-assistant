CREATE TABLE IF NOT EXISTS batch_events (
  id integer GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
  kind text NOT NULL CHECK (kind IN ('assignment','exam')),
  title text NOT NULL,
  subject text NOT NULL,
  due timestamptz NOT NULL,
  minutes integer NOT NULL CHECK (minutes BETWEEN 5 AND 6000)
);
