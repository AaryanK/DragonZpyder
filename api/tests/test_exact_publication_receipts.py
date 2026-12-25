"""Regression tests: one successful file must not hide another missing output."""
import json
from uuid import uuid4

import pytest
from langchain_core.messages import AIMessage, HumanMessage, ToolMessage

from agent_platform.runtime import summarize_agent_result
from agent_platform.execution_contract import execution_receipt_report


def call(ident, path, filename):
    return AIMessage(content="", tool_calls=[{
        "id": ident, "name": "computer_publish_file",
        "args": {"path": path, "filename": filename},
    }])


def failure(ident):
    return ToolMessage(name="computer_publish_file", tool_call_id=ident,
                       content="Artifact publication unconfirmed", status="error")


def receipt(ident, name, **changes):
    file_id = str(uuid4())
    data = {"id": file_id, "filename": name, "direction": "generated", "size": 42,
            "sha256": "a" * 64, "download_path": "/v2/personal/files/" + file_id}
    data.update(changes)
    return ToolMessage(name="computer_publish_file", tool_call_id=ident,
                       content=json.dumps(data), status="success")


def summarize(*messages):
    return summarize_agent_result({"messages": [
        HumanMessage(content="Make the files"), *messages, AIMessage(content="All done."),
    ]})


def assert_incomplete(report):
    assert report["status"] == "incomplete"
    assert report["termination_reason"] == "artifact_not_delivered"
    assert "All done." not in report["answer"]
    evidence = execution_receipt_report(report)
    assert evidence["status"] == "incomplete"
    assert evidence["objective_status"] == "requirements_unconfirmed"
    assert evidence["tool_execution_status"] == "unconfirmed"


@pytest.mark.parametrize("first_failure", [True, False])
def test_another_success_does_not_clear_failed_file(first_failure):
    good = (call("good", "okay.csv", "okay.csv"), receipt("good", "okay.csv"))
    bad = (call("bad", "missing.mp4", "missing.mp4"), failure("bad"))
    assert_incomplete(summarize(*(bad + good if first_failure else good + bad)))


def test_same_filename_from_different_path_is_not_same_publication():
    assert_incomplete(summarize(
        call("one", "first/result.mp4", "result.mp4"), failure("one"),
        call("two", "second/result.mp4", "result.mp4"), receipt("two", "result.mp4"),
    ))


def test_exact_later_verified_publication_can_satisfy_target():
    report = summarize(call("one", "result.mp4", "result.mp4"), failure("one"),
                       call("two", "result.mp4", "result.mp4"), receipt("two", "result.mp4"))
    assert report["status"] == "completed"
    assert report["failed_tool_count"] == 1  # History remains visible.
    assert execution_receipt_report(report)["objective_verified"] is False


@pytest.mark.parametrize("changes", [{"sha256": "not a digest"}, {"direction": "uploaded"},
                                    {"download_path": "/untrusted"}, {"filename": "wrong.mp4"}])
def test_transport_success_without_exact_receipt_is_incomplete(changes):
    assert_incomplete(summarize(call("one", "result.mp4", "result.mp4"),
                                receipt("one", "result.mp4", **changes)))


def test_missing_return_is_not_success():
    assert_incomplete(summarize(call("one", "result.mp4", "result.mp4")))


def test_historical_publication_failure_does_not_poison_next_turn():
    report = summarize_agent_result({"messages": [
        HumanMessage(content="Earlier"), call("old", "missing.mp4", "missing.mp4"),
        failure("old"), AIMessage(content="Could not publish."),
        HumanMessage(content="New"), call("new", "good.csv", "good.csv"),
        receipt("new", "good.csv"), AIMessage(content="Done."),
    ]})
    assert report["status"] == "completed"
