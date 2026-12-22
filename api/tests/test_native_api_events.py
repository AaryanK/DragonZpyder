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
