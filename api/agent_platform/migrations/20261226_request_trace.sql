-- Manual opt-in structured trace migration. Do not apply automatically.
-- Events remain independent of actual execution and result authority.
CREATE TABLE IF NOT EXISTS dz_request_trace_events (
    event_id uuid PRIMARY KEY, attempt_id uuid NOT NULL,
    owner_id text NOT NULL, request_id uuid NOT NULL, goal_id uuid, phase integer,
    ordinal integer NOT NULL CHECK (ordinal BETWEEN 1 AND 384),
    stage text NOT NULL CHECK (length(stage)<=80), outcome text NOT NULL CHECK (length(outcome)<=32),
    operation_id text, parent_operation_id text, trace_id text, span_id text,
    tool_name text, capability_ref text, callback_ref text, parent_callback_ref text,
    offset_ms double precision NOT NULL, duration_ms double precision,
    reason_code text, exception_kind text, effect_certainty text NOT NULL,
    metadata jsonb NOT NULL CHECK (octet_length(metadata::text)<=2048),
    observed_at timestamptz NOT NULL,
    recorded_at timestamptz NOT NULL DEFAULT now(),
    UNIQUE(attempt_id,ordinal),
    CHECK ((goal_id IS NULL AND phase IS NULL) OR (goal_id IS NOT NULL AND phase BETWEEN 0 AND 5))
);
CREATE INDEX IF NOT EXISTS dz_request_trace_events_request
    ON dz_request_trace_events(request_id,owner_id,attempt_id,ordinal);
CREATE INDEX IF NOT EXISTS dz_request_trace_events_recorded
    ON dz_request_trace_events(recorded_at);
