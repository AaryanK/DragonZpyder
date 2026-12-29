"""Credential-free exact graph -> signed HTTP -> real namespace guest gate.

Run only in the disposable internal-network CI job, never against production.
No model provider, stub transport, fake filesystem or mocked artifact database.
"""
import asyncio
import base64
from contextlib import asynccontextmanager
import hashlib
import json
import os
from pathlib import Path
from urllib.parse import urlsplit
from uuid import UUID, uuid4

import asyncpg
import pytest
from fastapi import HTTPException
from langchain_core.messages import AIMessage, ToolMessage
from langgraph.checkpoint.postgres.aio import AsyncPostgresSaver
from langgraph.store.postgres.aio import AsyncPostgresStore

from agent_platform import artifacts
from agent_platform.computer import ScopedComputerTransport
from agent_platform.computer_admission import ComputerAdmissionPolicy, admitted_run
from agent_platform.harness import build_computer_harness
from agent_platform.computer_artifacts import ComputerArtifacts
from agent_platform.harness_storage import PersonalFilesystem
from agent_platform.run_telemetry import RunTelemetry
from test_harness_tool_acceptance import ToolScript, scripted_call


@pytest.mark.skipif(os.getenv("DZ_HARNESS_NAMESPACE_E2E") != "1",
                    reason="Requires disposable namespace image + PostgreSQL")
