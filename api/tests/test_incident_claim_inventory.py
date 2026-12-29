"""No-network regression contracts for exact claim inventories and revisions."""
from pathlib import Path
import sys
import hashlib
import pytest

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))

def records():
    claim="The observed value is 12.5%."
    digest=hashlib.sha256(claim.encode()).hexdigest()
    record={"source_origin":{"host":"example.org","transport":"public_https"},
        "claim_observations":[{"claim_sha256":digest,"claim":claim,
        "excerpt":"The observed value is 12.5%.","relationship":"supports",
        "review":{"verdict":"supported","provenance_verdict":"secondary"}}]}
    return claim,digest,{"https://example.org/report":record}

def test_numeric_literals_preserve_percentage_and_sentence_end():
    from agent_platform.web_research import numeric_literal_evidence
    assert numeric_literal_evidence("Value 12.5%.","Value 12.5%.")["all_numeric_literals_observed"]
    assert numeric_literal_evidence("Value 12.","Value 12.")["claim_numeric_literals"]==1
    assert not numeric_literal_evidence("Value 12.5%.","Value 12.5.")["all_numeric_literals_observed"]
    assert not numeric_literal_evidence("Value -3.","Value 3.")["all_numeric_literals_observed"]

def test_inventory_requires_exact_delivered_excerpt_and_review():
    from agent_platform.research_claim_review import make_claim_inventory,validate_claim_inventory
    claim,key,source=records()
    assessment=[{"claim_sha256":key,"excerpt":claim}]
    result=make_claim_inventory(claim,assessment,True,False,source,False)
    assert validate_claim_inventory(result,source,False)
    assert result["semantic_verified"] is False
    with pytest.raises(ValueError):
        make_claim_inventory("The observed value is 13%.",assessment,True,False,source,False)
    with pytest.raises(ValueError):
        make_claim_inventory(claim,assessment,True,False,source,True)
    with pytest.raises(ValueError):
        make_claim_inventory(claim,assessment,False,False,source,False)
    observation=next(iter(source.values()))["claim_observations"][0]
    observation["review"]["verdict"]="contradicted"
    assert not validate_claim_inventory(result,source,False)

def test_zero_claim_inventory_is_explicit_not_truth_certification():
    from agent_platform.research_claim_review import make_claim_inventory,validate_claim_inventory
    result=make_claim_inventory("Illustrative model assumptions only.",[],True,True,{},False)
    assert validate_claim_inventory(result,{},False)
    assert result["semantic_verified"] is False
    with pytest.raises(ValueError):
        make_claim_inventory("Illustrative model assumptions only.",[],True,False,{},False)

def test_observed_limit_names_preserve_checkpoint_identity():
    from agent_platform.observed_limits import ObservedModelCallLimitMiddleware,ObservedToolCallLimitMiddleware
    assert ObservedModelCallLimitMiddleware(None,"supervisor",run_limit=4).name=="ModelCallLimitMiddleware"
    assert ObservedToolCallLimitMiddleware(None,"supervisor",tool_name="task",run_limit=4).name=="ToolCallLimitMiddleware[task]"


def test_final_claim_index_reused_without_relaxing_current_evidence(monkeypatch):
    from agent_platform import research_claim_review as review, web_research
    claim,key,source=records()
    inventory=review.make_claim_inventory(claim,[{"claim_sha256":key,"excerpt":claim}],True,False,source,False)
    expected=review.inventory_disposition_coverage([inventory]*4,source,False)
    coverage=web_research.research_claim_coverage(source,claim)
    original=web_research.research_claim_index
    calls=[]
    def counted(records):
        calls.append(records)
        return original(records)
    monkeypatch.setattr(review,"research_claim_index",counted)
    monkeypatch.setattr(web_research,"research_claim_index",counted)
    assert review.inventory_disposition_coverage([inventory]*4,source,False)==expected
    assert len(calls)==1
    calls.clear()
    index=counted(source)
    assert review.validate_claim_inventory(inventory,source,False,claim_index=index)
    assert web_research.research_claim_coverage(source,claim,claim_index=index)==coverage
    assert review.inventory_disposition_coverage([inventory]*4,source,False,claim_index=index)==expected
    assert len(calls)==1
    # Recompute on the next snapshot; there is no process/user-level cache.
    next(iter(source.values()))["claim_observations"][0]["review"]["verdict"]="contradicted"
    assert not review.validate_claim_inventory(inventory,source,False)
    assert review.inventory_disposition_coverage([inventory],source,False)["supported_delivered_groups"]==0
