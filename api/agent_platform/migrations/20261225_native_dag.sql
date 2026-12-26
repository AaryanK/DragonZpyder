-- Optional DAG preview ledger. Legacy serial workflows never access these rows.
CREATE TABLE IF NOT EXISTS dz_native_workflow_nodes (
    goal_id uuid NOT NULL REFERENCES dz_native_workflows(goal_id),
    phase_id text NOT NULL, sequence integer NOT NULL CHECK(sequence>=0),
    state text NOT NULL DEFAULT 'pending' CHECK(state IN ('pending','running','completed','failed','blocked','skipped','cancelled')),
    attempts integer NOT NULL DEFAULT 0 CHECK(attempts BETWEEN 0 AND 2),
    attempt_id uuid, lease_until timestamptz,
    due_at timestamptz, started_at timestamptz, finished_at timestamptz,
    error_code text,
    PRIMARY KEY(goal_id,phase_id), UNIQUE(goal_id,sequence),
    CHECK ((state='running') = (attempt_id IS NOT NULL AND lease_until IS NOT NULL))
);
CREATE INDEX IF NOT EXISTS dz_native_workflow_node_leases
    ON dz_native_workflow_nodes(lease_until,goal_id) WHERE state='running';
CREATE TABLE IF NOT EXISTS dz_native_workflow_node_attempts (
    goal_id uuid NOT NULL, phase_id text NOT NULL, attempt_id uuid NOT NULL,
    attempt_number integer NOT NULL CHECK(attempt_number BETWEEN 1 AND 2),
    state text NOT NULL CHECK(state IN ('running','completed','failed','expired','cancelled','retryable')),
    started_at timestamptz NOT NULL, finished_at timestamptz,error_code text,
    PRIMARY KEY(goal_id,phase_id,attempt_id),
    UNIQUE(goal_id,phase_id,attempt_number),
    FOREIGN KEY(goal_id,phase_id) REFERENCES dz_native_workflow_nodes(goal_id,phase_id)
);
