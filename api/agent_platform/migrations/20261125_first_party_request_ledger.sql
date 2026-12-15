-- Run with the existing agent database migration role before enabling request IDs.
-- An accepted request is never implicitly retried, even after worker loss.
CREATE TABLE IF NOT EXISTS dz_first_party_chat_requests (
    owner_id text NOT NULL CHECK (length(owner_id) BETWEEN 1 AND 160),
    request_id uuid NOT NULL,
    fingerprint char(64) NOT NULL,
    conversation_id uuid NOT NULL,
    status text NOT NULL CHECK (status IN ('accepted','completed','uncertain')),
    response jsonb,
    cancel_requested boolean NOT NULL DEFAULT false,
    created_at timestamptz NOT NULL DEFAULT now(),
    updated_at timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY (owner_id, request_id),
    CHECK ((status = 'completed') = (response IS NOT NULL))
);
CREATE INDEX IF NOT EXISTS dz_first_party_chat_requests_owner_updated
    ON dz_first_party_chat_requests(owner_id, updated_at DESC);
-- Retain IDs for as long as client retry remains possible. Do not delete
-- uncertain entries or reuse a request ID to execute a second time.

ALTER TABLE dz_first_party_chat_requests ADD COLUMN IF NOT EXISTS cancel_requested boolean NOT NULL DEFAULT false;

-- Optional public execution projection. No model text, arguments or private tool payloads.
ALTER TABLE dz_first_party_chat_requests ADD COLUMN IF NOT EXISTS progress_events jsonb NOT NULL DEFAULT '[]'::jsonb;

-- Optional operator-only diagnostic metadata for uncertain requests; never used for replay.
ALTER TABLE dz_first_party_chat_requests ADD COLUMN IF NOT EXISTS failure_evidence jsonb;

-- First authenticated client receipt; separate from authoritative ledger timestamps.
ALTER TABLE dz_first_party_chat_requests ADD COLUMN IF NOT EXISTS client_received_at timestamptz;

-- Optional client-reported elapsed durations only; never used for authority.
ALTER TABLE dz_first_party_chat_requests ADD COLUMN IF NOT EXISTS client_delivery_metrics jsonb;

-- Fixed-category daily client counts, no raw analytics events.
CREATE TABLE IF NOT EXISTS dz_client_daily_activity (
    owner_id text NOT NULL,
    day date NOT NULL,
    surface text NOT NULL CHECK(surface IN ('browser','android')),
    event text NOT NULL CHECK(event IN ('conversation_opened','client_error','request_unconfirmed','response_applied')),
    event_count integer NOT NULL CHECK(event_count BETWEEN 1 AND 1000),
    PRIMARY KEY(owner_id,day,surface,event)
);

-- Observational execution journal, independent of authoritative request state.

CREATE TABLE IF NOT EXISTS dz_execution_journal (
    attempt_id uuid NOT NULL,
    owner_id text NOT NULL,
    request_id uuid NOT NULL,
    goal_id uuid,
    phase integer,
    ordinal integer NOT NULL CHECK (ordinal BETWEEN 0 AND 1512),
    event text NOT NULL CHECK (event IN ('scope_started','callback_started',
        'callback_finished','writer_checkpoint','scope_ended')),
    kind text CHECK (kind IN ('model','tool')),
    family text,
    offset_ms double precision,
    duration_ms double precision,
    outcome text CHECK (outcome IN ('returned','failed','unknown','approval_required',
        'scope_returned','scope_raised','scope_cancelled','phase_committed','phase_stopped',
        'scope_ended_unconfirmed')),
    omitted integer,
    recorded_at timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY(attempt_id,ordinal),
    CHECK ((goal_id IS NULL AND phase IS NULL) OR
           (goal_id IS NOT NULL AND phase BETWEEN 0 AND 5))
);
CREATE INDEX IF NOT EXISTS dz_execution_journal_request
    ON dz_execution_journal(request_id,owner_id,recorded_at);
CREATE INDEX IF NOT EXISTS dz_execution_journal_recorded
    ON dz_execution_journal(recorded_at);

-- Private admission snapshot, separate from the terminal response invariant.
ALTER TABLE dz_first_party_chat_requests ADD COLUMN IF NOT EXISTS objective_admission jsonb;

-- One stable automatic foreground successor per original objective; no external replay.
ALTER TABLE dz_first_party_chat_requests ADD COLUMN IF NOT EXISTS recovery_child_id uuid;
ALTER TABLE dz_first_party_chat_requests ADD COLUMN IF NOT EXISTS recovery_claimed_at timestamptz;
ALTER TABLE dz_first_party_chat_requests ADD COLUMN IF NOT EXISTS recovery_operations jsonb;

ALTER TABLE dz_first_party_chat_requests ADD COLUMN IF NOT EXISTS recovery_attempts integer NOT NULL DEFAULT 0;

-- NULL is legacy/unknown; false is an authoritative pre-dispatch fence.
ALTER TABLE dz_first_party_chat_requests ADD COLUMN IF NOT EXISTS foreground_dispatch_started boolean;

-- Link signed personal processes to their exact foreground request.
ALTER TABLE IF EXISTS dz_computer_allocations ADD COLUMN IF NOT EXISTS foreground_request_id uuid;
ALTER TABLE IF EXISTS dz_computer_allocations ADD COLUMN IF NOT EXISTS foreground_operation_sha256 text;
ALTER TABLE IF EXISTS dz_computer_allocations ADD COLUMN IF NOT EXISTS foreground_return_sha256 text;

-- Root-pinned scheduler claim and inert proposal, separate from terminal response.
ALTER TABLE dz_first_party_chat_requests ADD COLUMN IF NOT EXISTS workflow_recovery_claim jsonb;
ALTER TABLE dz_first_party_chat_requests ADD COLUMN IF NOT EXISTS workflow_recovery_draft jsonb;

ALTER TABLE IF EXISTS dz_computer_allocations ADD COLUMN IF NOT EXISTS foreground_effect_sha256 text;
ALTER TABLE IF EXISTS dz_computer_allocations ADD COLUMN IF NOT EXISTS foreground_readonly boolean;
