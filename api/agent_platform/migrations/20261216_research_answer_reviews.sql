-- Conversation DB, additive only. Retain digest-bound private review receipts.
CREATE TABLE IF NOT EXISTS dz_agent_research_answer_reviews (
    owner_id text NOT NULL,
    conversation_id uuid NOT NULL,
    run_id uuid NOT NULL,
    objective_sha256 char(64) NOT NULL,
    review jsonb NOT NULL CHECK(jsonb_typeof(review)='object' AND octet_length(review::text)<=65536),
    updated_at timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY(owner_id,run_id,objective_sha256),
    FOREIGN KEY(owner_id,run_id) REFERENCES dz_first_party_chat_requests(owner_id,request_id) ON DELETE CASCADE
);
