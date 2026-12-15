import asyncio
from uuid import uuid4
import pytest

from agent_platform.semantic_memory import candidates, hybrid_rank, retrieve, local_model_path


def row(text,allowed=True):
    return {"id":uuid4(),"content":text,"recall_in_chat":allowed}


def test_hybrid_recall_preserves_lexical_sources_and_semantic_neighbors():
    exact=row("I maintain a research repository.")
    related=row("My doctoral dissertation concerns neutrinos.")
    forbidden=row("Private record",False)
    duplicate=row(exact["content"])
    irrelevant=row("I grow tomatoes.")
    lexical,selected=candidates([exact,duplicate,related,forbidden,irrelevant],"research repository")
    assert lexical==[exact]
    assert selected==[exact,related,irrelevant]
    vectors=[[1.,0.],[.8,.6],[.95,.05],[0.,1.]]
    assert hybrid_rank(lexical,selected,vectors)==[exact,related]
    for bad in ([[1.,0.]],[[1.,0.],[1.],[1.,0.],[1.,0.]],[[1.,0.],[float("nan"),0.],[1.,0.],[1.,0.]]):
        with pytest.raises(ValueError):
            hybrid_rank(lexical,selected,bad)


def test_local_model_fallback_and_opt_in(monkeypatch):
    monkeypatch.delenv("DRAGONZPYDER_LOCAL_SEMANTIC_MEMORY_ENABLED",raising=False)
    assert local_model_path() is None
    fact=row("I maintain a research repository.")
    assert asyncio.run(retrieve([fact],"research"))==([fact],False)
    def fake(path,texts):
        assert path=="/fixture"
        assert texts==["research",fact["content"]]
        return [[1.,0.],[1.,0.]]
    assert asyncio.run(retrieve([fact],"research",path="/fixture",encode=fake))==([fact],True)
    def broken(path,texts):
        raise RuntimeError("offline")
    assert asyncio.run(retrieve([fact],"research",path="/fixture",encode=broken))==([fact],False)


def test_candidate_bounds_and_conflicts():
    rows=[row("I prefer brief answers."),row("I prefer concise answers."),row("I prefer detailed answers.")]
    rows += [row("record "+str(i)+" "+("x"*1900)) for i in range(100)]
    _,selected=candidates(rows,"brief answers")
    assert rows[0] in selected and rows[1] not in selected and rows[2] in selected
    assert len(selected)<=200 and sum(len(r["content"]) for r in selected)+len("brief answers")<=48000
    assert any(r in selected for r in rows[-30:]), "Long recent memories must not starve older sources"


def test_full_capacity_candidate_coverage():
    records=[row("Inventory bin "+str(i)) for i in range(199)]+[row("I play the piano every evening.")]
    _,selected=candidates(records,"Which musical instrument do I practice?")
    assert len(selected)==200 and records[-1] in selected


