"""External MCP boundary tests; no paid model, worker or real account."""
import time
import unittest
from unittest.mock import AsyncMock, patch

import httpx
import jwt
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import rsa
from fastapi import FastAPI, HTTPException

from identity.tokens import SigningIdentity
from agent_platform import harness_mcp as mcp
from agent_platform.harness_mcp_auth import Principal, validate_token
from agent_platform.capability_hub import CapabilityHub

ISSUER = "https://example.test"
RESOURCE = ISSUER + mcp.PATH
ALICE = Principal("alice", frozenset({"harness:discover", "harness:files"}), 100)
BOB = Principal("bob", frozenset({"harness:discover"}), 100)


class TokenTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        private = rsa.generate_private_key(public_exponent=65537, key_size=3072)
        cls.signer = SigningIdentity(ISSUER, "test-key", private.private_bytes(
            serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8,
            serialization.NoEncryption()))

    def token(self, audience=RESOURCE, scope="harness:discover harness:files", **kwargs):
        return self.signer.issue_access_token(authenticated_subject="alice", audience=audience,
                                               scope=scope, **kwargs)

    def test_exact_resource_and_scopes(self):
        principal = validate_token(self.token(), self.signer, RESOURCE)
        self.assertEqual(principal.subject, "alice")
        self.assertIn("harness:files", principal.scopes)
        for token in (self.token(audience="operly"), self.token(scope="operly:access"),
                      self.token(scope="harness:discover operly:access"),
                      self.token(now=int(time.time())-601)):
            with self.assertRaises(HTTPException):
                validate_token(token, self.signer, RESOURCE)

    def test_id_token_rejected(self):
        token = self.signer.issue_id_token(authenticated_subject="alice", client_id="client",
                                           nonce="n"*24, access_token=self.token())
        with self.assertRaises(HTTPException):
            validate_token(token, self.signer, RESOURCE)


class TransportTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.app = FastAPI()
        self.app.include_router(mcp.router)
        self.client = httpx.AsyncClient(transport=httpx.ASGITransport(app=self.app),
                                        base_url=ISSUER, headers={"Accept": "application/json, text/event-stream"})
        self.calls = []

        async def auth(request):
            bearer = request.headers.get("authorization")
            if bearer == "Bearer alice":
                return ALICE
            if bearer == "Bearer bob":
                return BOB
            raise HTTPException(401, "Unauthorized")

        async def catalog(request, principal):
            hub = CapabilityHub()
            async def read(_):
                self.calls.append(principal.subject)
                return {"owner": principal.subject}
            if "harness:files" in principal.scopes:
                hub.register(provider="files", risk="read_only", tools=[
                    mcp.Bound("files_list", "files", "Owned files", mcp.Empty, read)])
            hub.register(provider="computer", risk="local", tools=[
                mcp.Bound("computer_shell", "computer", "Compute", mcp.Empty, read, "local")])
            return hub

        self.patches = [patch.object(mcp, "configuration", return_value=(ISSUER, RESOURCE, "client")),
                        patch.object(mcp, "authenticate", side_effect=auth),
                        patch.object(mcp, "build_catalog", side_effect=catalog)]
        for p in self.patches:
            p.start()

    async def asyncTearDown(self):
        for p in reversed(self.patches):
            p.stop()
        await self.client.aclose()

    async def rpc(self, method, params=None, bearer="alice", id_=1):
        message = {"jsonrpc": "2.0", "method": method, "params": params or {}}
        if id_ is not None:
            message["id"] = id_
        return await self.client.post(mcp.PATH, json=message,
                                      headers={"Authorization": "Bearer "+bearer})

    async def test_auth_required_before_discovery(self):
        response = await self.rpc("initialize", {"protocolVersion": mcp.VERSION}, bearer="none")
        self.assertEqual(response.status_code, 401)
        self.assertIn("resource_metadata=", response.headers["www-authenticate"])
        response = await self.rpc("initialize", {"protocolVersion": mcp.VERSION})
        self.assertEqual(response.json()["result"]["protocolVersion"], mcp.VERSION)

    async def test_progressive_schema_and_owner_isolation(self):
        params = {"name": "harness_read", "arguments": {"operation": "files_list", "arguments": {}}}
        alice = await self.rpc("tools/call", params)
        self.assertFalse(alice.json()["result"]["isError"])
        bob = await self.rpc("tools/call", params, bearer="bob")
        self.assertTrue(bob.json()["result"]["isError"])
        self.assertEqual(self.calls, ["alice"])
        params["arguments"]["arguments"] = {"owner": "bob"}
        self.assertTrue((await self.rpc("tools/call", params)).json()["result"]["isError"])
        self.assertEqual(self.calls, ["alice"])

    async def test_read_primitive_cannot_execute_computer_or_notifications(self):
        params = {"name": "harness_read", "arguments": {"operation": "computer_shell", "arguments": {}}}
        self.assertTrue((await self.rpc("tools/call", params)).json()["result"]["isError"])
        self.assertTrue((await self.rpc("tools/call", {"name":"harness_create_artifact",
            "arguments":{"operation":"computer_shell","arguments":{}}})).json()["result"]["isError"])
        params["arguments"]["operation"] = "files_list"
        self.assertEqual((await self.rpc("tools/call", params, id_=None)).status_code, 202)
        self.assertEqual(self.calls, [])

    async def test_sdk_streamable_http_round_trip(self):
        from mcp import ClientSession
        from mcp.client.streamable_http import streamablehttp_client
        def factory(**kwargs):
            # Real SDK framing over an in-process ASGI transport; no external account.
            return httpx.AsyncClient(transport=httpx.ASGITransport(app=self.app), **kwargs)
        async with streamablehttp_client(RESOURCE, headers={"Authorization":"Bearer alice"},
                                        httpx_client_factory=factory) as (read, write, _):
            async with ClientSession(read, write) as session:
                await session.initialize()
                names = {tool.name for tool in (await session.list_tools()).tools}
                self.assertIn("harness_discover", names)
                result = await session.call_tool("harness_read", {"operation":"files_list","arguments":{}})
                self.assertFalse(result.isError)
        self.assertEqual(self.calls, ["alice"])

    async def test_invalid_origin_and_protocol(self):
        response = await self.client.post(mcp.PATH, json={}, headers={"Origin": "https://other.test"})
        self.assertEqual(response.status_code, 403)
        response = await self.client.post(mcp.PATH, json={}, headers={"Authorization": "Bearer alice",
                                "MCP-Protocol-Version": "unsupported"})
        self.assertEqual(response.status_code, 400)


if __name__ == "__main__":
    unittest.main()
