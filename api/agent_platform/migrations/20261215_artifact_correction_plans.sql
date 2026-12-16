-- Additive conversation DB migration. Apply only during authorized qualification.
CREATE TABLE IF NOT EXISTS dz_agent_artifact_correction_plans (
    owner_id text NOT NULL,
    parent_id uuid NOT NULL,
    source_sha256 char(64) NOT NULL,
    objective_sha256 char(64) NOT NULL,
    plan_id char(64) NOT NULL,
    reviewer_run_id uuid NOT NULL,
    payload bytea NOT NULL CHECK(octet_length(payload)<=110028),
    criterion_review jsonb NOT NULL CHECK(jsonb_typeof(criterion_review)='object'),
    candidate_sha256 char(64),
    updated_at timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY(owner_id,parent_id,source_sha256,objective_sha256,plan_id),
    FOREIGN KEY(owner_id,parent_id) REFERENCES dz_agent_artifacts(owner_id,id) ON DELETE CASCADE
);
