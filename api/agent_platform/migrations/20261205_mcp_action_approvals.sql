-- Apply manually to the dedicated MCP credential DB, never worker/chat DB.
CREATE TABLE IF NOT EXISTS dz_mcp_action_approvals (
  id uuid PRIMARY KEY,
  owner_id text NOT NULL,
  approval_digest char(64) NOT NULL,
  encrypted_payload bytea NOT NULL,
  state text NOT NULL CHECK (state IN ('pending','executing','completed','uncertain','rejected','cancelled')),
  created_at timestamptz NOT NULL DEFAULT now(),
  expires_at timestamptz NOT NULL,
  claimed_at timestamptz,
  finished_at timestamptz,
  receipt jsonb
);
CREATE INDEX IF NOT EXISTS dz_mcp_action_owner_created ON dz_mcp_action_approvals(owner_id,created_at DESC);
