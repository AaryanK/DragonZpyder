"""Optional local-only semantic retrieval over existing consented memory records.

The worker is bounded to one outstanding inference per process. No remote model
download, vector database, stored embeddings, learned grants or new memory writes.
"""
from __future__ import annotations

import asyncio
from concurrent.futures import ThreadPoolExecutor
from functools import lru_cache
import math
import os
from pathlib import Path
from threading import Lock

from .personal_knowledge import preference_statement, rank_memories

MAX_CANDIDATES=200  # Cover the full native memory store when the character budget permits.
MAX_CHARS=48000
MAX_DIMS=4096
MIN_SIMILARITY=0.60
# Retrieval-trained E5 uses query/passage prefixes and a different cosine scale.
# Its profile is explicit; unknown profiles never silently change scoring.
E5_MIN_SIMILARITY=0.80
E5_MIN_MARGIN=0.025
# A uniquely strong relative neighbor may be useful even when its absolute
# cosine is just below the main threshold. Admit at most that single source
# and only with a stricter margin; the actual model negative gate remains.
E5_RELATIVE_MIN_SIMILARITY=0.78
E5_RELATIVE_MIN_MARGIN=0.045
_SLOT=Lock()
_EXECUTOR=ThreadPoolExecutor(max_workers=1,thread_name_prefix="personal-semantic")


def group_key(row):
    statement=preference_statement(row["content"])
    return ("preference",*statement) if statement else ("text",row["content"])


def candidates(records,query):
    """Prefer exact relevance, then recent distinct, recall-enabled source groups."""
    eligible=[r for r in records[:200] if r.get("recall_in_chat") is True and
              isinstance(r.get("content"),str) and 1<=len(r["content"])<=2000]
    lexical=rank_memories(eligible,query)
    selected=[];seen=set();chars=len(query)
    # Once direct lexical evidence is retained, sample across the full age
    # range instead of exhausting the budget on the newest long records.
    # Input order is canonical newest-first. Round-robin across four strata.
    strata=[eligible[i*len(eligible)//4:(i+1)*len(eligible)//4] for i in range(4)]
    spread=[part[i] for i in range(max(map(len,strata),default=0)) for part in strata if i<len(part)]
    for row in [*lexical,*spread]:
        key=group_key(row)
        if key in seen or chars+len(row["content"])>MAX_CHARS:
            continue
        selected.append(row);seen.add(key);chars+=len(row["content"])
        if len(selected)>=MAX_CANDIDATES:
            break
    return lexical,selected


def unit(vector,dimension):
    if not isinstance(vector,(tuple,list)) or len(vector)!=dimension:
        raise ValueError("Invalid embedding dimensions")
    if any(type(x) not in (int,float) or not math.isfinite(x) or abs(x)>1e6 for x in vector):
        raise ValueError("Invalid embedding coordinates")
    norm=math.sqrt(sum(x*x for x in vector))
    if norm<=1e-12:
        raise ValueError("Empty embedding")
    return [x/norm for x in vector]


def hybrid_rank(lexical,selected,vectors,minimum=MIN_SIMILARITY,margin=0,*,relative_minimum=None,relative_margin=None):
    """Keep strongest lexical sources, fill from semantic neighbors, never merge facts."""
    if len(selected)>MAX_CANDIDATES or len(vectors)!=len(selected)+1:
        raise ValueError("Embedding result count mismatch")
    if not isinstance(vectors[0],(list,tuple)) or not 1<=len(vectors[0])<=MAX_DIMS:
        raise ValueError("Invalid embedding dimensions")
    dimension=len(vectors[0]);q=unit(vectors[0],dimension)
    scored=[]
    for i,(row,vector) in enumerate(zip(selected,vectors[1:])):
        if row.get("recall_in_chat") is not True:
            continue
        value=sum(a*b for a,b in zip(q,unit(vector,dimension)))
        scored.append((-value,i,row))
    ranked=sorted(scored,key=lambda item:item[:2])
    semantic=[r for v,_,r in ranked if -v>=minimum]
    if margin and not lexical and len(ranked)>1 and ranked[1][0]-ranked[0][0]<margin:
        # A weakly distinguished best neighbor is not reliable personal context.
        semantic=[]
    if (not semantic and not lexical and len(ranked)>1
            and relative_minimum is not None and relative_margin is not None
            and -ranked[0][0]>=relative_minimum
            and ranked[1][0]-ranked[0][0]>=relative_margin):
        semantic=[ranked[0][2]]
    result=[];seen=set()
    for row in [*lexical[:2],*semantic,*lexical[2:]]:
        if row.get("recall_in_chat") is not True:
            continue
        key=group_key(row)
        if key in seen:
            continue
        seen.add(key);result.append(row)
        if len(result)>=5:
            break
    return result


def local_model_path():
    if os.getenv("DRAGONZPYDER_LOCAL_SEMANTIC_MEMORY_ENABLED")!="1":
        return None
    path=Path(os.getenv("DRAGONZPYDER_LOCAL_SEMANTIC_MEMORY_MODEL",""))
    if not path.is_absolute() or not path.is_dir():
        return None
    return str(path.resolve())


@lru_cache(maxsize=1)
def _model(path):
    from sentence_transformers import SentenceTransformer
    model=SentenceTransformer(path,device="cpu",local_files_only=True,trust_remote_code=False,
        model_kwargs={"use_safetensors":True})
    model.max_seq_length=min(model.max_seq_length or 256,256)
    return model


def embedding_profile():
    profile=os.getenv("DRAGONZPYDER_LOCAL_SEMANTIC_MEMORY_PROFILE","sentence-similarity")
    if profile not in ("sentence-similarity","e5-retrieval"):
        raise ValueError("Unreviewed local embedding profile")
    return profile


def _encode(path,texts):
    if embedding_profile()=="e5-retrieval":
        texts=["query: "+texts[0],*["passage: "+text for text in texts[1:]]]
    return _model(path).encode(texts,batch_size=8,show_progress_bar=False,
        convert_to_numpy=True,normalize_embeddings=True).tolist()


async def retrieve(records,query,*,encode=None,path=None):
    """Fall back safely if optional local model, capacity, deadline or output fails.

    The slot remains held until the worker actually exits, even if the request
    times out or is cancelled. Nothing is persisted or sent to a provider.
    """
    lexical,selected=candidates(records,query)
    model_path=path if path is not None else local_model_path()
    if not model_path or not selected or not _SLOT.acquire(blocking=False):
        return lexical,False
    try:
        job=_EXECUTOR.submit(encode or _encode,model_path,[query,*[r["content"] for r in selected]])
    except BaseException:
        _SLOT.release()
        raise
    job.add_done_callback(lambda _: _SLOT.release())
    try:
        vectors=await asyncio.wait_for(asyncio.wrap_future(job),timeout=5)
        profile=embedding_profile() if encode is None else "sentence-similarity"
        return hybrid_rank(lexical,selected,vectors,minimum=E5_MIN_SIMILARITY if profile=="e5-retrieval" else MIN_SIMILARITY,
            margin=E5_MIN_MARGIN if profile=="e5-retrieval" else 0,
            relative_minimum=E5_RELATIVE_MIN_SIMILARITY if profile=="e5-retrieval" else None,
            relative_margin=E5_RELATIVE_MIN_MARGIN if profile=="e5-retrieval" else None),True
    except asyncio.CancelledError:
        raise
    except Exception:
        return lexical,False
