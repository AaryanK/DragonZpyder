CREATE TABLE IF NOT EXISTS dz_native_workflows (
 goal_id uuid PRIMARY KEY,owner_id text NOT NULL,session_hash text NOT NULL,
 request_id uuid NOT NULL,conversation_id uuid NOT NULL,plan jsonb NOT NULL,
 plan_sha256 char(64) NOT NULL,ceiling_usd numeric(20,10) NOT NULL CHECK(ceiling_usd>0),
 state text NOT NULL CHECK(state IN ('preparing','active','inflight','completed','blocked','cancelled','uncertain')),
 next_sequence integer NOT NULL DEFAULT 0 CHECK(next_sequence>=0),
 cancel_requested boolean NOT NULL DEFAULT false,blocked_reason text,
 created_at timestamptz NOT NULL DEFAULT now(),updated_at timestamptz NOT NULL DEFAULT now(),
 UNIQUE(owner_id,request_id)
);
CREATE TABLE IF NOT EXISTS dz_native_workflow_phases (
 goal_id uuid NOT NULL REFERENCES dz_native_workflows(goal_id),sequence integer NOT NULL,
 phase_id text NOT NULL,report jsonb NOT NULL,report_sha256 char(64) NOT NULL,
 created_at timestamptz NOT NULL DEFAULT now(),PRIMARY KEY(goal_id,sequence),UNIQUE(goal_id,phase_id)
);
CREATE INDEX IF NOT EXISTS dz_native_workflows_owner ON dz_native_workflows(owner_id,updated_at DESC);
ALTER TABLE dz_native_workflows ADD COLUMN IF NOT EXISTS capacity_wait_since timestamptz;
ALTER TABLE dz_native_workflows ADD COLUMN IF NOT EXISTS capacity_retry_at timestamptz;
CREATE INDEX IF NOT EXISTS dz_native_workflows_capacity_wait ON dz_native_workflows(capacity_retry_at) WHERE state='active' AND blocked_reason='sandbox_capacity_wait';

-- Optional operator-only terminal phase diagnostics; never used to resume execution.
ALTER TABLE dz_native_workflows ADD COLUMN IF NOT EXISTS failure_evidence jsonb;

-- Optional trusted scheduling trace context, independent of plan and execution authority.
ALTER TABLE dz_native_workflows ADD COLUMN IF NOT EXISTS scheduling_traceparent text;

-- Trusted parent occurrence grant for confirmed no-expiry subscriptions.
ALTER TABLE dz_native_workflows ADD COLUMN IF NOT EXISTS trigger_grant_kind text, ADD COLUMN IF NOT EXISTS event_lineage uuid[] NOT NULL DEFAULT '{}'::uuid[];

-- Persist the first wake due instant before dispatch, including sub-minute starts.
ALTER TABLE dz_native_workflows ADD COLUMN IF NOT EXISTS scheduled_wake_at timestamptz;
