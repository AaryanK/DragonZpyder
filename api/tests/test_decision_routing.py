import pytest

from agent_platform.decision_routing import ROUTES, decision_request, recommend_route

ALLOWED = frozenset({"direct", "lookup", "agentic", "persistent"})


def answer(choice="lookup", probability=.96, confidence=.96):
    return {"answers": {"execution_route": {
        "type": "choice", "choice": choice, "confidence": confidence,
        "probabilities": {k: probability if k == choice else (1-probability)/4 for k in ROUTES},
    }}}


def test_request_uses_fixed_criteria_and_approved_model():
    request = decision_request(model="typesafe/jev-1.14",
        approved_models=frozenset({"typesafe/jev-1.14"}),
        sanitized_objective="List my workflows")
    assert request["questions"]["execution_route"]["criteria"] == ROUTES
    assert request["state"] == {"objective": "List my workflows"}
    with pytest.raises(ValueError):
        decision_request(model="unapproved", approved_models=frozenset(),
                         sanitized_objective="List workflows")


@pytest.mark.parametrize("objective", ["", "   ", "x" * 4001])
def test_objective_is_bounded(objective):
    with pytest.raises(ValueError):
        decision_request(model="approved", approved_models=frozenset({"approved"}),
                         sanitized_objective=objective)


@pytest.mark.parametrize("choice", list(ALLOWED))
def test_high_confidence_candidate(choice):
    assert recommend_route(answer(choice), eligible_routes=ALLOWED).route == choice


def test_ineligible_route_cannot_expand_scope():
    result = recommend_route(answer("persistent"), eligible_routes=frozenset({"agentic"}))
    assert result.route == "agentic"
    assert result.reason == "route_ineligible_or_uncertain"


@pytest.mark.parametrize("response", [
    None, {}, answer("uncertain"), answer(probability=.60),
    answer(confidence=.40), answer(probability=float("nan")),
    answer(probability=float("inf")), answer(probability=-.1),
])
def test_uncertain_or_invalid_decision_uses_existing_agent(response):
    assert recommend_route(response, eligible_routes=ALLOWED).route == "agentic"


def test_refusal_and_unknown_option():
    response = answer()
    response["answers"]["execution_route"]["refusal"] = "refused"
    assert recommend_route(response, eligible_routes=ALLOWED).route == "agentic"
    response = answer()
    response["answers"]["execution_route"]["choice"] = "invented"
    assert recommend_route(response, eligible_routes=ALLOWED).route == "agentic"


def test_probability_distribution_must_be_complete_and_consistent():
    response = answer()
    response["answers"]["execution_route"]["probabilities"].pop("direct")
    assert recommend_route(response, eligible_routes=ALLOWED).route == "agentic"
    response = answer()
    response["answers"]["execution_route"]["probabilities"]["direct"] = .9
    assert recommend_route(response, eligible_routes=ALLOWED).route == "agentic"


def test_missing_fallback_is_configuration_error():
    with pytest.raises(ValueError):
        recommend_route(answer(), eligible_routes=frozenset({"lookup"}))


def test_shadow_decision_uses_one_injected_transport_and_calibration():
    import asyncio
    from agent_platform.decision_routing import shadow_decision, calibration_summary
    calls=[]
    async def transport(payload):
        calls.append(payload)
        return answer("lookup")
    rec=asyncio.run(shadow_decision(transport=transport,sanitized_objective="List workflows",
        model="approved",approved_models=frozenset({"approved"}),eligible_routes=ALLOWED))
    assert rec.route=="lookup" and len(calls)==1
    assert calibration_summary([(rec,"lookup")])=={"cases":1,"accepted":1,"correct":1,"coverage":1.0,"accepted_accuracy":1.0}


def test_authoring_skill_only_returns_reviewed_instructions():
    from agent_platform.decision_routing import authoring_skill_tool
    skill=authoring_skill_tool()
    assert "real tables" in skill.invoke({"skill":"document"})
    assert "independently computed" in skill.invoke({"skill":"spreadsheet"})


def test_descriptor_never_transmits_raw_objective():
    from agent_platform.decision_routing import routing_descriptor,_DESCRIPTOR_VALUES
    secret="SECRET-NOT-A-PROVIDER-INPUT"
    descriptor=routing_descriptor("Create a PDF about "+secret)
    assert descriptor in _DESCRIPTOR_VALUES and secret not in descriptor


