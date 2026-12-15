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
    assert len(selected)<=64 and sum(len(r["content"]) for r in selected)+len("brief answers")<=48000
