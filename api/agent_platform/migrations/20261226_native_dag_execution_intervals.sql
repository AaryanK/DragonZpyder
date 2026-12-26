-- Add actual deterministic-chain execution interval evidence alongside the existing
-- lease-claim and settlement times. Never manufacture timestamps for historical attempts.
ALTER TABLE dz_native_workflow_node_attempts
    ADD COLUMN IF NOT EXISTS execution_started_at timestamptz,
    ADD COLUMN IF NOT EXISTS execution_finished_at timestamptz;