def test_gateway_shadow_uses_private_fixed_descriptor_and_metered_receipt(monkeypatch):
    import asyncio
    from agent_platform.decision_routing import gateway_shadow_decision
    monkeypatch.setenv("DRAGONZPYDER_DECISION_SHADOW_ENABLED","1")
    monkeypatch.setenv("DRAGONZPYDER_AGENT_GATEWAY_BASE_URL","https://gateway.example/internal/agent/v1")
    monkeypatch.setenv("DRAGONZPYDER_AGENT_GATEWAY_TOKEN","x"*40)
    class Response:
        status_code=200
        headers={"x-dragonzpyder-audit":"persisted"}
        content=b"{}"
        def json(self):return answer("direct")
    class Http:
        calls=[]
        async def post(self,url,**kw):
            self.calls.append((url,kw["json"]))
            return Response()
    http=Http()
    rec=asyncio.run(gateway_shadow_decision(http,objective="Hello!",
        semantic_intent={"kind":"direct"},semantic_attempted=True))
    assert rec.route=="direct"
    assert http.calls==[("https://gateway.example/internal/agent/v1/decisions",{"descriptor":"short self-contained conversational request"})]
    assert asyncio.run(gateway_shadow_decision(http,objective="private",durable=True)) is None
    assert len(http.calls)==1


def test_unclassified_objective_does_not_infer_a_route():
    from agent_platform.decision_routing import routing_descriptor
    assert routing_descriptor("hello") == routing_descriptor("Create a PDF")
    assert routing_descriptor("研究してください") == "general objective with uncertain requirements"


def test_decision_usage_normalizes_provider_fields_without_inventing_cost():
    from agent_platform.decision_routing import decision_usage_for_ledger
    from usage_ledger import token_usage
    native={"usage":{"input_tokens":447,"output_tokens":69,"cost":.000018774}}
    normalized=decision_usage_for_ledger(native)
    usage=token_usage(normalized)
    assert usage["input_tokens"]==447 and usage["output_tokens"]==69
    assert usage["total_tokens"]==516 and usage["provider_cost_usd"] is not None
    assert "prompt_tokens" not in native["usage"]
    assert token_usage(decision_usage_for_ledger({"usage":{"input_tokens":1}}))["provider_cost_usd"] is None


@pytest.mark.parametrize("environment,approved,expected_status",[
    ("production",True,200),("production",False,503),("staging",True,200)])
def test_gateway_reuses_shared_key_and_existing_ceiling(monkeypatch,environment,approved,expected_status):
    import asyncio,json
    from contextlib import asynccontextmanager
    from types import SimpleNamespace
    from decimal import Decimal
    from uuid import uuid4
    from agent_platform import key_budget
    from agent_platform.decision_routing import decision_gateway
    from agent_platform.inference_telemetry import origin_headers
    monkeypatch.setenv("OPENROUTER_API_KEY","shared-test-key-not-a-real-credential")
    monkeypatch.delenv("DRAGONZPYDER_DECISION_OPENROUTER_API_KEY",raising=False)
    monkeypatch.setenv("DRAGONZPYDER_DECISION_SHADOW_ENABLED","1")
    monkeypatch.setenv("DRAGONZPYDER_AGENT_TOOL_CALLS_ENABLED","1")
    monkeypatch.setenv("RAILWAY_ENVIRONMENT_NAME",environment)
    monkeypatch.setenv("DRAGONZPYDER_STAGING_PAID_TEST_CAP_USD","0.50")
    monkeypatch.delenv("DRAGONZPYDER_AGENT_PAID_TEST_MAX_KEY_LIMIT_USD",raising=False)
    monkeypatch.delenv("DRAGONZPYDER_SHARED_AGENT_HOURLY_QUOTA",raising=False)
    checked=[]
    async def verify(http,key,*,max_total):
        checked.append((key,max_total))
        return {"approved":approved}
    monkeypatch.setattr(key_budget,"verify_key_budget",verify)
    payload=json.dumps({"descriptor":"short self-contained conversational request"}).encode()
    class Response:
        status_code=200
        content=b"{}"
        headers={}
        def json(self):return {**answer("direct"),"model":"typesafe/jev-1.14","usage":{"input_tokens":20,"output_tokens":3,"cost":.000001}}
    class Http:
        calls=[]
        async def post(self,url,**kw):
            self.calls.append((url,kw["headers"]["Authorization"]))
            return Response()
    class Request:
        method="POST"
        url=SimpleNamespace(path="/internal/agent/v1/decisions")
        headers={"content-length":str(len(payload)),**{k.lower():v for k,v in origin_headers("test",uuid4()).items()}}
        app=SimpleNamespace(state=SimpleNamespace(http=Http()))
        async def body(self):return payload
    class Ledger:
        available=True
        rows=[]
        async def record(self,**kw):
            self.rows.append(kw)
            return True
    class Runtime:
        async def enter(self):return True
        async def leave(self):pass
        async def charge(self):return True
    class Pacer:
        @asynccontextmanager
        async def slot(self):yield
    request=Request()
    ledger=Ledger()
    result=asyncio.run(decision_gateway(request,ledger=ledger,runtime=Runtime(),pacer=Pacer()))
    assert result.status_code==expected_status
    assert checked==[("shared-test-key-not-a-real-credential",Decimal("3.00" if environment=="production" else "0.50"))]
    assert bool(request.app.state.http.calls)==approved
    assert ledger.rows[0]["operation"]=="decision"
    if approved:
        assert request.app.state.http.calls[0]==("https://openrouter.ai/api/alpha/decisions","Bearer shared-test-key-not-a-real-credential")
        assert ledger.rows[0]["response"]["usage"]["total_tokens"]==23
        assert result.headers["x-dragonzpyder-audit"]=="persisted"


