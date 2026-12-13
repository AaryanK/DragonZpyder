# Provider-neutral workflow capability resolution

This is the first migration increment. The existing capability hub now resolves
deterministic contracts from already-authorized tool bindings. Native and
external providers use the same contract abstraction. No application-specific
provider is introduced.

A trusted adapter can attach a WorkflowContract using with_workflow_contract.
It must classify effects, allowed data-reference arguments and resource
requirements. Remote tool descriptions or metadata dictionaries do not grant
durable execution authority. Legacy reviewed contracts remain authoritative
during migration. The deterministic executor uses the live bound contract for
validation, invocation and failure policy.

This increment does not broaden the persisted workflow admission policy or
worker bindings. In particular, attaching a contract does not yet make an
arbitrary tool schedulable through the public API. That requires plan-time
resolution, stable capability identifiers, immutable approved scope, and
worker-time reconstruction using the same resolver. It also requires verified
effect receipts for state changes and a provider-neutral external callback
contract. The existing scheduler, plan digest and authorization gates are
unchanged.

Next: unify trusted foreground/worker provider binding, persist references
rather than tool objects or credentials, and extend admission for declared
capabilities. Keep application-specific integrations outside the core; external
applications may contribute tools through the generic API. Existing integration
removal requires consumer migration and dependency audit.

## Second increment

Finite plans now persist a recognized surface and exact appearance scope. Worker bindings reconstruct appearance and selected reviewed MCP read broker tools; deterministic required step receipts are a separate acceptance path. Old plans omit default new fields. Appearance writes remain revision checked and finite; independent device rendering is not asserted. Live arbitrary MCP writes, external caller registration and generic durable provider reconstruction are not yet implemented. Do not equate these changes with production qualification.

## Third increment

Finite deterministic chains can name dynamically discovered modern MCP actions through the existing managed broker, with literal selected account and schema/policy/description/account hashes. Chat proposals require exact one-time workflow confirmation; the worker reauthorizes and rediscovers each action. No raw credentials, interactive action rounds, retry after uncertain effects, or arbitrary callback endpoints. The read-only long-lived grant cannot authorize these actions. Tests and live qualification remain required.

## Generic external API

POST /v2/agents/{caller_id}/run accepts request_id, tenant_id, subject_id,
conversation_id, prompt, delegated_token and tool_names. A registered service
authenticates with its dedicated bearer. Configure DRAGONZPYDER_EXTERNAL_CALLERS_JSON
as a list of caller_id, endpoint (exact public HTTPS MCP path), max_daily_runs
and set DZ_EXTERNAL_CALLER_<ID>_TOKEN to an independent strong secret. Enable
DRAGONZPYDER_EXTERNAL_CALLERS_ENABLED only after the isolated SDK boundary,
database schema and live caller acceptance have been qualified. The server
never accepts request-supplied endpoint URLs. Request IDs are one-shot and
scoped to the caller. Each request has an isolated checkpoint; callers own
conversation history. The provider must enforce tenant/subject tool authority
using the delegated token. This API is foreground-only; user-authorized
connected MCP accounts can use the existing finite Personal workflow API.
Service-only renewable durable grants require a separate extension. Native
checkpoint identity no longer imports the legacy app-specific bridge. Legacy
routes remain for migration; this is not a claim that they have been removed.

## Durable provider registry

The trusted provider registry resolves plan contracts and rebinds selected tools under current authority. New plans pin non-legacy contract hashes. Finite deterministic plans can now select recall-enabled memory, originating-account tools and explicitly granted metered media, with attachment and gateway checks retained. New provider adapters register once in the composition root. Live qualification is still required; recurring media and general external-service durable authorization are not enabled by this change.

## Bounded trigger mutations

Existing cron (bounded runs/days) and one-shot event subscriptions accept exact confirmed deterministic plans with selected private connectors and native writes. No arbitrary agent mutation authority is inferred. Each occurrence uses existing phase fencing and current browser/session authority; cancellation prevents new occurrences, not necessarily an already dispatched child. Paid media and computer resources remain finite-only. Read-only durable connector grants cannot extend account or mutation authority. This is not indefinite recurrence or renewable external-service authorization.

## Renewable service-owned workflow API

POST /v2/agents/{caller_id}/workflows accepts a finite deterministic plan with exact remote tool schema hashes, a non-secret grant UUID, and caller-owned tenant/subject/conversation identifiers. GET and POST cancel use the same caller authorization. A registered caller may configure renewal_tool and DZ_EXTERNAL_CALLER_<ID>_RENEWAL_TOKEN (independent from its inbound token). The server invokes this MCP authorization capability in the isolated broker at admission and each phase. It must return structuredContent echoing caller_id, tenant_id, subject_id, conversation_id, grant_id, plan_sha256 and sorted tool_names, with a fresh scoped access_token and offset-aware expires_at no more than 15 minutes ahead. The renewal capability is never exposed to the model. The existing Hatchet task, maintenance lease and deterministic chain executor are reused; service-owned receipts remain isolated from Personal user storage. No service bearer is persisted. This API does not yet provide agent-phase scheduling or arbitrary non-MCP transports, and requires live caller integration qualification.

External profiles now optionally set delegation_proof=true and conversation_checkpoints=true. The proof uses an independent DZ_EXTERNAL_CALLER_<ID>_DELEGATION_PROOF variable and fixed X-Delegated-Service-Proof header through the existing isolated transport. Conversation mode partitions checkpoints by caller, tenant, subject and conversation, serializes turns, and returns actual checkpoint readback and execution receipts. It does not import legacy app history; migration must qualify that separately. Legacy routes still exist until caller cutover is verified.
