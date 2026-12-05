-- Apply explicitly with the Personal computer rollout.
CREATE TABLE IF NOT EXISTS dz_computer_allocations (
    run_id uuid PRIMARY KEY,
    owner_id text NOT NULL,
    client_session_id text NOT NULL,
    quota_day date NOT NULL DEFAULT (now() AT TIME ZONE 'UTC')::date,
    held_usd numeric(20,10) NOT NULL CHECK (held_usd>0),
    state text NOT NULL CHECK (state IN ('reserved','active','uncertain','destroyed')),
    sandbox_id text,
    created_at timestamptz NOT NULL DEFAULT now(),
    updated_at timestamptz NOT NULL DEFAULT now(),
    UNIQUE(owner_id,client_session_id)
);
CREATE INDEX IF NOT EXISTS dz_computer_allocations_owner_day
  ON dz_computer_allocations(owner_id,quota_day);
CREATE INDEX IF NOT EXISTS dz_computer_allocations_active
  ON dz_computer_allocations(state) WHERE state IN ('reserved','active','uncertain');
-- NULL means a legacy/unknown dispatch outcome; only explicit FALSE is safely reclaimable.
ALTER TABLE dz_computer_allocations ADD COLUMN IF NOT EXISTS dispatch_started boolean;

-- Optional short-lived Personal browser conversation lease, not new authority.
ALTER TABLE dz_computer_allocations
  ADD COLUMN IF NOT EXISTS warm_conversation_id uuid,
  ADD COLUMN IF NOT EXISTS warm_session_hash text,
  ADD COLUMN IF NOT EXISTS warm_until timestamptz,
  ADD COLUMN IF NOT EXISTS warm_hard_expires_at timestamptz;


-- Provider provenance survives migration and rollback. Never resolve old
-- VM or container holds against an unrelated runtime/daemon generation.
ALTER TABLE dz_computer_allocations ADD COLUMN IF NOT EXISTS runtime_backend text NOT NULL DEFAULT 'railway_vm';

-- Namespace service capacity accounting (slot occupancy, never a USD invoice).
ALTER TABLE dz_computer_allocations ADD COLUMN IF NOT EXISTS slot_seconds_reserved integer CHECK(slot_seconds_reserved BETWEEN 60 AND 1800), ADD COLUMN IF NOT EXISTS slot_seconds_settled bigint CHECK(slot_seconds_settled>=0);
CREATE TABLE IF NOT EXISTS dz_computer_waiters (
    run_id uuid PRIMARY KEY,
    owner_id text NOT NULL,
    runtime_backend text NOT NULL,
    created_at timestamptz NOT NULL DEFAULT clock_timestamp(),
    expires_at timestamptz NOT NULL
);
CREATE INDEX IF NOT EXISTS dz_computer_waiters_backend_order ON dz_computer_waiters(runtime_backend,created_at,run_id);