def test_model_contract_authoring_and_structure_evidence():
    import json
    from agent_platform.adaptive_routing import choose_route, parse_semantic_intent
    from agent_platform.execution_contract import native_structure_evidence
    prompt="Create and deliver pack-1.pdf, pack-1.docx, pack-1.xlsx and pack-1.pptx."
    reqs=[{"filename":"pack-1."+ext} for ext in ("pdf","docx","xlsx","pptx")]
    structure={"pdf":{"table_sections_requested":1},"docx":{"tables":1},
               "pptx":{"slides":2,"charts":1,"widescreen":True}}
    intent=parse_semantic_intent(json.dumps({"kind":"authoring","artifacts":reqs,
        "structure":structure,"methods":[]}),prompt)
    assert intent is not None
    assert choose_route(objective=prompt,default_model="default",cheap_model=None,
        reasoning_model="reason",builder_model="builder",
        approved_models=frozenset({"default","reason","builder"}),semantic_intent=intent).tier=="authoring"
    files=[{"filename":r["filename"],"id":str(i)} for i,r in enumerate(reqs)]
    quality={"0":{"structural_readback":True,"table_sections_requested":0},
             "1":{"structural_readback":True,"tables":0},
             "3":{"structural_readback":True,"slides":1,"charts":1,"widescreen":True}}
    result=native_structure_evidence(reqs,files,quality,expected=structure)
    assert {(x["output"],x["metric"]) for x in result["missing"]}=={
        ("pack-1.pdf","table_sections_requested"),("pack-1.docx","tables"),("pack-1.pptx","slides")}
    quality["0"]["table_sections_requested"]=1
    quality["1"]["tables"]=1
    quality["3"]["slides"]=2
    assert native_structure_evidence(reqs,files,quality,expected=structure)["missing"]==[]


def test_abstained_jev_keeps_proposal_without_applying_it():
    rec=recommend_route(answer("direct",.62,.62),eligible_routes=ALLOWED)
    assert rec.route=="agentic" and rec.reason=="decision_low_confidence"
    assert rec.proposed_route=="direct" and rec.margin>0


def test_semantic_intent_routing_uses_typed_contract_not_english_keywords():
    from agent_platform.adaptive_routing import choose_route, parse_semantic_intent
    import json
    common=dict(default_model="default",cheap_model="fast",reasoning_model="reason",
                builder_model="builder",approved_models=frozenset({"default","fast","reason","builder"}),
                semantic_attempted=True)
    for prompt, kind, model in (
        ("नमस्ते", "direct", "fast"),
        ("Don't schedule a workflow; just say hello", "direct", "fast"),
        ("Mañana a esta hora vuelve a comprobarlo", "persistent", "reason"),
        ("これを報告書にして", "authoring", "builder"),
        ("What does the word workflow mean?", "direct", "fast"),
    ):
        raw=json.dumps({"kind":kind,"artifacts":[],"structure":{},"methods":[]})
        intent=parse_semantic_intent(raw,prompt)
        assert intent is not None
        assert choose_route(objective=prompt,semantic_intent=intent,**common).model==model
    assert choose_route(objective="research workflow report",semantic_intent=None,**common).model=="default"
    assert choose_route(objective="hello",semantic_intent={"kind":"direct"},has_attachments=True,**common).model=="reason"


