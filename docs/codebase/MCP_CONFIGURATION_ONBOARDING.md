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


## Anonymous foreground pilot: Kiwi.com

The existing operator-reviewed public manifest now feeds the same progressive
catalog as authenticated providers in signed-in foreground text chat. This is
not yet anonymous admin CRUD, automatic public tool authorization, workflow
support, or Connected Apps directory parity. Existing OAuth registration stays
unchanged. Do not enable the legacy Personal catalog just to enable this path.

After verifying provider terms and rate limits, deployed revision parity on
API and private namespace execution host, egress and live discovery, configure
these API-only settings (merge rather than overwrite any existing manifest or
trusted host list):

- `DRAGONZPYDER_MCP_FIRST_PARTY_PUBLIC_CATALOG_ENABLED=1`
- `DRAGONZPYDER_MCP_EXPERIMENTAL_ENABLED=1`
- `DRAGONZPYDER_MCP_TRUSTED_HOSTS=mcp.kiwi.com` (include other reviewed hosts)
- `DRAGONZPYDER_MCP_PUBLIC_CATALOG_JSON`:

```json
[{"provider_id":"kiwi","url":"https://mcp.kiwi.com","description":"Kiwi.com flight search and booking links","readonly_tools":["search-flight"]}]
```

Official announcement: https://media.kiwi.com/company-news/kiwi-com-releases-mcp-server-prototype/ .
The existing MCP gates and production namespace isolation remain mandatory.
Do not fake OAuth or forward credentials to public servers. Disable the pilot
flag to revoke new public reads, including in already-bound foreground runs.
The published search-flight name is not live verification. Test initialize,
tools/list, schema and a real search before production activation. A flight
booking link is not a completed booking. No feedback mutation is authorized by
this manifest. The public provider should be found via search_tools; app directory
and admin registration still require follow-up under #371.
