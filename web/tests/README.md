# web/tests

The Mesh image generation mock test scopes its catalogue cache to the test, avoiding contamination by other mock provider catalogues while preserving the production cache.

Web proxy, security, mesh and compatibility backend tests.

Read [repository instructions](../../AGENTS.md) and [codebase navigation](../../CODEBASE.md). See the [implementation guide](../../docs/codebase/IMPLEMENTATION.md) and [complete baseline file inventory](../../docs/codebase/FILE_INDEX.md). This is a navigation note, not proof that a feature is enabled or deployed.

| Local file | Navigation | Evidence |
| --- | --- | --- |
| [`image-progress.test.mjs`](image-progress.test.mjs) | Test target: image progress.test; inspect assertions and fixtures for the exact contract. | Indexed |
| [`test_admin_protection.py`](test_admin_protection.py) | Test target: admin protection; inspect assertions and fixtures for the exact contract. | Indexed |
| [`test_chat_demo.py`](test_chat_demo.py) | Test target: chat demo; inspect assertions and fixtures for the exact contract. | Indexed |
| [`test_fastapi_web.py`](test_fastapi_web.py) | Test target: fastapi web; inspect assertions and fixtures for the exact contract. | Indexed |
| [`test_mesh_attachments.py`](test_mesh_attachments.py) | Test target: mesh attachments; inspect assertions and fixtures for the exact contract. | Indexed |
| [`test_mesh_image_generation.py`](test_mesh_image_generation.py) | Test target: mesh image generation; inspect assertions and fixtures for the exact contract. | Indexed |
| [`test_mesh_model_catalogue.py`](test_mesh_model_catalogue.py) | Test target: mesh model catalogue; inspect assertions and fixtures for the exact contract. | Indexed |
| [`test_native_first_party_proxy.py`](test_native_first_party_proxy.py) | Test target: native first party proxy; inspect assertions and fixtures for the exact contract. | Indexed |

## Cross-service trace journal

With the existing structured-trace flag explicitly enabled, Web assigns edge and proxy identities, signs the private API parent, and asynchronously batches metadata into the API-owned journal. API ASGI captures arrival, response headers, first body and terminal send/disconnect; reviewed OTel spans correlate admission, inference, voice, MCP, research, storage, durable worker wake/scheduling, DAG and Computer operations. Worker batches use existing private worker auth; Computer evidence is a verified nonce-bound response receipt. Admin can query exact trace IDs and request-linked workflow goals. The seven-day journal is bounded and best-effort, not an audit ledger: queue loss, reboot, external provider internals, pre-edge network, and unconsented client events remain unknown. Enabling the journal records reviewed OTel spans without sampling; configured external export also receives those spans. No payload capture or tool authorization expansion. CI/live verification pending.