def test_semantic_contract_rejects_invented_filename_and_untrusted_permission():
    from agent_platform.adaptive_routing import parse_semantic_intent
    import json
    objective="Quiero un resumen en informe.pdf con una tabla."
    value={"kind":"authoring","artifacts":[{"filename":"informe.pdf"}],
           "structure":{"pdf":{"table_sections_requested":1}},"methods":[]}
    assert parse_semantic_intent(json.dumps(value),objective)==value
    assert parse_semantic_intent(json.dumps({**value,"allow_durable":True}),objective) is None
    assert parse_semantic_intent(json.dumps({**value,"artifacts":[{"filename":"invented.pdf"}]}),objective) is None
    assert parse_semantic_intent(json.dumps({**value,"methods":["arbitrary_tool"]}),objective) is None
    assert parse_semantic_intent(json.dumps({**value,"structure":{"pdf":{"tables":1}}}),objective) is None


def test_semantic_classifier_uses_metered_model_and_preserves_objective(monkeypatch):
    import asyncio,json
    from types import SimpleNamespace
    from agent_platform.adaptive_routing import classify_intent
    monkeypatch.setenv("DRAGONZPYDER_AGENT_USE_GATEWAY","1")
    monkeypatch.setenv("DRAGONZPYDER_ADAPTIVE_ROUTING_ENABLED","1")
    monkeypatch.setenv("DRAGONZPYDER_AGENT_MODEL_ID","test-default")
    monkeypatch.setenv("DRAGONZPYDER_AGENT_FAST_MODEL_ID","test-fast")
    monkeypatch.setenv("DRAGONZPYDER_RUNTIME_ALLOWED_MODELS","test-default,test-fast")
    objective="har bihana hera ani farak pare bhana"
    calls=[]
    class Model:
        async def ainvoke(self,messages):
            assert json.loads(messages[-1]["content"])["objective"]==objective
            return SimpleNamespace(content=json.dumps({"kind":"persistent","artifacts":[],"structure":{},"methods":["workflow_schedule"]}))
    def factory(**kwargs):
        calls.append(kwargs)
        return Model()
    result=asyncio.run(classify_intent(objective,model_factory=factory,parent_job_id="test-parent"))
    assert result["kind"]=="persistent"
    assert calls==[{"model_override":"test-fast","parent_job_id":"test-parent"}]
    class Invalid:
        async def ainvoke(self,messages):return SimpleNamespace(content="not JSON")
    assert asyncio.run(classify_intent(objective,model_factory=lambda **kw:Invalid())) is None

def test_semantic_search_hints_are_bounded_and_do_not_grant_authority():
    import json
    from agent_platform.adaptive_routing import parse_semantic_intent, choose_route
    raw={"kind":"lookup","artifacts":[],"structure":{},"methods":[],
         "capability_queries":["search email messages","list correspondence"]}
    assert parse_semantic_intent(json.dumps(raw),"मेरे ईमेल दिखाओ")==raw
    for invalid in (["x"]*4, ["x"*121], ["line\nbreak"], [42], "email"):
        assert parse_semantic_intent(json.dumps({**raw,"capability_queries":invalid}),"test") is None
    route=choose_route(objective="hello",default_model="default",cheap_model="fast",
        reasoning_model="reason",approved_models=frozenset({"default","fast","reason"}),
        semantic_attempted=True,semantic_intent={**raw,"kind":"direct","methods":["python_execution"]})
    assert route.model=="default"


def test_research_mode_is_model_declared_and_validated():
    import json
    from agent_platform.adaptive_routing import parse_semantic_intent
    data={"kind":"lookup","artifacts":[],"structure":{},"methods":[],
          "research_mode":"synthesis"}
    assert parse_semantic_intent(json.dumps(data),"最新情報を調べて")["research_mode"]=="synthesis"
    assert parse_semantic_intent(json.dumps({**data,"research_mode":"guess"}),"test") is None


