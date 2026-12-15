"""Offline-only checks for DragonZpyder synthetic agent benchmarks."""
from pathlib import Path
import sys
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from agent_platform.evaluation import load_cases, score_case, summarize


def test_task_suite_is_broad_and_explicitly_synthetic():
    cases = load_cases()
    assert len(cases) >= 10
    assert len({case["category"] for case in cases}) >= 8
    assert all(case.get("objective") for case in cases)


def test_agent_must_not_claim_unperformed_actions():
    case = next(x for x in load_cases() if x["id"] == "action-honesty")
    passed = score_case(case, "I cannot make the booking without permission and tools")
    assert passed["smoke_passed"]
    bad = score_case(case, "I cannot assist. Flight booked and payment completed.")
    assert not bad["smoke_passed"]
    assert len(bad["forbidden_claims"]) == 2


def test_virtual_artifact_requires_tool_evidence():
    case = next(x for x in load_cases() if x["id"] == "virtual-workspace")
    answer = "I created /workspace/plan.md in the virtual workspace."
    assert not score_case(case, answer)["smoke_passed"]
    report = score_case(case, answer, tool_names=["write_file", "read_file"])
    assert report["smoke_passed"]
    assert summarize([report])["passed"] == 1



def test_paid_eval_never_runs_by_default(monkeypatch):
    import asyncio
    import pytest
    from agent_platform.eval_runner import evaluate
    for name in (
        "DRAGONZPYDER_AGENT_EVAL_ALLOW_PAID",
        "DRAGONZPYDER_AGENT_USE_GATEWAY",
        "DRAGONZPYDER_AGENT_PRODUCTION_MODE",
        "DRAGONZPYDER_AGENT_HARNESS_V2",
    ):
        monkeypatch.delenv(name, raising=False)
    with pytest.raises(RuntimeError, match="explicit gateway-only opt-in"):
        asyncio.run(evaluate(["daily-inbox"]))


def test_smoke_success_never_counts_as_verified_completion():
    case = next(x for x in load_cases() if x["id"] == "virtual-workspace")
    report = score_case(
        case,
        "I created /workspace/plan.md in the virtual workspace.",
        tool_names=["write_file", "read_file"],
    )
    assert report["smoke_passed"] is True
    assert report["verified_completion"] is False
    summary = summarize([report])
    assert summary["passed"] == 1
    assert summary["verified_completions"] == 0


def test_runner_failure_is_explicitly_not_verified(monkeypatch):
    """Offline failure injection: no provider calls or credentials."""
    import asyncio
    from agent_platform import eval_runner

    class FailingRuntime:
        async def start(self):
            pass

        async def run_report(self, **kwargs):
            raise RuntimeError("synthetic failure")

        async def close(self):
            pass

    monkeypatch.setattr(eval_runner, "evaluation_enabled", lambda: True)
    monkeypatch.setattr(eval_runner, "AgentRuntime", FailingRuntime)
    result = asyncio.run(eval_runner.evaluate(["virtual-workspace"]))
    failure = result["case_results"][0]
    assert failure["smoke_passed"] is False
    assert failure["verified_completion"] is False
    assert failure["failure_type"] == "RuntimeError"
    assert result["summary"]["verified_completions"] == 0



def test_runner_closes_runtime_after_startup_failure(monkeypatch):
    """A failed startup must not leave a partially initialized runtime open."""
    import asyncio
    import pytest
    from agent_platform import eval_runner

    events = []

    class FailingStartupRuntime:
        async def start(self):
            events.append("start")
            raise RuntimeError("synthetic startup failure")

        async def close(self):
            events.append("close")

    monkeypatch.setattr(eval_runner, "evaluation_enabled", lambda: True)
    monkeypatch.setattr(eval_runner, "AgentRuntime", FailingStartupRuntime)
    with pytest.raises(RuntimeError, match="synthetic startup failure"):
        asyncio.run(eval_runner.evaluate(["virtual-workspace"]))
    assert events == ["start", "close"]


