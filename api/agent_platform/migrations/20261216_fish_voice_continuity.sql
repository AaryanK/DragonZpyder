-- Explicit rollout migration. Apply before enabling enhanced Fish voice evaluation.
-- No raw audio, credentials or provider response bodies are stored.
CREATE TABLE IF NOT EXISTS dz_fish_voice_context (
    owner_id text NOT NULL,
    session_id uuid NOT NULL,
    event_id uuid NOT NULL,
    kind text NOT NULL CHECK(kind IN ('canonical','discussion')),
    ciphertext bytea NOT NULL CHECK(octet_length(ciphertext) <= 32768),
    created_at timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY(owner_id,session_id,event_id),
    FOREIGN KEY(owner_id,session_id) REFERENCES dz_native_voice_sessions(owner_id,session_id) ON DELETE CASCADE
);
CREATE INDEX IF NOT EXISTS dz_fish_voice_context_recent
    ON dz_fish_voice_context(owner_id,session_id,created_at DESC);
CREATE TABLE IF NOT EXISTS dz_fish_voice_budget (
    owner_id text NOT NULL,
    session_id uuid NOT NULL,
    event_id uuid NOT NULL,
    operation text NOT NULL CHECK(operation IN ('asr','speech')),
    reserved_microusd integer NOT NULL CHECK(reserved_microusd BETWEEN 1 AND 500000),
    created_at timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY(owner_id,session_id,event_id,operation),
    FOREIGN KEY(owner_id,session_id) REFERENCES dz_native_voice_sessions(owner_id,session_id)
);
CREATE INDEX IF NOT EXISTS dz_fish_voice_budget_day
    ON dz_fish_voice_budget(created_at,owner_id);

ALTER TABLE dz_native_voice_sessions ADD COLUMN IF NOT EXISTS fish_voice_route text NOT NULL DEFAULT 'legacy'
    CHECK(fish_voice_route IN ('legacy','fish','buffered'));

ALTER TABLE dz_fish_voice_context ADD COLUMN IF NOT EXISTS conversation_id uuid
    REFERENCES dz_first_party_conversations(id) ON DELETE CASCADE;
ALTER TABLE dz_native_voice_sessions ADD COLUMN IF NOT EXISTS fish_context_epoch bigint NOT NULL DEFAULT 0;
CREATE INDEX IF NOT EXISTS dz_fish_voice_context_conversation
    ON dz_fish_voice_context(owner_id,conversation_id,created_at DESC);
