# MCP network boundary — qualification plan

Status: design/qualification only. Production gates remain off. Do not
interpret the existence of this document or the probe script as an attestation.

## Production evidence (2026-12-10 UTC)

- Original PostgreSQL service reused with separate credential database and
  restricted API/worker roles. Worker credential-database connection denied.
- Original Postgres superuser password rotated through Railway with operator
  approval; database deployment recovered. Later diagnostic queries succeeded
  and sampled API logs after 00:34 UTC contained no connection-pool failures,
  permission-denied or authentication errors. Live chat is not yet qualified.
- Application-owner password replacement, backup policy and complete session
  and secret audit are still outstanding.

## Boundary

Keep identity, user consent, encrypted persistence and grant resolution in
DragonZpyder API. Move the external-provider execution paths into an independently
network-restricted execution environment. Do not give it database DSNs,
Fernet keys, identity secrets, general-purpose tool credentials or arbitrary
shell execution. Pass only one short-lived, owner-bound, provider-bound
operation grant; authenticate the API-to-executor channel, authenticate replies,
redact credentials and forbid arbitrary caller-supplied URLs. The executor is
provider-neutral; provider endpoints are operator-reviewed configuration.

The boundary must encompass OAuth discovery, client registration, token
exchange/refresh/revocation and both MCP transports. Existing network call
sites to account for:

- mcp_connections.py: HTTPX discovery and Authlib OAuth clients.
- mcp_broker.py: legacy LangChain MultiServerMCPClient.
- mcp_host.py: modern HTTPX2 SDK client and legacy probe.
- mcp_adapter.py: reviewed public catalog entrypoint.

Keep the current upstream MCP SDK semantics. No generic URL-fetch API.
A proxy configured in one HTTP library is not a network boundary. The restricted
runtime must be unable to bypass the proxy via direct IPv4/IPv6, alternate DNS,
raw TCP or a second client library. Keep Operly's existing internal delegation
separate from external-provider grants.

Use a dedicated network namespace / workload policy under operator control.
Permit only the reviewed resolver and enforcing proxy from the external MCP
runtime, with default-deny outbound and no private service routes. The proxy
must allow only exact configured HTTPS authorities on port 443, reject IP
literals/userinfo and disallowed names, reject every non-public DNS result,
connect to the validated address (no second resolution), preserve TLS
hostname verification, and not permit cross-origin redirects or forwarding
authorization to a different authority. Deny direct access to private,
loopback, link-local, multicast, reserved, metadata and IPv4-mapped IPv6
destinations. Do not assume a static outbound IP is a firewall.

The Railway API can stay where it is; the independent runtime must run on
a platform with demonstrable network enforcement. Do not provision new paid
infrastructure without operator approval. Do not set the attestation to
work around a platform limitation.

## Qualification sequence

1. Establish controlled reachable canaries for disallowed public, private IPv4
   and private IPv6 destinations in a disposable isolated test environment.
   Never probe real databases, metadata endpoints or user services as canaries.
   Capture baseline reachability, then run mcp_egress_probe.py inside the
   exact restricted execution namespace with the same canaries. Require
   independent firewall/proxy deny evidence; a timeout alone is inconclusive.
2. Test allowlisted public HTTPS through the actual proxy with certificate
   and hostname validation. Test controlled DNS rebinding, mixed public/private
   answers, redirects, IPv4-mapped IPv6, alternate DNS and bypass attempts.
   Verify with network policy counters/logs; no secrets in evidence.
3. Exercise every OAuth and both SDK transport paths with the actual runtime
   policy and real reviewed providers. Confirm no fallback path can bypass it.
4. Perform live GitHub user-token exchange from the authenticated Zpydy
   browser, refresh, revoke, repository scope, owner isolation and allowed
   read tool invocation. Confirm denied writes and revoked grants.
5. Obtain separate production security approval; only then evaluate existing
   feature gates. Keep production writes off until permission-aware action
   approvals and real effect reconciliation pass.

## Probe interpretation

The companion script tests direct TCP connectivity to explicitly supplied
controlled canaries and emits structured evidence. It does not configure a
firewall, prove DNS pinning, verify the proxy, or certify production. Its
negative result is only a candidate denial; compare with reachable baseline
and independently observed enforcing-policy logs. A successful connection in
restricted mode is an explicit policy failure.

## Disposable Linux CI increment

The separate security workflow job creates a temporary Linux network namespace, verifies baseline controlled IPv4/IPv6 reachability, applies kernel OUTPUT default-deny rules permitting only a dedicated relay socket, verifies drop counters, and uses the relay for TLS-verified public GitHub requests. Its public-like canary uses a documentation-only address local to the runner. No production credentials, database routes or user OAuth are involved. The relay is test-only. Passing this job is evidence of the tested namespace and rules, not a deployed staging boundary, all SDK/OAuth transports, DNS rebinding, or production approval. The latest CI run must be checked before citing results.

## Railway staging feasibility probe

The separate existing DRAGONZPYDER AGENT STAGING project has an empty staging environment. A one-shot test image at api/tests/Dockerfile.mcp-egress-probe uses the unprivileged Bubblewrap namespace mechanism, read-only mounts and an explicitly bound Unix socket relay. It checks independent namespace identity, zero effective capabilities, controlled host loopback canaries, a public GitHub baseline and TLS through the allowed relay. No user tokens, database, production secret, public endpoint or agent API. Never restart automatically. This is a feasibility probe for the platform, not the production execution boundary; all OAuth/SDK paths and application grant integration remain separate acceptance requirements. Do not deploy without operator approval.

## Shared boundary successor

The earlier GitHub-only implementation is superseded by mcp_network_boundary.py, with per-operation authority derived from server-reviewed manifests or signed grants, separate official SDK v2 runtime, and common OAuth, tool, probe, primitive and approved interactive execution. The one-shot probe now tests Microsoft Learn in addition to GitHub metadata. Passing the older namespace test does not certify the new image, all SDK features or live account OAuth. Production activation remains separately gated.

## Production host correction (2026-12-10)

The deployed API container failed user/network namespace creation before any OAuth request. The previously qualified probe and existing Computer service ran on Railway VMs. The optional signed remote execution transport moves only fixed MCP SDK/OAuth execution to the existing private namespace host, not the API credential store, agent, user Computer session or authorization layer. The runner has a distinct UID/GID and no inherited credentials; code is packaged from the canonical API path. The route and API selection are independently opt-in and fail closed. Actual signed startup preflight and live provider tests are required before marking this host qualified. No extra service or database.
