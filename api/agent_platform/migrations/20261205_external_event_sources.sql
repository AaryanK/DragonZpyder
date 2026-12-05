-- Manual additive migration in the personal conversation/event database only.
CREATE TABLE IF NOT EXISTS dz_external_event_sources (
 id uuid PRIMARY KEY,owner_id text NOT NULL,label varchar(80) NOT NULL,event_name varchar(80) NOT NULL,
 state text NOT NULL CHECK(state IN ('active','revoked')),
 created_at timestamptz NOT NULL DEFAULT now(),expires_at timestamptz NOT NULL,revoked_at timestamptz
);
CREATE INDEX IF NOT EXISTS dz_external_event_sources_owner ON dz_external_event_sources(owner_id,created_at DESC);
CREATE TABLE IF NOT EXISTS dz_external_event_deliveries (
 source_id uuid NOT NULL REFERENCES dz_external_event_sources(id),
 delivery_id uuid NOT NULL,received_at timestamptz NOT NULL DEFAULT now(),
 PRIMARY KEY(source_id,delivery_id)
);
CREATE INDEX IF NOT EXISTS dz_external_event_deliveries_time ON dz_external_event_deliveries(source_id,received_at);
