from agent_platform.personal_execution_strategy import choose

DEFAULT="approved/default"
FAST="approved/fast"
CHEAP="approved/cheap"
QUALITY="approved/quality"


def profile(model,cost,latency,quality=.85,samples=100,tier="default"):
    return dict(model=model,tier=tier,samples=samples,successes=95 if samples==100 else samples,
        quality_lower_bound=quality,cost_per_success=cost,p95_latency_ms=latency)


def test_strategy_requires_comparable_allowlisted_reviewed_data():
    rows=[profile(DEFAULT,.2,200),profile(FAST,.3,80),profile(CHEAP,.1,300),
          profile(QUALITY,.4,400,.90),profile("unapproved",.001,1,.95),
          profile("weak",.001,1,.81),profile("other-tier",.001,1,.90,tier="fast")]
    allowed={DEFAULT,FAST,CHEAP,QUALITY,"weak","other-tier"}
    for strategy,expected in (("economy",CHEAP),("speed",FAST),("quality",QUALITY)):
        decision=choose(DEFAULT,strategy,rows,allowed)
        assert decision["model"]==expected
        assert decision["applied"]==strategy
    assert choose(DEFAULT,"personalized",rows,allowed,preference={"status":"explicit","value":"speed"})["model"]==FAST
    assert choose(DEFAULT,"personalized",rows,allowed,preference={"status":"conflict"})["model"]==DEFAULT
    assert choose(DEFAULT,"speed",rows,allowed,eligible=False)["model"]==DEFAULT
    assert choose(DEFAULT,"economy",rows[1:],allowed)["reason"]=="comparable_reviewed_evidence_unavailable"
    assert choose(DEFAULT,"economy",rows+[rows[0]],allowed)["reason"]=="ambiguous_reviewed_evidence"


def test_weak_or_unknown_quality_never_overrides_default():
    rows=[profile(DEFAULT,.2,200),profile(CHEAP,.01,20,.81),
          profile(FAST,.01,20,.90,samples=10)]
    assert choose(DEFAULT,"economy",rows,{DEFAULT,CHEAP,FAST})["model"]==DEFAULT
    assert choose(DEFAULT,"default",rows,{DEFAULT,CHEAP,FAST})["reason"]=="default"


def test_task_adaptive_routing_uses_matched_tier_and_abstains_on_unclear_requests():
    from agent_platform.personal_execution_strategy import task_tier
    assert task_tier("Create a presentation about the project")== "authoring"
    assert task_tier("Prove the identity")== "reasoning"
    assert task_tier("Convert 2 meters to centimeters")== "fast"
    for text in ("Create a presentation and then deploy it","What should I do?","Analyze `code`","Do not create a presentation"):
        assert task_tier(text)=="default"
    rows=[profile(DEFAULT,.2,200,tier="authoring"),profile(QUALITY,.4,400,.9,tier="authoring"),
          profile(CHEAP,.01,10,.95,tier="default")]
    allowed={DEFAULT,QUALITY,CHEAP}
    assert choose(DEFAULT,"adaptive",rows,allowed,tier="authoring")["model"]==QUALITY
    assert choose(DEFAULT,"adaptive",rows,allowed,tier="authoring",preference={"status":"explicit","value":"economy"})["model"]==DEFAULT
    assert choose(DEFAULT,"adaptive",rows,allowed,tier="reasoning")["model"]==DEFAULT
    assert choose(DEFAULT,"adaptive",rows,allowed)["reason"]=="task_tier_ambiguous"

def test_task_scoped_execution_uses_confirmed_domain_not_global_defaults():
    from agent_platform.personal_execution_strategy import task_scope,resolve_execution_preference
    global_preference={"status":"explicit","value":"economy"}
    quality={"status":"explicit","value":"quality"}
    conflict={"status":"conflict"}
    global_profile={"execution_tradeoff":global_preference}
    scoped={"research":{"execution_tradeoff":quality},"engineering":{"execution_tradeoff":conflict}}
    assert task_scope("Research papers on battery lifetime")=="research"
    assert task_scope("Debug the repository code")=="engineering"
    assert task_scope("Create a report about inventory")==None
    assert task_scope("Research papers then send email")==None
    assert resolve_execution_preference("Research papers on battery lifetime",global_profile,scoped)==quality
    assert resolve_execution_preference("Debug the repository code",global_profile,scoped)==conflict
    assert resolve_execution_preference("Convert 2 meters to centimeters",global_profile,scoped)==global_preference
    rows=[profile(DEFAULT,.2,200,tier="reasoning"),profile(QUALITY,.4,400,.90,tier="reasoning")]
    assert choose(DEFAULT,"adaptive",rows,{DEFAULT,QUALITY},tier="reasoning",preference=conflict)["reason"]=="confirmed_preference_conflict"
    assert choose(DEFAULT,"quality",rows,{DEFAULT,QUALITY},tier="reasoning",preference=conflict)["model"]==QUALITY

def test_clear_research_and_engineering_domains_use_reviewed_reasoning_tier():
    from agent_platform.personal_execution_strategy import task_tier
    assert task_tier("Research papers on battery lifetime")=="reasoning"
    assert task_tier("Fix the repository bug")=="reasoning"
    assert task_tier("Research papers then send email")=="default"