def test_real_harness_to_signed_namespace_runner(monkeypatch):
    dsn = os.environ["DZ_HARNESS_E2E_DSN"]
    db_url = urlsplit(dsn)
    assert db_url.username == "harness_ci" and db_url.path == "/harness_ci"
    assert os.environ["DRAGONZPYDER_NAMESPACE_RUNNER_URL"] == "http://harness-ci.railway.internal:3000"
    assert os.environ["DRAGONZPYDER_NAMESPACE_HOST_ID"] == "e" * 32
    assert not os.getenv("RAILWAY_ENVIRONMENT_NAME")
    monkeypatch.setenv("DRAGONZPYDER_COMPUTER_BACKEND", "namespace")
    monkeypatch.setenv("DRAGONZPYDER_COMPUTER_PERSISTENT_FILES_ENABLED", "1")
    monkeypatch.setenv("DRAGONZPYDER_AGENT_ARTIFACTS_ENABLED", "1")
    monkeypatch.setenv("DRAGONZPYDER_ARTIFACT_STORAGE_BACKEND", "postgres")
    monkeypatch.setenv("DRAGONZPYDER_ARTIFACT_KEY_B64", base64.b64encode(os.urandom(32)).decode())
    monkeypatch.setenv("DRAGONZPYDER_AGENT_WEB_SEARCH_ENABLED", "0")
    monkeypatch.setenv("DRAGONZPYDER_AGENT_QUICKJS_ENABLED", "0")
    owner, foreign = "harness-ci-" + uuid4().hex, "harness-ci-" + uuid4().hex
    run_id = uuid4()
    token = uuid4().hex
    raw = ("case=" + token + "\n").encode()
    output = raw.upper()
    checkpoint_scope = {"configurable": {"thread_id": owner + "-first"}, "recursion_limit": 60}
    telemetry = RunTelemetry()
    transport = ScopedComputerTransport.from_environment()
    policy = ComputerAdmissionPolicy("0.01", "1", "2", owner_active=1, global_active=1,
                                     runtime_backend=transport.backend)

    @asynccontextmanager
    async def db_factory():
        db = await asyncpg.connect(dsn)
        try:
            yield db
        finally:
            await db.close()

    async def authorized():
        # This fixture's authenticated owners are synthetic and fixed in
        # trusted test code; actual signed runner enforces scope separately.
        return None

    def make_run(principal, rid):
        return admitted_run(db_factory=db_factory, owner=principal, run_id=rid,
                            policy=policy, transport=transport, deadline_seconds=300,
                            max_calls=16, authorize=authorized)

    async def scenario():
        migration_dir = Path(__file__).resolve().parents[1] / "agent_platform/migrations"
        async with db_factory() as db:
            for name in ("20261125_shared_artifacts.sql", "20261126_computer_admission.sql"):
                await db.execute((migration_dir / name).read_text())
            selected = await artifacts.put(db, owner=owner, name="input.txt", mime="text/plain", data=raw)
            foreign_row = await artifacts.put(db, owner=foreign, name="forbidden.txt", mime="text/plain", data=b"private")
        fid = UUID(selected["id"])
        run = make_run(owner, run_id)
        run.telemetry = telemetry
        binding = ComputerArtifacts(run=run, db_factory=db_factory, owner=owner, run_id=run_id, allowed_ids=[fid])
        manifest = binding.bind_staged_inputs([selected])
        assert len(manifest) == 1 and manifest[0]["sha256"] == hashlib.sha256(raw).hexdigest()
        staged = manifest[0]["planned_path"]
        # The model is scripted, but receives exactly the staged metadata.
        # Shell output comes from the real guest, not from the scripted model.
        model = ToolScript(responses=[
            scripted_call("ls", {"path": "/"}),
            scripted_call("write_file", {"file_path": "/scratch/transient.txt", "content": token}),
            scripted_call("write_file", {"file_path": "/notes/persistent.txt", "content": token}),
            scripted_call("computer_shell", {"command": f"tr '[:lower:]' '[:upper:]' < {staged} > result.txt; cat result.txt"}),
            scripted_call("read_file", {"file_path": "/workspace/result.txt"}),
            scripted_call("computer_publish_file", {"path": "result.txt", "filename": "result.txt", "content_type": "text/plain"}),
            AIMessage(content="Finished."),
        ])
        try:
            async with AsyncPostgresSaver.from_conn_string(dsn) as saver, AsyncPostgresStore.from_conn_string(dsn) as store:
                await saver.setup()
                await store.setup()
                graph = build_computer_harness(model, saver, computer_run=run, computer_artifacts=binding,
                                               personal_store=store, storage_authorize=authorized, telemetry=telemetry)
                state = await asyncio.wait_for(graph.ainvoke({"messages": [("user", "Process selected input: " + json.dumps(manifest))]},
                    config={**checkpoint_scope, "callbacks": [telemetry]}), timeout=300)
                receipts = [m for m in state["messages"] if isinstance(m, ToolMessage)]
                assert [m.name for m in receipts] == ["ls", "write_file", "write_file", "computer_shell", "read_file", "computer_publish_file"]
                assert all(m.status == "success" for m in receipts), receipts
                assert output.decode().strip() in str(receipts[3].content)
                assert output.decode().strip() in str(receipts[4].content)
                assert token in str(state["files"]["/scratch/transient.txt"])
                assert "/notes/persistent.txt" not in state["files"]
                assert "/workspace/result.txt" not in state["files"]
                # A fresh SQL connection establishes independent publication.
                async with db_factory() as db:
                    rows = await db.fetch("SELECT id FROM dz_agent_artifacts WHERE owner_id=$1 AND run_id=$2 AND direction='generated'", owner, run_id)
                    assert len(rows) == 1
                    published, actual = await artifacts.get(db, owner=owner, file_id=rows[0]["id"])
                    assert actual == output and published["sha256"] == hashlib.sha256(output).hexdigest()
                    with pytest.raises(HTTPException) as exc:
                        await artifacts.get(db, owner=foreign, file_id=rows[0]["id"])
                    assert exc.value.status_code == 404
                    with pytest.raises(HTTPException) as exc:
                        await artifacts.get_for_run(db, owner=owner, file_id=UUID(foreign_row["id"]), selected_ids=[UUID(foreign_row["id"])], run_id=run_id)
                    assert exc.value.status_code == 404
        finally:
            assert await run.close()

        # Fresh graph/state/store/Computer grant: same owner retains real disk
        # and notes; foreign owner sees neither. No host-disk read oracle.
        second = make_run(owner, uuid4())
        stranger = make_run(foreign, uuid4())
        try:
            async with AsyncPostgresSaver.from_conn_string(dsn) as saver, AsyncPostgresStore.from_conn_string(dsn) as store:
                second_model = ToolScript(responses=[scripted_call("read_file", {"file_path": "/notes/persistent.txt"}),
                    scripted_call("read_file", {"file_path": "/workspace/result.txt"}), AIMessage(content="Done.")])
                graph = build_computer_harness(second_model, saver, computer_run=second,
                                               personal_store=store, storage_authorize=authorized)
                saved = await graph.aget_state(checkpoint_scope)
                assert token in str(saved.values["files"]["/scratch/transient.txt"])
                fresh_scope = {"configurable": {"thread_id": owner + "-second"}}
                assert not (await graph.aget_state(fresh_scope)).values
                result = await graph.ainvoke({"messages":[("user","Read retained note and file.")]}, config=fresh_scope)
                messages = [m for m in result["messages"] if isinstance(m, ToolMessage)]
                assert token in str(messages[0].content) and output.decode().strip() in str(messages[1].content)
                isolated = PersonalFilesystem(stranger, store=store, authorize=authorized)
                assert (await isolated.aread("/notes/persistent.txt")).error
                assert (await isolated.aread("/workspace/result.txt")).error
        finally:
            assert await second.close()
            assert await stranger.close()

        snapshot = telemetry.snapshot(status="completed")
        events = snapshot["boundary_events"]
        assert any(e["stage"]=="computer_admission" and e["outcome"]=="returned" for e in events)
        assert any(e["stage"]=="computer_readiness" and e["outcome"]=="returned" for e in events)
        assert any(e["stage"]=="computer_execute" and e["outcome"]=="returned" and e.get("exit_status")==0 for e in events)
        assert any(e["stage"]=="computer_cleanup" and e["outcome"]=="confirmed" for e in events)
        assert token not in json.dumps(snapshot) and token.upper() not in json.dumps(snapshot)
        async with db_factory() as db:
            holds = await db.fetch("SELECT state FROM dz_computer_allocations WHERE owner_id=ANY($1::text[])", [owner, foreign])
            assert len(holds) == 6 and all(row["state"]=="destroyed" for row in holds)
        print("DZ_HARNESS_SIGNED_NAMESPACE_E2E_PASSED", json.dumps({
            "graph_tools": [m.name for m in receipts],
            "signed_execution_boundaries": sum(e["stage"]=="computer_execute" for e in events),
            "destroyed_admissions": len(holds),
            "owner_disk_notes_checkpoint_isolation": True,
            "independent_artifact_sha256_verified": True,
        }))

    asyncio.run(scenario())