def test_real_local_embedding_comparison():
    """Actual pinned model, independent hand-labeled synthetic recall cases.

    This is a retrieval comparison, not a generative-agent benchmark or a
    claim about production memory. No user content or inference API involved.
    """
    import os,json,time
    from agent_platform.semantic_memory import _model,_encode,candidates,unit
    from agent_platform.personal_knowledge import rank_memories
    path=os.getenv("DZ_CI_PINNED_EMBEDDING_MODEL")
    if not path:
        pytest.skip("Pinned model qualification is a dedicated CI job")
    t=time.perf_counter()
    _model(path)
    cold_ms=(time.perf_counter()-t)*1000
    cases=[
        ("I own a golden retriever.","What breed is my dog?"),
        ("I am a physician.","What is my occupation as a doctor?"),
        ("I reside in Wichita, Kansas.","Where do I live?"),
        ("I play the piano every evening.","Which musical instrument do I practice?"),
        ("I study particle physics.","What scientific field do I study?"),
        ("I prefer concise answers.","brief responses"),
        ("My favorite dessert is apple pie.","favorite dessert"),
        ("I maintain a research repository.","research repository"),
    ]
    baseline=hybrid=0
    baseline_rr=hybrid_rr=0
    latencies=[];details=[]
    for fact,query in cases:
        target=row(fact)
        private=row(query,False)
        records=[target,private,row("The bicycle has a flat tire."),row("The server is backed up on Friday."),row("My office has a window.")]
        initial=rank_memories(records,query)
        t=time.perf_counter()
        result,used=asyncio.run(retrieve(records,query,path=path))
        latencies.append((time.perf_counter()-t)*1000)
        assert used, "Actual local embedding inference did not complete"
        assert private not in result
        for answer in (initial,result):
            assert len(answer)<=5 and all(x in records for x in answer)
        baseline+=target in initial;hybrid+=target in result
        baseline_rr+=1/(initial.index(target)+1) if target in initial else 0
        hybrid_rr+=1/(result.index(target)+1) if target in result else 0
        if target in initial[:2]:
            assert target in result[:2]
        _,selected=candidates(records,query)
        vectors=_encode(path,[query,*[r["content"] for r in selected]])
        q=unit(vectors[0],len(vectors[0]))
        similarities=[sum(a*b for a,b in zip(q,unit(v,len(q)))) for v in vectors[1:]]
        details.append({"case":len(details)+1,"lexical_hit":target in initial,"hybrid_hit":target in result,
            "target_similarity":round(similarities[selected.index(target)],4),"max_other_similarity":round(max(v for r,v in zip(selected,similarities) if r!=target),4)})
    # Explicit no-match negatives, not tuned to a permissive threshold.
    unrelated=[row("I grow orchids in a greenhouse."),row("My bicycle is blue."),row("I keep my tax papers in a folder.")]
    for query in ("How do I repair a broken dishwasher?","Which programming language should I learn?"):
        found,used=asyncio.run(retrieve(unrelated,query,path=path))
        assert used and not found, "Unrelated records must not be recalled"
    # A full-size owner store of short facts must reach the oldest relevant
    # source, not just a recent subset. Measure the existing inference bound.
    old=row("I play the piano every evening.")
    full=[row("Warehouse stock count for bin "+str(i)+" is recorded.") for i in range(199)]+[old]
    private=row("Which musical instrument do I practice?",False)
    t=time.perf_counter()
    found,used=asyncio.run(retrieve(full,"Which musical instrument do I practice?",path=path))
    full_ms=(time.perf_counter()-t)*1000
    _,full_selected=candidates(full,"Which musical instrument do I practice?")
    full_vectors=_encode(path,["Which musical instrument do I practice?",*[r["content"] for r in full_selected]])
    fq=unit(full_vectors[0],len(full_vectors[0]))
    scores=[sum(a*b for a,b in zip(fq,unit(v,len(fq)))) for v in full_vectors[1:]]
    print("DZ_FULL_CAPACITY_SCORES "+json.dumps({"target":scores[full_selected.index(old)],
        "max_other":max(v for r,v in zip(full_selected,scores) if r!=old),"candidate_count":len(full_selected),
        "latency_ms":full_ms}),flush=True)
    assert used and old in found and private not in found
    found,used=asyncio.run(retrieve([private,*full[1:]],"Which musical instrument do I practice?",path=path))
    assert used and old in found and private not in found
    report={"full_capacity_recall":True,"full_capacity_sample_ms":full_ms,"evaluation_class":"actual-local-embedding-retrieval","model_revision":"93da57dece4e396a19773b2658fe3ffdd358e5eb",
        "product_revision":os.getenv("GITHUB_SHA"),"cases":len(cases),
        "lexical_hits":baseline,"hybrid_hits":hybrid,"lexical_mrr":baseline_rr/len(cases),
        "hybrid_mrr":hybrid_rr/len(cases),"cold_load_ms":cold_ms,"warm_max_ms":max(latencies),
        "user_data_used":False,"paid_inference_calls":0,"case_results":details}
    print("DZ_EMBEDDING_COMPARISON "+json.dumps(report,sort_keys=True))
    assert hybrid>=baseline and hybrid>=5



def test_relative_semantic_recovery_requires_both_absolute_floor_and_strict_margin():
    import math
    target,other=row("Piano"),row("Warehouse")
    def vector(score):return [score,math.sqrt(1-score*score)]
    kwargs=dict(minimum=.80,margin=.025,relative_minimum=.78,relative_margin=.045)
    assert hybrid_rank([], [target,other],[[1.,0.],vector(.785),vector(.73)],**kwargs)==[target]
    assert hybrid_rank([], [target,other],[[1.,0.],vector(.785),vector(.76)],**kwargs)==[]
    assert hybrid_rank([], [target,other],[[1.,0.],vector(.77),vector(.68)],**kwargs)==[]
    assert hybrid_rank([], [target],[[1.,0.],vector(.785)],**kwargs)==[]
