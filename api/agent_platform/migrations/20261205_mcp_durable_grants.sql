-- Apply to the personal conversation/workflow DB, never the credential DB.
ALTER TABLE dz_native_workflows ADD COLUMN IF NOT EXISTS connector_grant jsonb;
ALTER TABLE dz_native_workflows ADD COLUMN IF NOT EXISTS connector_grant_sha256 char(64);
ALTER TABLE dz_native_workflows ADD COLUMN IF NOT EXISTS connector_grant_expires_at timestamptz;
ALTER TABLE dz_native_workflows ADD COLUMN IF NOT EXISTS connector_grant_revoked_at timestamptz;
