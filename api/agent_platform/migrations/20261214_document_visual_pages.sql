-- Authoring-only durable page evidence; apply explicitly to conversation DB.
-- No raw document bytes, specialist text, credentials or prompts are stored.
CREATE TABLE IF NOT EXISTS dz_agent_document_visual_pages (
    owner_id text NOT NULL,
    artifact_id uuid NOT NULL,
    source_sha256 char(64) NOT NULL,
    review_key char(64) NOT NULL,
    page integer NOT NULL CHECK (page BETWEEN 1 AND 100),
    total_pages integer NOT NULL CHECK (total_pages BETWEEN 1 AND 100 AND page<=total_pages),
    image_sha256 char(64) NOT NULL,
    status text NOT NULL CHECK (status IN ('pass','needs_repair')),
    issues jsonb NOT NULL CHECK (jsonb_typeof(issues)='array'),
    near_uniform boolean NOT NULL,
    run_id uuid NOT NULL,
    media_operation_id uuid NOT NULL,
    gateway_request_id text NOT NULL,
    trace_id text NOT NULL,
    model text NOT NULL,
    created_at timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY(owner_id,artifact_id,review_key,page),
    FOREIGN KEY(owner_id,artifact_id) REFERENCES dz_agent_artifacts(owner_id,id) ON DELETE CASCADE
);
CREATE INDEX IF NOT EXISTS dz_agent_document_visual_pages_source_idx
    ON dz_agent_document_visual_pages(owner_id,artifact_id,source_sha256);
