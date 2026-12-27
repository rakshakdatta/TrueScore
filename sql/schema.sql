-- Additive, repeatable local schema. No existing run or result is rewritten.
CREATE TABLE IF NOT EXISTS cases (
    hash text PRIMARY KEY,
    case_id text NOT NULL,
    content jsonb NOT NULL,
    created_at timestamptz NOT NULL DEFAULT now()
);
CREATE TABLE IF NOT EXISTS runs (
    id uuid PRIMARY KEY,
    name text NOT NULL,
    model text NOT NULL,
    prompt_text text NOT NULL,
    prompt_hash text NOT NULL,
    dataset_hash text NOT NULL,
    settings jsonb NOT NULL,
    status text NOT NULL DEFAULT 'queued' CHECK (status IN ('queued','running','completed','paused','failed')),
    created_at timestamptz NOT NULL DEFAULT now(),
    finished_at timestamptz,
    last_error text,
    parent_id uuid REFERENCES runs(id),
    attempts_authorized integer NOT NULL DEFAULT 0
);
CREATE TABLE IF NOT EXISTS run_cases (
    run_id uuid NOT NULL REFERENCES runs(id),
    case_hash text NOT NULL REFERENCES cases(hash),
    case_id text NOT NULL,
    trial integer NOT NULL DEFAULT 1 CHECK (trial > 0),
    position integer NOT NULL,
    PRIMARY KEY (run_id, case_id, trial)
);
CREATE TABLE IF NOT EXISTS results (
    id bigserial PRIMARY KEY,
    run_id uuid NOT NULL,
    case_id text NOT NULL,
    trial integer NOT NULL,
    raw_reply text,
    passed boolean,
    score double precision CHECK (score >= 0 AND score <= 1),
    reason text,
    error text,
    error_kind text CHECK (error_kind IS NULL OR error_kind IN ('api','scorer','interrupted')),
    latency_ms double precision NOT NULL DEFAULT 0,
    usage jsonb NOT NULL DEFAULT '{}',
    created_at timestamptz NOT NULL DEFAULT now(),
    UNIQUE (run_id, case_id, trial),
    FOREIGN KEY (run_id, case_id, trial) REFERENCES run_cases(run_id, case_id, trial)
);
CREATE TABLE IF NOT EXISTS call_attempts (
    id bigserial PRIMARY KEY,
    run_id uuid NOT NULL REFERENCES runs(id),
    case_id text NOT NULL,
    trial integer NOT NULL,
    model text NOT NULL,
    state text NOT NULL DEFAULT 'reserved' CHECK (state IN ('reserved','received','failed','uncertain')),
    reserved_at timestamptz NOT NULL DEFAULT now(),
    completed_at timestamptz,
    raw_reply text,
    usage jsonb NOT NULL DEFAULT '{}',
    http_status integer,
    error text
);
CREATE INDEX IF NOT EXISTS attempts_time_idx ON call_attempts(reserved_at);
CREATE INDEX IF NOT EXISTS attempts_run_idx ON call_attempts(run_id,case_id,trial);
CREATE TABLE IF NOT EXISTS score_revisions (
    id uuid PRIMARY KEY,
    run_id uuid NOT NULL REFERENCES runs(id),
    scorer_version text NOT NULL,
    created_at timestamptz NOT NULL DEFAULT now(),
    scores jsonb NOT NULL
);
CREATE TABLE IF NOT EXISTS app_meta (
    key text PRIMARY KEY,
    value jsonb NOT NULL
);
ALTER TABLE runs ADD COLUMN IF NOT EXISTS scorer_version text NOT NULL DEFAULT '1.0.0';
