"""No-network regression contracts for the four incident remediation workstreams."""
from pathlib import Path
import sys
import hashlib
import json
import pytest

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))

def test_retained_source_recovery_preserves_full_text_and_digest():
    from agent_platform.web_research import retained_source_record,merge_source_records
    original={"ok":True,"url":"https://example.org/report","source_sha256":"a"*64,
        "text":"x"*4000,"text_truncated":False}
    newer={**original,"text":"x"*2000,"text_truncated":True}
    assert len(retained_source_record(original)["text"])==4000
    assert merge_source_records(newer,original)["text"]==original["text"]
    other={**original,"source_sha256":"b"*64,"text":"new byte version"}
    assert merge_source_records(other,original)["text"]=="new byte version"

def test_registry_requires_exact_work_identity_and_named_link():
    from agent_platform.web_research import crossref_record,issuer_link_observed,SourceReadUnavailable
    data={"status":"ok","message-type":"work","message":{"DOI":"10.1234/example",
        "publisher":"Example Publisher","resource":{"primary":{"URL":"https://example.org/work"}}}}
    origin,text=crossref_record(json.dumps(data).encode(),"10.1234/example")
    assert issuer_link_observed(origin,"example.org","Example Publisher")
    assert not issuer_link_observed(origin,"example.org","Unrelated Publisher")
    assert "Example Publisher" in text
    with pytest.raises(SourceReadUnavailable):
        crossref_record(json.dumps(data).encode(),"10.1234/different")

def _record(claim,verdict="supported",relationship="supports",**review):
    key=hashlib.sha256(claim.encode()).hexdigest()
    return key,{"source_origin":{"host":"example.org","transport":"public_https"},
        "claim_observations":[{"claim_sha256":key,"claim":claim,"excerpt":claim,
            "relationship":relationship,"review":{"verdict":verdict,"provenance_verdict":"secondary",**review}}]}

def test_disputed_claim_is_never_credited_as_supported():
    from agent_platform.research_claim_review import make_claim_inventory,inventory_disposition_coverage
    claim="The measured value is 12%."
    key,record=_record(claim,"contradicted","contradicts")
    records={"https://example.org/report":record}
    text="The measured value is 12%. This statement is contradicted by the evidence."
    inventory=make_claim_inventory(text,[{"claim_sha256":key,"excerpt":text,"mapping":"disclosed_unresolved"}],True,False,records,False)
    result=inventory_disposition_coverage([inventory],records,False)
    assert result["supported_delivered_groups"]==0
    assert result["disclosed_unresolved_groups"]==1
    assert result["unaccounted_unresolved_groups"]==0
    with pytest.raises(ValueError):
        make_claim_inventory(claim,[{"claim_sha256":key,"excerpt":claim}],True,False,records,False)

def test_conflicting_reviewer_link_invalidates_both_claims():
    from agent_platform.web_research import research_claim_index
    left,a=_record("The measured value is 12%.")
    right,b=_record("The measured value is 13%.",claim_relation="conflicts",related_claim_sha256=left)
    result=research_claim_index({"a":a,"b":b})
    assert result[left]["contradiction"] and result[right]["contradiction"]

def test_correction_preserves_unrelated_native_fields():
    from agent_platform.artifact_corrections import patch_native_spec
    source={"title":"Original title","paragraphs":["Wrong claim","Unchanged paragraph"],
        "quality_requirements":{"min_words":10}}
    result=patch_native_spec(source,[{"kind":"text","expected":"Wrong claim","replacement":"Corrected claim"}])
    assert source["paragraphs"][0]=="Wrong claim"
    assert result["paragraphs"]==["Corrected claim","Unchanged paragraph"]
    assert result["quality_requirements"]==source["quality_requirements"]
    with pytest.raises(ValueError):
        patch_native_spec({"paragraphs":["Wrong claim","Wrong claim"]},[{"kind":"text","expected":"Wrong claim","replacement":"Corrected claim"}])

def test_invocation_counters_are_separate_and_failures_survive_boundary_cap():
    from agent_platform.run_telemetry import RunTelemetry
    telemetry=RunTelemetry()
    one=telemetry.limit_invocation_id("researcher","task:first")
    two=telemetry.limit_invocation_id("researcher","task:second")
    assert one!=two
    telemetry.record_invocation_limit("researcher","model_calls",7,3,invocation_id=one)
    telemetry.record_invocation_limit("researcher","model_calls",7,5,invocation_id=two)
    for _ in range(128):telemetry.record_boundary("research_search","returned")
    telemetry.record_boundary("research_evidence_persist","unconfirmed",error_code="source_evidence_unavailable")
    snap=telemetry.snapshot(status="incomplete",termination_reason="research_evidence_missing")
    assert len(snap["observed_invocation_limits"])==2
    assert any(x.get("reason_code")=="source_evidence_unavailable" for x in snap["tool_failure_details"])
