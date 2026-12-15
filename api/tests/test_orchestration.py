"""Offline graph and telemetry acceptance. No hosted model or external tools."""
import asyncio
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))


def test_send_fanout_executes_three_bounded_tracks_with_measured_overlap():
    from agent_platform.orchestration import run_parallel_tracks
    gate = asyncio.Event()
    started = []

    async def worker(track):
        started.append(track["id"])
        if len(started) == 3:
            gate.set()
        await asyncio.wait_for(gate.wait(), timeout=1)
        return {"answer": "synthetic " + track["id"],
                "virtual_artifact_paths": ["/workspace/" + track["id"] + ".md"],
                "successful_tools": ["write_file"]}

    tracks = [{"id": x, "prompt": "Review an independent synthetic track"}
              for x in ("physics", "security", "logic")]
    report = asyncio.run(run_parallel_tracks(tracks, worker))
    assert report["completed"] == 3
    assert report["failed"] == 0
    assert report["parallelism_observed"] is True
    assert report["objective_verified"] is False
    assert [x["id"] for x in report["tracks"]] == sorted(started)


def test_partial_failure_is_explicit_not_fabricated_as_success():
    from agent_platform.orchestration import run_parallel_tracks

    async def worker(track):
        if track["id"] == "bad":
            raise RuntimeError("secret-user-text-must-not-leak")
        return {"answer": "synthetic", "objective_verified": True}

    r = asyncio.run(run_parallel_tracks([
        {"id": "good", "prompt": "A"},
        {"id": "bad", "prompt": "B"},
    ], worker))
    assert r["completed"] == 1 and r["failed"] == 1
    assert r["objective_verified"] is False
    assert r["tracks"][0]["failure_type"] == "RuntimeError"
    assert "secret-user-text-must-not-leak" not in str(r)


@pytest.mark.parametrize("tracks", [
    [],
    [{"id": "A", "prompt": "x"}],
    [{"id": "A", "prompt": "x"}] * 2,
    [{"id": "A", "prompt": "x"}, {"id": "B", "prompt": "x"}, {"id": "C", "prompt": "x"},
     {"id": "D", "prompt": "x"}],
    [{"id": "A", "prompt": "x", "model": "unapproved"}, {"id": "B", "prompt": "x"}],
    [{"id": "../escape", "prompt": "x"}, {"id": "B", "prompt": "x"}],
])
def test_parallel_tracks_enforce_resource_and_tool_boundaries(tracks):
    from agent_platform.orchestration import validate_tracks
    with pytest.raises(ValueError):
        validate_tracks(tracks)


def test_langchain_delegation_trace_requires_real_overlapping_completed_calls():
    from agent_platform.delegation_trace import DelegationTrace
    ticks = iter([0, 1_000_000, 2_000_000, 3_000_000, 4_000_000])
    trace = DelegationTrace(clock=lambda: next(ticks))
    trace.on_tool_start({"name": "task"}, "DO NOT STORE", run_id="sub1")
    trace.on_tool_start({"name": "task"}, "DO NOT STORE", run_id="sub2")
    trace.on_tool_end("DO NOT STORE", run_id="sub1")
    trace.on_tool_end("DO NOT STORE", run_id="sub2")
    observed = trace.snapshot()
    assert observed["parallelism_observed"] is True
    assert observed["delegated_calls_observed"] == 2
    assert "DO NOT STORE" not in str(observed)


def test_delegation_trace_excludes_failed_and_unfinished_invocations():
    from agent_platform.delegation_trace import DelegationTrace
    ticks = iter([0, 1_000_000, 2_000_000, 3_000_000, 4_000_000])
    trace = DelegationTrace(clock=lambda: next(ticks))
    trace.on_tool_start({"name": "read_file"}, "x", run_id="noise")
    trace.on_tool_start({"name": "task"}, "x", run_id="one")
    trace.on_tool_start({"name": "task"}, "x", run_id="two")
    trace.on_tool_error(ValueError("bad"), run_id="one")
    snapshot = trace.snapshot()
    assert snapshot["unfinished_calls"] == 1
    assert snapshot["parallelism_observed"] is False
    assert snapshot["delegated_calls_observed"] == 1
    assert snapshot["spans"][0]["status"] == "failed"


def test_parallel_tracks_have_real_wall_deadlines_and_isolate_timeouts():
    from agent_platform.orchestration import run_parallel_tracks

    async def worker(track):
        if track["id"] == "slow":
            await asyncio.sleep(0.3)
        return {"answer": track["id"]}

    report = asyncio.run(run_parallel_tracks([
        {"id": "slow", "prompt": "slow synthetic track"},
        {"id": "fast", "prompt": "fast synthetic track"},
    ], worker, track_timeout_s=0.02))
    assert report["completed"] == 1
    assert report["failed"] == 1
    assert report["tracks"][-1]["status"] == "failed"
    assert report["tracks"][-1]["failure_type"] == "TimeoutError"
    assert report["objective_verified"] is False


