"""Synthetic HTTP observation and route-growth regressions; no real user data."""
import asyncio
import sys
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock

from fastapi import APIRouter, FastAPI, HTTPException, Request
from fastapi.responses import StreamingResponse
from fastapi.testclient import TestClient

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from agent_platform import event_registry as registry
from agent_platform import native_api_events as events


class NativeApiEventsTest(unittest.TestCase):
    def tearDown(self):
        registry.set_api_events({})

    def test_automatically_discover_future_routes_and_exclude_private_routes(self):
        app = FastAPI()

        async def handler():
            return {}

        for number in range(500):
            app.add_api_route(f"/v2/personal/future-{number}/{{resource_id}}", handler, methods=["GET", "POST"])
        for path in ["/internal/admin/secret", "/internal/agents/native-event/wake",
                     "/v2/personal/session", "/v2/personal/events",
                     "/v2/personal/event-subscriptions/{subscription_id}/confirm",
                     "/internal/mcp/oauth/callback"]:
            app.add_api_route(path, handler, methods=["GET", "POST"])
        app.add_api_route("/internal/mcp/connections/native/complete", handler, methods=["POST"], include_in_schema=False)
        specs = events.configure_routes(app.routes)
        self.assertEqual(len(specs), 1001)
        self.assertEqual(len(registry.discover("future-499")), 2)
        kind = "api.get:/v2/personal/future-499/{resource_id}"
        self.assertEqual(registry.describe(kind)["fields"], {"status_code": "integer"})
        self.assertEqual(registry.validate_filters(kind, [{"field":"status_code","op":"eq","value":200}])[0]["value"], 200)
        for unknown in ["api.post:/internal/admin/secret", "api.get:/v2/personal/nonexistent"]:
            with self.assertRaises(ValueError):
                registry.validate_filters(unknown, [])
        registry.set_api_events({})
        # Previously persisted metadata can still be delivered after route retirement.
        self.assertTrue(registry.matches(kind, {"status_code":200}, []))
        with self.assertRaises(ValueError):
            registry.validate_filters(kind, [])

    def test_plain_language_discovery_prefers_matching_business_semantics(self):
        app = FastAPI()

        async def handler():
            return {}

        operations = [
            ("POST", "/v2/personal/projects", "create_project"),
            ("GET", "/v2/personal/projects", "list_projects"),
            ("POST", "/v2/personal/workspaces", "create_named_workspace"),
            ("GET", "/v2/personal/conversations", "conversations"),
            ("GET", "/v2/personal/conversations/{conversation_id}/messages", "messages"),
            ("GET", "/v2/personal/archive/conversations/{conversation_id}/messages", "archive_messages"),
            ("PATCH", "/v2/personal/appearance", "change_appearance"),
            ("POST", "/v2/personal/files", "upload"),
            ("DELETE", "/v2/personal/files/{file_id}", "delete"),
            ("DELETE", "/v2/personal/memory/{memory_id}", "forget_memory"),
            ("POST", "/v2/personal/workflows/{goal_id}/cancel", "cancel"),
            ("PATCH", "/v2/personal/conversations/{conversation_id}/widgets/{widget_id}", "write_workspace_values"),
            ("POST", "/v2/personal/invoices", "submit_invoice"),
        ]
        for method, path, name in operations:
            app.add_api_route(path, handler, methods=[method], name=name)
        specs = events.configure_routes(app.routes)

        prompts = {
            "Whenever I create a new project": "api.post:/v2/personal/projects",
            "Retrieve conversation messages": "api.get:/v2/personal/conversations/{conversation_id}/messages",
            "Whenever I upload a PDF": "library.file.uploaded",
            "When I change my theme": "user.session.surface.ui.changed",
            "When I delete a file": "library.file.deleted",
            "Whenever I forget a memory": "memory.deleted",
            "Whenever I cancel a workflow": "api.post:/v2/personal/workflows/{goal_id}/cancel",
            "When my workflow finishes": "workflow.completed",
            "Whenever I update a widget": "api.patch:/v2/personal/conversations/{conversation_id}/widgets/{widget_id}",
            "Submit an invoice": "api.post:/v2/personal/invoices",
        }
        for prompt, expected in prompts.items():
            with self.subTest(prompt=prompt):
                matches = registry.discover(prompt)
                self.assertTrue(matches)
                self.assertEqual(matches[0]["type"], expected)

        self.assertEqual(len(registry.discover("")), len(specs)+len(registry.EVENTS))
        self.assertEqual(len(registry.discover("  ")), len(registry.discover()))
        self.assertEqual(len(registry.discover("api.")), len(specs))
        exact = "api.post:/v2/personal/projects"
        self.assertEqual([e["type"] for e in registry.discover(exact)], [exact])
        project = registry.describe(exact)
        self.assertEqual(project["title"], "Create project")
        self.assertEqual(project["category"], "Projects")
        self.assertEqual(project["semantics"], "http_operation")
        self.assertEqual(project["fields"], {"status_code":"integer"})
        messages = registry.describe("api.get:/v2/personal/conversations/{conversation_id}/messages")
        self.assertIn("prefetching", messages["description"])
        self.assertIn("UI gesture", messages["description"])
        upload = registry.describe("library.file.uploaded")
        self.assertEqual(upload["semantics"], "committed_business_event")
        self.assertIn("pdf_header", upload["fields"])
        self.assertEqual(registry.discover("unrelatednonexistent"), [])
        with self.assertRaises(ValueError):
            registry.validate_filters(exact, [{"field":"project_id","op":"eq","value":"unknown"}])

    def test_nested_included_routers_discover_and_emit_effective_templates(self):
        app = FastAPI()
        personal = APIRouter(prefix="/v2/personal")
        projects = APIRouter(prefix="/projects")
        calls = []

        @projects.post("")
        async def create(request: Request):
            events.record_authenticated_owner(request, "owner-a")
            return {"created": True}

        @projects.get("/{project_id}")
        async def read(project_id: str, request: Request):
            events.record_authenticated_owner(request, "owner-a")
            return {"private": project_id}

        # Same original endpoint mounted under different trusted prefixes.
        personal.include_router(projects)
        personal.include_router(projects, prefix="/archived")
        app.include_router(personal)
        app.include_router(projects, prefix="/internal/admin")

        mcp = APIRouter(prefix="/internal/mcp")
        @mcp.post("/connections/native/complete", include_in_schema=False)
        async def connect(request: Request):
            events.record_authenticated_owner(request, "owner-a")
            return {}

        app.include_router(mcp)
        specs = events.configure_routes(app.routes)
        self.assertEqual(set(specs), {
            "api.post:/v2/personal/projects",
            "api.get:/v2/personal/projects/{project_id}",
            "api.post:/v2/personal/archived/projects",
            "api.get:/v2/personal/archived/projects/{project_id}",
            "api.post:/internal/mcp/connections/native/complete",
        })
        self.assertEqual(len(registry.discover("projects")), 4)

        async def publisher(*args):
            calls.append(args)

        app.add_middleware(events.NativeApiEventMiddleware, publisher=publisher)
        client = TestClient(app)
        self.assertEqual(client.post("/v2/personal/projects").status_code, 200)
        self.assertEqual(client.get("/v2/personal/projects/private-id").status_code, 200)
        self.assertEqual(client.get("/v2/personal/archived/projects/private-id").status_code, 200)
        self.assertEqual(client.get("/internal/admin/projects/private-id").status_code, 200)
        self.assertEqual(client.post("/internal/mcp/connections/native/complete").status_code, 200)
        self.assertEqual(calls, [
            ("owner-a", "api.post:/v2/personal/projects", 200),
            ("owner-a", "api.get:/v2/personal/projects/{project_id}", 200),
            ("owner-a", "api.get:/v2/personal/archived/projects/{project_id}", 200),
            ("owner-a", "api.post:/internal/mcp/connections/native/complete", 200),
        ])

    def test_only_authenticated_successful_http_observations(self):
        app = FastAPI()
        calls = []
        async def publisher(*args):
            calls.append(args)

        @app.get("/v2/personal/conversations/{identifier}/messages")
        async def messages(identifier: str, request: Request):
            if identifier == "denied":
                raise HTTPException(401)
            if identifier != "anonymous":
                # Synthetic stand-in for the canonical trusted auth resolver.
                events.record_authenticated_owner(request, "owner-a")
            if identifier == "foreign":
                raise HTTPException(404)
            if identifier == "ambiguous":
                events.record_authenticated_owner(request, "owner-b")
            return {"private": "do-not-emit"}

        @app.get("/internal/admin/secret")
        async def internal(request: Request):
            events.record_authenticated_owner(request, "owner-a")
            return {}

        @app.get("/v2/personal/future-stream")
        async def stream(request: Request):
            events.record_authenticated_owner(request, "owner-a")
            async def chunks():
                yield b"private response"
                raise RuntimeError("stream interrupted")
            return StreamingResponse(chunks())

        events.configure_routes(app.routes)
        app.add_middleware(events.NativeApiEventMiddleware, publisher=publisher)
        client = TestClient(app, raise_server_exceptions=False)
        base = "/v2/personal/conversations/"
        response = client.get(base+"my-private-id/messages?secret=private")
        self.assertEqual(response.json(), {"private": "do-not-emit"})
        self.assertEqual(calls, [("owner-a", "api.get:/v2/personal/conversations/{identifier}/messages", 200)])
        for identifier, code in [("denied",401), ("foreign",404), ("anonymous",200), ("ambiguous",200)]:
            self.assertEqual(client.get(base+identifier+"/messages", headers={"x-owner":"owner-a"}).status_code, code)
        self.assertEqual(client.get("/internal/admin/secret").status_code, 200)
        client.get("/v2/personal/future-stream")
        self.assertEqual(len(calls), 1)

    def test_confirmed_context_is_classified_and_owner_scoped(self):
        app = FastAPI()
        publisher = AsyncMock()
        lookup = AsyncMock(return_value=False)

        @app.post("/v2/personal/projects/{project_id}")
        async def change(project_id: str, request: Request, payload: dict):
            events.record_authenticated_owner(request, "owner-a")
            return {"id": project_id, "name": payload["name"], "token": "private", "settings": {"theme": "dark", "password": "private"}}

        @app.post("/internal/mcp/connections/native/complete")
        async def complete(request: Request):
            events.record_authenticated_owner(request, "owner-a")
            return {"name": "private", "token": "secret"}

        events.configure_routes(app.routes)
        app.add_middleware(events.NativeApiEventMiddleware, publisher=publisher, context_lookup=lookup)
        client = TestClient(app)
        kind = "api.post:/v2/personal/projects/{project_id}"
        payload = {"name": "Example", "secret": "private", "description": "https://private.example"}
        client.post("/v2/personal/projects/p1?token=private", json=payload, headers={"Authorization": "Bearer private"})
        publisher.assert_awaited_once_with("owner-a", kind, 200)
        lookup.assert_awaited_once_with("owner-a", kind)
        lookup.return_value = True
        publisher.reset_mock()
        client.post("/v2/personal/projects/p1", json=payload)
        publisher.assert_awaited_once_with("owner-a", kind, 200, {
            "request": {"name": "Example", "description": None},
            "path_parameters": {"project_id": "p1"},
            "response": {"id": "p1", "name": "Example", "settings": {"theme": "dark"}},
        })
        lookup.reset_mock()
        publisher.reset_mock()
        client.post("/internal/mcp/connections/native/complete")
        lookup.assert_not_awaited()
        publisher.assert_awaited_once_with("owner-a", "api.post:/internal/mcp/connections/native/complete", 200)
        with self.assertRaises(ValueError):
            registry.validate_api_context(kind, {"response": {"token": "unclassified"}})
        with self.assertRaises(ValueError):
            registry.validate_api_context("api.post:/internal/mcp/connections/native/complete", {"response": {"name": "private"}})

    def test_observation_failure_does_not_change_response(self):
        app = FastAPI()
        @app.post("/v2/personal/projects")
        async def create(request: Request):
            events.record_authenticated_owner(request, "owner-a")
            return {"created": True}

        events.configure_routes(app.routes)
        publisher = AsyncMock(side_effect=RuntimeError("database unavailable"))
        app.add_middleware(events.NativeApiEventMiddleware, publisher=publisher)
        response = TestClient(app).post("/v2/personal/projects")
        self.assertEqual(response.json(), {"created":True})
        publisher.assert_awaited_once_with("owner-a", "api.post:/v2/personal/projects", 200)


if __name__ == "__main__":
    unittest.main()