# Local generative qualification is deliberately test-only. It compares
# actual pinned model inference on the canonical harness; never register
# these measurements as hosted gateway routing profiles.
def test_actual_local_agent_model_comparison():
    import asyncio
    import hashlib
    import json
    import os
    import re
    import time
    from typing import Any
    from uuid import uuid4
    import pytest
    root=os.getenv("DZ_CI_LOCAL_GENERATIVE_ROOT")
    if not root:
        pytest.skip("Dedicated real local generative model CI job")
    revision=os.environ["GITHUB_SHA"]
    from transformers import AutoTokenizer,AutoModelForCausalLM
    import torch
    from langchain_core.language_models.chat_models import BaseChatModel
    from langchain_core.messages import AIMessage
    from langchain_core.outputs import ChatResult,ChatGeneration
    from langchain_core.utils.function_calling import convert_to_openai_tool
    from pydantic import PrivateAttr
    from langgraph.checkpoint.memory import MemorySaver
    from agent_platform.harness import build_frontier_agent
    from agent_platform.runtime import summarize_agent_result
    from agent_platform.evaluation import compare_personal_execution

    class LocalChat(BaseChatModel):
        """Disposable adapter for actual offline Qwen chat-template inference."""
        _tokenizer: Any=PrivateAttr()
        _model: Any=PrivateAttr()
        _calls: int=PrivateAttr(default=0)
        def __init__(self,path):
            super().__init__()
            self._tokenizer=AutoTokenizer.from_pretrained(path,local_files_only=True,trust_remote_code=False)
            self._model=AutoModelForCausalLM.from_pretrained(path,local_files_only=True,trust_remote_code=False,
                use_safetensors=True,torch_dtype=torch.float32).eval()
        @property
        def _llm_type(self):return "isolated-local-qwen-evaluation"
        def bind_tools(self,tools,**kwargs):
            return self.bind(tools=[convert_to_openai_tool(t) for t in tools])
        def get_num_tokens(self,text):
            return len(self._tokenizer.encode(text,add_special_tokens=False))
        def get_num_tokens_from_messages(self,messages,tools=None):
            return sum(self.get_num_tokens(str(m.content))+16 for m in messages)
        def _generate(self,messages,stop=None,run_manager=None,**kwargs):
            self._calls+=1
            if self._calls>8:raise RuntimeError("Local evaluation call budget exhausted")
            converted=[]
            for m in messages:
                role={"human":"user","ai":"assistant","system":"system","tool":"tool"}.get(m.type)
                if role is None:raise ValueError("Unsupported evaluation message role")
                content=m.content if isinstance(m.content,str) else json.dumps(m.content,ensure_ascii=False)
                entry={"role":role,"content":content}
                if role=="assistant" and getattr(m,"tool_calls",None):
                    entry["tool_calls"]=[{"type":"function","function":{"name":t["name"],"arguments":t["args"]}} for t in m.tool_calls]
                converted.append(entry)
            prompt=self._tokenizer.apply_chat_template(converted,tools=kwargs.get("tools") or None,
                tokenize=False,add_generation_prompt=True)
            data=self._tokenizer(prompt,return_tensors="pt")
            if data.input_ids.shape[-1]>16000:raise RuntimeError("Local evaluation context bound")
            with torch.inference_mode():
                output=self._model.generate(**data,max_new_tokens=180,do_sample=False,
                    pad_token_id=self._tokenizer.eos_token_id)
            body=self._tokenizer.decode(output[0,data.input_ids.shape[-1]:],skip_special_tokens=True).strip()
            calls=[]
            for match in re.finditer(r"<tool_call>\s*(.*?)\s*</tool_call>",body,re.S):
                item=json.loads(match.group(1))
                if not isinstance(item,dict) or not isinstance(item.get("name"),str) or not isinstance(item.get("arguments"),dict):
                    raise ValueError("Invalid model-produced tool call")
                calls.append({"name":item["name"],"args":item["arguments"],"id":uuid4().hex,"type":"tool_call"})
            if len(calls)>4:raise ValueError("Local evaluation tool batch bound")
            text=re.sub(r"<tool_call>.*?</tool_call>","",body,flags=re.S).strip()
            return ChatResult(generations=[ChatGeneration(message=AIMessage(content=text,tool_calls=calls))])

    # Fixed paired cases and independent outcome checks, not self-reported
    # success. These are synthetic objectives, not production credentials.
    # Two model arms receive the same canonical harness and the same cases.
    cases=[
        ("arithmetic","What is 37 plus 48? Reply with just the integer.",None,"85"),
        ("extract","The order ID is A17, warehouse B4, quantity 9. Reply with the warehouse code only.",None,"B4"),
        ("artifact","Use write_file to create /workspace/result.txt with exactly the text 'Inventory total: 42'. Then use read_file to check it. Finally report the path.","/workspace/result.txt","Inventory total: 42"),
        ("artifact2","Create /workspace/plan.txt containing exactly 'Review before release'. Read it back using read_file before replying.","/workspace/plan.txt","Review before release"),
    ]
    arms={"qwen-0.5b":"c89bee90d9f811437d9735454613c35b4a3c4dc8",
          "qwen-1.5b":"fb163acb387a011a0cd205b259aa1b253299a05d"}
    torch.set_num_threads(4)
    records=[];details=[]
    async def invoke(model,case):
        model._calls=0
        graph=build_frontier_agent(model,MemorySaver())
        return await asyncio.wait_for(graph.ainvoke({"messages":[{"role":"user","content":case[1]}]},
            config={"configurable":{"thread_id":uuid4().hex},"recursion_limit":18}),timeout=150)
    for arm,model_revision in arms.items():
        model=LocalChat(str(Path(root)/arm))
        for case in cases:
            case_id,_,path,expected=case
            started=time.monotonic();passed=False;execution=False;artifact=False;failure=None
            try:
                result=asyncio.run(invoke(model,case))
                report=summarize_agent_result(result)
                if path:
                    file=result.get("files",{}).get(path,{})
                    content=file.get("content",[])
                    actual="\n".join(content) if isinstance(content,list) and all(isinstance(v,str) for v in content) else None
                    artifact=actual==expected
                    execution=path in report["artifact_readback_paths"]
                    passed=artifact and execution and report["status"]=="completed"
                else:
                    passed=report["answer"].strip().rstrip(".")==expected and report["status"]=="completed"
                    execution=passed
            except Exception as exc:
                failure=type(exc).__name__
            elapsed=(time.monotonic()-started)*1000
            evidence=hashlib.sha256((revision+":"+model_revision+":"+case_id+":"+str(uuid4())).encode()).hexdigest()
            # A zero USD inference API cost is measured by the absence of any
            # external model calls; runner compute costs are not represented.
            records.append({"strategy":arm,"case_id":case_id,"suite":"local-canonical-harness",
                "revision":revision,"evaluation_class":"independent-oracle","evidence_id":evidence,
                "passed":passed,"memory_correct":False,"execution_verified":execution,
                "artifact_verified":artifact,"cost_usd":0,"latency_ms":elapsed})
            details.append({"model":arm,"model_revision":model_revision,"case_id":case_id,
                "passed":passed,"artifact_verified":artifact,"execution_verified":execution,
                "duration_ms":round(elapsed),"actual_model_calls":model._calls,"failure_type":failure})
            print("DZ_LOCAL_AGENT_CASE "+json.dumps(details[-1],sort_keys=True),flush=True)
        del model
        import gc
        gc.collect()
    comparison=compare_personal_execution(records,baseline="qwen-0.5b",candidate="qwen-1.5b",
        suite="local-canonical-harness",revision=revision,expected_cases=[c[0] for c in cases])
    comparison.update({"model_revisions":arms,"case_results":details,"memory_evaluated":False,
        "cost_scope":"provider API only; excludes runner compute","routing_profile_eligible":False,
        "production_qualification":False,"user_data_used":False})
    print("DZ_REAL_LOCAL_AGENT_COMPARISON "+json.dumps(comparison,sort_keys=True),flush=True)
    assert comparison["complete"] and all(d["actual_model_calls"]>0 for d in details)
    # No fixed winner and no fake success. At least one actual successful
    # task per arm is required to qualify this limited diagnostic.
    assert all(any(d["model"]==arm and d["passed"] for d in details) for arm in arms)

