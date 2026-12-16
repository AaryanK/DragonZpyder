-- Apply explicitly to the conversation database; no live migration in this PR.
CREATE TABLE IF NOT EXISTS dz_agent_research_evidence (
    owner_id text NOT NULL,
    conversation_id uuid NOT NULL,
    run_id uuid NOT NULL,
    url_sha256 char(64) NOT NULL,
    record jsonb NOT NULL CHECK (jsonb_typeof(record)='object' AND octet_length(record::text)<=65536),
    updated_at timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY (owner_id,conversation_id,run_id,url_sha256)
);
