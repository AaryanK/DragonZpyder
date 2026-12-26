-- Manual opt-in. Apply only to the Personal conversation database after authorization.
CREATE TABLE IF NOT EXISTS dz_frontend_diagnostic_consent (
 owner_id text PRIMARY KEY, enabled boolean NOT NULL DEFAULT false,
 updated_at timestamptz NOT NULL DEFAULT now()
);
CREATE TABLE IF NOT EXISTS dz_frontend_diagnostic_sessions (
 session_id uuid PRIMARY KEY, owner_id text NOT NULL,
 created_at timestamptz NOT NULL DEFAULT now(),
 UNIQUE(session_id,owner_id)
);
CREATE INDEX IF NOT EXISTS dz_frontend_diagnostic_sessions_owner ON dz_frontend_diagnostic_sessions(owner_id,created_at);
CREATE INDEX IF NOT EXISTS dz_frontend_diagnostic_sessions_created ON dz_frontend_diagnostic_sessions(created_at);
CREATE TABLE IF NOT EXISTS dz_frontend_diagnostic_events (
 session_id uuid NOT NULL, owner_id text NOT NULL, ordinal integer NOT NULL CHECK(ordinal BETWEEN 1 AND 240),
 stage text NOT NULL CHECK(stage IN ('boot','hydrate','render','authenticated','navigation','http','response_applied','request_unconfirmed','runtime_error','pagehide','pageshow')),
 elapsed_ms integer NOT NULL CHECK(elapsed_ms BETWEEN 0 AND 86400000),
 surface text CHECK(surface IN ('chat','tasks','library','connections','memory','projects','activity','computer','customize','approvals','settings')),
 shell text CHECK(shell IN ('legacy','v4','loading')), theme text CHECK(theme IN ('light','dark','system')),
 endpoint text CHECK(endpoint IN ('runtime_status','identity','chat','chat_stream','history','files','projects','workflows','appearance','memory','connections','approvals','delivery','request_status')),
 outcome text CHECK(outcome IN ('started','returned','failed','cancelled','unknown','recovered')),
 status_code integer CHECK(status_code BETWEEN 100 AND 599), duration_ms integer CHECK(duration_ms BETWEEN 0 AND 3600000),
 request_id uuid, category text CHECK(category IN ('javascript_error','unhandled_rejection','hydration_recovered','network_error','http_error','parse_error','auth_error','abort','bootstrap_error')),
 recorded_at timestamptz NOT NULL DEFAULT now(),
 PRIMARY KEY(session_id,ordinal), FOREIGN KEY(session_id,owner_id) REFERENCES dz_frontend_diagnostic_sessions(session_id,owner_id) ON DELETE CASCADE
);
CREATE INDEX IF NOT EXISTS dz_frontend_diagnostic_events_owner ON dz_frontend_diagnostic_events(owner_id,recorded_at);
CREATE INDEX IF NOT EXISTS dz_frontend_diagnostic_events_request ON dz_frontend_diagnostic_events(request_id,owner_id) WHERE request_id IS NOT NULL;