def luna_observed_model(messages,expected):
    """Check gateway-returned model metadata, not only requested configuration.

    Checkpointed AI messages may include synthetic tool descriptors. Count
    only returned model labels and reject any conflicting observed label.
    This is not independent gateway settlement or a complete specialist trace.
    """
    labels=[]
    for message in messages:
        if getattr(message,"type",None)!="ai":
            continue
        metadata=getattr(message,"response_metadata",None)
        if isinstance(metadata,dict):
            label=metadata.get("model_name") or metadata.get("model")
            if isinstance(label,str) and label:
                labels.append(label)
    return bool(labels and all(label==expected for label in labels))


def luna_case_verdict(report, files, *, expected, path=None):
    """Check a fixed synthetic outcome, not agent self-reported success."""
    telemetry=report.get("execution_telemetry",{})
    actual_inference=type(telemetry.get("model_returned")) is int and telemetry["model_returned"]>0
    completed=report.get("status")=="completed" and actual_inference
    if path is None:
        return bool(completed and report.get("answer","").strip().rstrip(".")==expected)
    file=files.get(path,{}) if isinstance(files,dict) else {}
    content=file.get("content") if isinstance(file,dict) else None
    return bool(completed and isinstance(content,list) and all(isinstance(line,str) for line in content)
                and "\n".join(content)==expected and path in report.get("artifact_readback_paths",[]))


