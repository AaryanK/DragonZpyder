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
    rec=asyncio.run(gateway_shadow_decision(http,objective="Hello!"))
    assert rec.route=="direct"
    assert http.calls==[("https://gateway.example/internal/agent/v1/decisions",{"descriptor":"short self-contained conversational request"})]
    assert asyncio.run(gateway_shadow_decision(http,objective="private",durable=True)) is None
    assert len(http.calls)==1


def test_local_decision_model_abstains_on_unknown_input():
    from agent_platform.decision_routing import LocalDecisionModel
    model=LocalDecisionModel().fit([("hello greeting direct conversation","direct")]*20+
        [("generate professional report artifact file","agentic")]*20)
    assert model.predict("unseen vocabulary",eligible_routes=ALLOWED).reason=="decision_unavailable"
    assert model.predict("generate professional report artifact file",eligible_routes=ALLOWED).route=="agentic"
    assert model.predict("hello greeting direct conversation",eligible_routes=frozenset({"agentic"})).route=="agentic"