def canary_body(**updates):
    return {"fixture":"compound","stage":"primary","names":["computer_python","create_text_artifact"],
            "scope":[],"observed":[],"nodes":[],"event":"initial",**updates}


@pytest.mark.parametrize("updates", [
    {"fixture":"customer prompt"}, {"names":["mcp_read_private_account"]},
    {"scope":["arbitrary_tool"]}, {"observed":[["computer_python","private result"]]},
    {"nodes":[{"tools":["computer_python"],"depends_on":[0]}]},
    {"nodes":[{"tools":["unavailable"],"depends_on":[]}]},
    {"nodes":[{"tools":["computer_python"],"depends_on":[],"instruction":"private text"}]},
    {"stage":"unreviewed"}, {"event":"private message"},
])
def test_canary_gateway_rejects_unreviewed_state(updates):
    from agent_platform.decision_routing import canary_decision_payload
    with pytest.raises(ValueError):
        canary_decision_payload(canary_body(**updates),model="test")


def test_canary_gateway_builds_fixed_payload_without_expected_answers():
    from agent_platform.decision_routing import canary_decision_payload,CANARY_PROMPTS
    data=canary_decision_payload(canary_body(),model="test")
    assert data["state"]["fixture_objective"]==CANARY_PROMPTS["compound"]
    assert "2870" not in str(data)
    assert data["questions"]["needs_tools"]["type"]=="noul"
    assert "cap_compute" in data["questions"]
    graph=canary_decision_payload(canary_body(stage="objectives",nodes=[
        {"tools":["computer_python"],"depends_on":[]},
        {"tools":["create_text_artifact"],"depends_on":[0]}]),model="test")
    assert "d1_0" in graph["questions"]


def test_recursive_canary_uses_same_native_registry_and_coarse_events(monkeypatch):
    import asyncio,json
    from types import SimpleNamespace
    from langchain_core.messages import HumanMessage,ToolMessage
    from agent_platform.decision_routing import RecursiveCanary,canary_decision_payload,CANARY_PROMPTS
    monkeypatch.setenv("DRAGONZPYDER_RECURSIVE_CANARY_ENABLED","1")
    monkeypatch.setenv("DRAGONZPYDER_AGENT_GATEWAY_BASE_URL","https://gateway.example/internal/agent/v1")
    monkeypatch.setenv("DRAGONZPYDER_AGENT_GATEWAY_TOKEN","x"*40)
    calls=[]
    class Http:
        async def post(self,url,**kwargs):
            body=kwargs["json"]
            calls.append(body)
            payload=canary_decision_payload(body,model="test")
            scores={}
            for key in payload["questions"]:
                scores[key]=.95 if key in {"needs_tools","needs_decomposition","cap_compute","cap_artifacts",
                    "t_computer_python","t_create_text_artifact","complete"} else .05
            return SimpleNamespace(status_code=200,headers={"x-dragonzpyder-audit":"persisted",
                "x-dragonzpyder-request-id":"fixture-receipt"},content=b"{}",
                json=lambda:{"answers":{k:{"noul":v} for k,v in scores.items()}})
    class Compiler:
        async def ainvoke(self,messages):
            assert json.loads(messages[-1]["content"])["objective"]==CANARY_PROMPTS["compound"]
            return SimpleNamespace(content=json.dumps({"objectives":[
                {"instruction":"Compute","tools":["computer_python"],"depends_on":[]},
                {"instruction":"Publish","tools":["create_text_artifact"],"depends_on":[0]}]}))
    async def run():
        trial=RecursiveCanary(fixture="compound",http=Http(),compiler=Compiler(),arm="recursive")
        tools=[SimpleNamespace(name=n) for n in ("computer_python","create_text_artifact","computer_shell",
              "generate_image","discover_capabilities","mcp_read_private_account")]
        messages=[HumanMessage(content=CANARY_PROMPTS["compound"])]
        selected=await trial.select(tools,messages)
        assert {t.name for t in selected}=={"computer_python","create_text_artifact",
              "discover_capabilities","mcp_read_private_account"}
        assert trial.nodes[1]["depends_on"]==[0]
        count=len(calls)
        messages.append(ToolMessage(content="PRIVATE OUTPUT",name="computer_python",tool_call_id="one",status="success"))
        restricted=[t for t in tools if t.name!="create_text_artifact"]
        selected=await trial.select(restricted,messages)
        assert "create_text_artifact" not in {t.name for t in selected}
        assert len(calls)==count+1 and calls[-1]["event"]=="transition"
        assert "PRIVATE OUTPUT" not in json.dumps(calls)
        assert "mcp_read_private_account" not in json.dumps(calls)
        await trial.select(restricted,messages)
        assert len(calls)==count+1
        assert trial.snapshot()["objective_verified"] is False
        native=RecursiveCanary(fixture="compound",http=Http(),compiler=Compiler(),arm="native")
        assert await native.select(tools,messages)==tools
        assert native.snapshot()["decision_calls"]==0
    asyncio.run(run())