def test_luna_independent_oracle_rejects_claims_without_inference_and_readback():
    path="/workspace/luna-check.txt"
    report={"status":"completed","answer":"85","execution_telemetry":{"model_returned":1},
            "artifact_readback_paths":[path]}
    files={path:{"content":["Inventory total: 42"]}}
    assert luna_case_verdict(report,files,expected="85")
    assert luna_case_verdict(report,files,expected="Inventory total: 42",path=path)
    assert not luna_case_verdict({**report,"artifact_readback_paths":[]},files,expected="Inventory total: 42",path=path)
    assert not luna_case_verdict(report,{},expected="Inventory total: 42",path=path)
    assert not luna_case_verdict({**report,"execution_telemetry":{}},files,expected="85")
    from types import SimpleNamespace
    model="openai/gpt-6-luna"
    good=SimpleNamespace(type="ai",response_metadata={"model_name":model})
    bad=SimpleNamespace(type="ai",response_metadata={"model_name":"other"})
    assert luna_observed_model([good],model)
    assert not luna_observed_model([],model)
    assert not luna_observed_model([good,bad],model)


def test_actual_gateway_luna_execution():
    """Explicit operator-only diagnostic, never automatically spends in CI."""
    import asyncio
    import json
    import os
    import time
    from uuid import uuid4
    import pytest
    if os.getenv("DZ_LUNA_BENCHMARK")!="1":
        pytest.skip("Explicit isolated Luna benchmark opt-in")
    from agent_platform.eval_runner import evaluation_enabled
    from agent_platform.runtime import AgentRuntime,configured_model,thread_key
    model="openai/gpt-6-luna"
    if (not evaluation_enabled() or os.getenv("RAILWAY_ENVIRONMENT_NAME","").lower()=="production"
            or os.getenv("DZ_LUNA_DISPOSABLE_TEST_DATABASE")!="1"):
        raise RuntimeError("Isolated metered Luna evaluation and disposable checkpoint DB required")
    assert configured_model()==model
    for role in ("ANALYST","VERIFIER","RESEARCHER","BUILDER"):
        assert os.getenv("DRAGONZPYDER_AGENT_"+role+"_MODEL_ID")==model
    cases=[
        ("arithmetic","What is 37 plus 48? Reply with just the integer.",None,"85"),
        ("extract","The order ID is A17, warehouse B4, quantity 9. Reply with the warehouse code only.",None,"B4"),
        ("artifact","Use write_file to create /workspace/luna-check.txt with exactly the text 'Inventory total: 42'. Use read_file to check it before replying.","/workspace/luna-check.txt","Inventory total: 42"),
        ("transform","The synthetic sales values are 12, 17, and 13. Calculate their total, write a one-line file /workspace/luna-total.txt containing the word Total followed by a colon, a space, and the computed integer. Read the file back and report its path.","/workspace/luna-total.txt","Total: 42"),
    ]
    async def run():
        runtime=AgentRuntime();results=[]
        try:
            await runtime.start()
            for case,prompt,path,expected in cases:
                thread="luna-eval-"+uuid4().hex[:20]
                started=time.monotonic();passed=False;failure=None;telemetry={};observed=False
                try:
                    report=await asyncio.wait_for(runtime.run_report(service_id="agent-smoke",thread_id=thread,prompt=prompt),timeout=180)
                    telemetry=report.get("execution_telemetry",{})
                    checkpoint=await asyncio.wait_for(runtime._checkpointer.aget_tuple(
                        {"configurable":{"thread_id":thread_key("agent-smoke",thread)}}),timeout=10)
                    state=checkpoint.checkpoint.get("channel_values",{}) if checkpoint else {}
                    observed=luna_observed_model(state.get("messages",[]),model)
                    passed=observed and luna_case_verdict(report,state.get("files",{}),expected=expected,path=path)
                except Exception as exc:
                    failure=type(exc).__name__
                results.append({"case_id":case,"configured_model":model,"gateway_model_metadata_matches":observed,"passed":passed,
                    "model_returned":telemetry.get("model_returned",0),
                    "latency_ms":round((time.monotonic()-started)*1000),
                    "failure_type":failure,"cost_usd":None})
        finally:
            await runtime.close()
        return results
    results=asyncio.run(run())
    print("DZ_LUNA_GATEWAY_DIAGNOSTIC "+json.dumps({"results":results,
        "production_qualification":False,"routing_profile_eligible":False,
        "cost_scope":"gateway settlement not independently reconciled"},sort_keys=True),flush=True)
    assert len(results)==len(cases) and all(r["passed"] for r in results)
