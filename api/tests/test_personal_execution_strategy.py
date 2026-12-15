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
