-- Manual additive migration to the personal conversation/event database.
CREATE TABLE IF NOT EXISTS dz_mcp_resource_watches (
 id uuid PRIMARY KEY,owner_id text NOT NULL,session_hash text NOT NULL,
 connection_id varchar(31) NOT NULL,resource_uri varchar(512) NOT NULL,
 mode text NOT NULL CHECK(mode IN ('listen','poll')),policy jsonb NOT NULL,
 snapshot_sha256 char(64) NOT NULL,revision integer NOT NULL DEFAULT 0 CHECK(revision>=0),
 state text NOT NULL CHECK(state IN ('active','revoked')),
 created_at timestamptz NOT NULL DEFAULT now(),expires_at timestamptz NOT NULL,
 last_checked_at timestamptz,last_error text,
 next_check_at timestamptz NOT NULL DEFAULT now(),lease_id uuid,lease_until timestamptz
);
CREATE INDEX IF NOT EXISTS dz_mcp_resource_watch_due ON dz_mcp_resource_watches(next_check_at) WHERE state='active';
CREATE INDEX IF NOT EXISTS dz_mcp_resource_watch_owner ON dz_mcp_resource_watches(owner_id,created_at DESC);
