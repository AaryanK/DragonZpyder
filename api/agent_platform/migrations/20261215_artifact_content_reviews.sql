-- Apply explicitly to conversation DB alongside document visual evidence.
-- Contains only digest-bound criterion status and excerpt hashes, not raw text.
CREATE TABLE IF NOT EXISTS dz_agent_artifact_content_reviews (
    owner_id text NOT NULL,
    artifact_id uuid NOT NULL,
    source_sha256 char(64) NOT NULL,
    objective_sha256 char(64) NOT NULL,
    run_id uuid NOT NULL,
    review jsonb NOT NULL CHECK (jsonb_typeof(review)='object'),
    updated_at timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY(owner_id,artifact_id,source_sha256,objective_sha256,run_id),
    FOREIGN KEY(owner_id,artifact_id) REFERENCES dz_agent_artifacts(owner_id,id) ON DELETE CASCADE
);
CREATE INDEX IF NOT EXISTS dz_agent_artifact_content_reviews_run_idx
    ON dz_agent_artifact_content_reviews(owner_id,run_id);