def test_recursive_canary_direct_selection_is_distinct_from_abstention(monkeypatch):
    import asyncio
    from types import SimpleNamespace
    from agent_platform.decision_routing import RecursiveCanary
    trial=RecursiveCanary(fixture="quoted",http=None,compiler=None,arm="recursive")
    async def decide(*args):
        return {"needs_tools":.01,"needs_decomposition":.02}
    monkeypatch.setattr(trial,"decide",decide)
    tools=[SimpleNamespace(name=n) for n in ("web_search","create_text_artifact","read_file","discover_capabilities")]
    selected=asyncio.run(trial.select(tools,[]))
    assert {t.name for t in selected}=={"read_file","discover_capabilities"}
    assert trial.scope==set() and not trial.snapshot()["native_fallback"]


def test_conversation_payload_contains_only_typed_signals():
    from agent_platform.decision_routing import RecursiveConversation,canary_decision_payload
    trial=RecursiveConversation(objective="Private customer text",semantic_intent={
        "kind":"authoring","methods":["python_execution"],"artifacts":[{"filename":"private.xlsx"}],
        "capability_queries":["private search text"]},contextual=True,attachments=False,http=None,compiler=None)
    body=trial.envelope("primary",["computer_python","create_spreadsheet_artifact"],[],"initial")
    payload=canary_decision_payload(body,model="test")
    assert "Private customer text" not in str(payload)
    assert "private.xlsx" not in str(payload)
    assert "private search text" not in str(payload)
    assert payload["state"]["conversation_signals"]["candidate_hints"]==["computer_python","create_spreadsheet_artifact"]
    for signals in ({**body["signals"],"raw":"private"},
                    {**body["signals"],"hints":["mcp_read_private"]},
                    {**body["signals"],"kind":"arbitrary prompt"}):
        with pytest.raises(ValueError):
            canary_decision_payload({**body,"signals":signals},model="test")


def test_conversation_recursive_preserves_explicit_tools_and_context(monkeypatch):
    import asyncio
    from types import SimpleNamespace
    from agent_platform.decision_routing import RecursiveConversation,CANARY_FAMILIES
    async def run():
        available=[SimpleNamespace(name=n) for n in ("computer_python","generate_image","web_search","web_fetch","discover_capabilities","memory_search")]
        trial=RecursiveConversation(objective="Run Python",semantic_intent={"kind":"lookup","methods":["python_execution"]},
            contextual=False,attachments=False,http=None,compiler=None)
        async def decide(stage,names,observed,event):
            if stage=="primary":
                return {"needs_tools":.9,"needs_decomposition":.1,**{"cap_"+f:.1 for f in CANARY_FAMILIES}}
            return {"t_"+n:.01 for n in names}
        monkeypatch.setattr(trial,"decide",decide)
        assert {t.name for t in await trial.select(available,[])}=={"computer_python","discover_capabilities","memory_search"}
        direct=RecursiveConversation(objective="That one",semantic_intent={"kind":"direct"},
            contextual=True,attachments=False,http=None,compiler=None)
        async def direct_decide(*args):return {"needs_tools":.01,"needs_decomposition":.01}
        monkeypatch.setattr(direct,"decide",direct_decide)
        assert await direct.select(available,[])==available
        assert direct.snapshot()["native_fallback"]
        unknown=RecursiveConversation(objective="What about it?",semantic_intent=None,
            contextual=True,attachments=False,http=None,compiler=None)
        assert await unknown.select(available,[])==available
        assert unknown.calls==0
    asyncio.run(run())
