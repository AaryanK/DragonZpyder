# Configuration-only MCP onboarding

Register a standard OAuth Streamable HTTP provider with no individually
configured tools via Admin → Configuration → MCP provider registry, or set a
dedicated API environment variable named
`DRAGONZPYDER_MCP_PROVIDER_<UPPERCASE_ID>_JSON`:

```json
{
  "provider_id": "example",
  "description": "Search project documents",
  "mcp_url": "https://service.example.com/mcp",
  "issuer": "https://auth.example.com",
  "registration": "dynamic",
  "requested_scopes": ["documents.read"]
}
```

These are fictional URLs; supply verified provider endpoints and scopes.
Alternatively use pre_registered with client_id, or client_id_metadata
with client_id_metadata_url. For a confidential client set the dedicated
`DZ_MCP_PROVIDER_EXAMPLE_CLIENT_SECRET` on the API and reference that exact
variable name as client_secret_env; select the provider-required
token_endpoint_auth_method. No secret values in JSON, browser responses,
model prompts or logs.

The admin registration reuses the authenticated native admin, same-origin
CSRF, API-side parser and existing Railway variable control. It adds a
separate desired-state variable; a running API must roll out before the
provider appears in the existing Connected Apps registry. This does not
change production feature gates. The admin form adds only, never intentionally
overwrites an existing provider, and does not claim live provider readiness.
Same-ID simultaneous writes across Web replicas still need a distributed
create-if-absent/locking solution; Railway upsert is not CAS.

After user connection and consent, existing app-directory tools obtain the
live advertised catalog through the signed isolated host. An empty metadata
grant is allowed only for catalog enumeration, not invocation. Descriptions
participate in model-facing search. Exact dynamically discovered actions use
the existing foreground consent, action ledger, schema checks and provider
authorization. No new unattended authority or read-only trust is inferred from
a server's descriptions. The old reviewed GitHub and Operly paths remain.

Qualification required: API and Web CI, repin private execution host to the
same revision before dynamic-only activation, browser admin authorization
and duplicate registration tests, OAuth/refresh/revoke, isolated pagination,
new tool discovery across conversations, schema and provider-denial behavior.
This is the OAuth registration increment; no generic API-key or anonymous
server onboarding, hot reload, edit/remove UI, universal resource/prompt
discovery, or provider-specific OAuth cross-origin/elicitation qualification.
