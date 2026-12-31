CREATE TABLE IF NOT EXISTS sst_chunks (
    id text PRIMARY KEY,
    revision text NOT NULL,
    audience text NOT NULL CHECK (audience IN ('student','editor')),
    page integer NOT NULL,
    heading text NOT NULL,
    passage text NOT NULL,
    links jsonb NOT NULL
);
CREATE TABLE IF NOT EXISTS sst_active (
    source text PRIMARY KEY,
    revision text NOT NULL
);
CREATE TABLE IF NOT EXISTS sst_imports (
    sequence bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    digest text NOT NULL,
    state text NOT NULL DEFAULT 'pending',
    revision text
);
