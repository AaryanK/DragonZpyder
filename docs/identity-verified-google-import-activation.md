# Verified Google import activation

Previously, an eligible imported user who signed in with their linked Google
identity was redirected into a second verification and operator approval flow.
This change allows a fresh, verified Google sign-in to activate that same
canonical identity and create a normal first-party browser session.

## Scope and trust boundary

- The existing signature, issuer, audience, email verification, nonce, state and
  browser binding checks remain required. No email-based matching or account
  merging.
- Only a source-active Operly import with an exact, login-eligible Google auth
  link and the original source subject may be automatically activated.
- Disabled, source-inactive, unlinked and external-provider-only identities are
  not activated. Password-only import recovery remains unchanged.
- The API verifier is trusted to pass only a freshly verified provider subject
  into the new database function; there is no client-facing approval endpoint.
- The owner-installed function writes a fresh proof and uses the existing
  individually receipted approval transaction. The API role receives only
  EXECUTE on that narrow function, not generic operator approval or status
  update privileges. Repeated successful sign-ins reuse the same account.

## Rollout

1. Review and pass the provider HTTP and disposable PostgreSQL activation tests.
2. Confirm the target is the dedicated identity database, the receipt schema and
   existing approval primitive are installed, and the current backup is usable.
3. Install `api/identity/schema_verified_google_import_activation.sql` with the
   authorized identity schema owner. Do not use an unrestricted database
   credential in the application process. Installation itself activates no users.
4. Deploy the API change. Deploying code before the additive SQL is safe: pending
   users retain the old migration route until the function exists.
5. Have an eligible pending user complete Google sign-in. Confirm normal session
   issuance and profile access, unchanged canonical subject, and exactly one
   activation receipt. Verify a disabled/ineligible account still cannot sign in.

## Rollback

Revoke EXECUTE on the new function from dz_identity_api and remove the function
(or roll back the API to the preceding version first). Coordinate the rollback
so requests do not observe a function which exists but is not executable.
Preserve existing receipts and activated accounts; do not blindly reset status
or delete audit records. Use the existing individual disable/revocation process
if a specific activation must be reversed.
