# web/backend

The existing authenticated service trace exporter reports per-process epoch health with bounded counters. Health does not poll or wake Computer.

Web backend handlers for mesh, voice, chat demo and security.

Read [repository instructions](../../AGENTS.md) and [codebase navigation](../../CODEBASE.md). See the [implementation guide](../../docs/codebase/IMPLEMENTATION.md) and [complete baseline file inventory](../../docs/codebase/FILE_INDEX.md). This is a navigation note, not proof that a feature is enabled or deployed.

| Local file | Navigation | Evidence |
| --- | --- | --- |
| [`__init__.py`](__init__.py) | Navigation hint:   init  ; source behavior not independently reviewed. | Indexed |
| [`chat_demo.py`](chat_demo.py) | Password-gated multimodal Chat Lab: session, request limits, attachment processing and central inference calls. | Reviewed |
| [`mesh.py`](mesh.py) | Personal-only model catalog/chat, attachment parsing and gated image/audio/video operations; per-process quotas are not financial controls. | Reviewed |
| [`security.py`](security.py) | Shared same-origin, CSRF and Personal session checks for compatibility Mesh and realtime voice. | Reviewed |
| [`voice.py`](voice.py) | Compatibility WebRTC SDP exchange using server-side Personal authorization and CSRF checks. | Reviewed |

## Cross-service trace journal

With the existing structured-trace flag explicitly enabled, Web assigns edge and proxy identities, signs the private API parent, and asynchronously batches metadata into the API-owned journal. API ASGI captures arrival, response headers, first body and terminal send/disconnect; reviewed OTel spans correlate admission, inference, voice, MCP, research, storage, durable worker wake/scheduling, DAG and Computer operations. Worker batches use existing private worker auth; Computer evidence is a verified nonce-bound response receipt. Admin can query exact trace IDs and request-linked workflow goals. The seven-day journal is bounded and best-effort, not an audit ledger: queue loss, reboot, external provider internals, pre-edge network, and unconsented client events remain unknown. Enabling the journal records reviewed OTel spans without sampling; configured external export also receives those spans. No payload capture or tool authorization expansion. CI/live verification pending.