@pytest.mark.parametrize("deadline", [0, -1, 241, float("inf"), float("nan"), True])
def test_parallel_deadlines_fail_closed(deadline):
    from agent_platform.orchestration import build_parallel_graph

    async def worker(track):
        return {"answer": "ok"}

    with pytest.raises(ValueError, match="deadline"):
        build_parallel_graph(worker, track_timeout_s=deadline)


def test_incomplete_child_is_not_counted_as_successful_parallel_track():
    from agent_platform.orchestration import run_parallel_tracks
    async def worker(track):
        if track["id"]=="stuck":
            return {"answer":"Partial artifact",
                    "status":"incomplete",
                    "termination_reason":"repeated_tool_cycle",
                    "checkpoint_recovered":True}
        return {"answer":"Actual report", "status":"completed"}
    report=asyncio.run(run_parallel_tracks([
        {"id":"stuck","prompt":"Synthetic stuck child"},
        {"id":"done","prompt":"Synthetic completed child"},
    ], worker))
    assert report["completed"]==1
    assert report["failed"]==1
    partial=next(x for x in report["tracks"] if x["id"]=="stuck")
    assert partial["status"]=="incomplete"
    assert partial["termination_reason"]=="repeated_tool_cycle"
    assert partial["checkpoint_recovered"] is True
    assert report["objective_verified"] is False


def test_dependency_wave_waits_for_both_independent_reports():
    from agent_platform.orchestration import run_parallel_tracks

    async def scenario():
        independent = set()
        done = set()
        gate = asyncio.Event()

        async def worker(track):
            tid = track["id"]
            if tid in {"research", "finance"}:
                independent.add(tid)
                if len(independent) == 2:
                    gate.set()
                await asyncio.wait_for(gate.wait(), 2)
            else:
                assert done == {"research", "finance"}
                reports = track["dependency_reports"]
                assert {r["id"]: r["answer"] for r in reports} == {
                    "research": "result research", "finance": "result finance"}
                assert not any(r["objective_verified"] for r in reports)
            done.add(tid)
            return {"answer": "result " + tid, "status": "completed"}

        return await run_parallel_tracks([
            {"id": "compose", "prompt": "Compose from reports",
             "depends_on": ["research", "finance"]},
            {"id": "research", "prompt": "Research"},
            {"id": "finance", "prompt": "Financial calculations"},
        ], worker)

    report = asyncio.run(scenario())
    assert report["completed"] == 3
    assert report["parallelism_observed"] is True
    assert report["objective_verified"] is False
    waves = {row["id"]: row["wave"] for row in report["tracks"]}
    assert waves["research"] == waves["finance"] < waves["compose"]


def test_dependency_failure_blocks_transitive_dependents_without_dispatch():
    from agent_platform.orchestration import run_parallel_tracks

    started = []
    async def worker(track):
        started.append(track["id"])
        return {"status": "incomplete", "answer": "not usable"}

    result = asyncio.run(run_parallel_tracks([
        {"id": "a", "prompt": "A"},
        {"id": "b", "prompt": "B", "depends_on": ["a"]},
        {"id": "c", "prompt": "C", "depends_on": ["b"]},
    ], worker))
    assert started == ["a"]
    assert result["completed"] == 0 and result["failed"] == 3
    assert [r["status"] for r in result["tracks"]] == ["incomplete", "blocked", "blocked"]


@pytest.mark.parametrize("deps_a,deps_b", [
    (["b"], ["a"]), (["a"], []), (["missing"], []), (["b", "b"], []),
])
def test_dependency_cycles_and_unknown_prerequisites_are_rejected_before_worker(deps_a, deps_b):
    from agent_platform.orchestration import validate_tracks
    with pytest.raises(ValueError):
        validate_tracks([
            {"id": "a", "prompt": "A", "depends_on": deps_a},
            {"id": "b", "prompt": "B", "depends_on": deps_b},
        ])


def test_dependency_dag_keeps_independent_branch_running_on_other_failure():
    from agent_platform.orchestration import run_parallel_tracks
    started = []

    async def worker(track):
        started.append(track["id"])
        if track["id"] == "bad":
            raise RuntimeError("synthetic failure")
        return {"answer": "independent result"}

    result = asyncio.run(run_parallel_tracks([
        {"id": "bad", "prompt": "A"},
        {"id": "independent", "prompt": "B"},
        {"id": "blocked", "prompt": "C", "depends_on": ["bad"]},
    ], worker))
    assert set(started) == {"bad", "independent"}
    rows = {r["id"]: r for r in result["tracks"]}
    assert rows["independent"]["status"] == "reported"
    assert rows["blocked"]["blocked_by"] == ["bad"]
