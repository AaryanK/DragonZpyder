"""Provider-neutral, exact-attempt effect reconciliation.

An invocation receipt is not proof of the user's business objective. Only
trusted server adapters can register read-only proof resolvers; a model,
remote schema or natural-language tool result cannot grant reconciliation
authority. Unknown effects never authorize another dispatch.
"""
from __future__ import annotations

import hashlib
import json
from contextlib import contextmanager
from contextvars import ContextVar
from dataclasses import dataclass
from typing import Literal
from uuid import UUID,uuid5


def digest(value):
    return hashlib.sha256(json.dumps(value,sort_keys=True,ensure_ascii=True,
        allow_nan=False,separators=(",",":")).encode()).hexdigest()


@dataclass(frozen=True)
class EffectAttempt:
    owner:str
    run_id:UUID
    plan_sha256:str
    step_id:str
    tool:str
    call_id:str
    args:dict

    @property
    def identity(self):
        return digest([self.owner,str(self.run_id),self.plan_sha256,self.step_id,
                       self.tool,self.call_id,self.args])


@dataclass(frozen=True)
class EffectProof:
    attempt_identity:str
    disposition:Literal["returned","verified_applied","verified_not_dispatched","unknown"]
    source:str
    result:dict|None=None

    def validate(self,attempt):
        if (self.attempt_identity!=attempt.identity or not isinstance(self.source,str)
                or not 1<=len(self.source)<=100 or self.disposition not in
                ("returned","verified_applied","verified_not_dispatched","unknown")):
            raise ValueError("Reconciliation proof identity mismatch")
        if self.disposition in ("returned","verified_applied"):
            if type(self.result) is not dict or len(json.dumps(self.result,ensure_ascii=False,
                    allow_nan=False,separators=(",",":")).encode())>64000:
                raise ValueError("Reconciliation result unavailable")
            status=self.result.get("status")
            if (self.result.get("ok") is False or "error" in self.result
                    or status in ("failed","denied","error","unknown","uncertain","outcome_unconfirmed",
                                  "blocked","timeout","unavailable","requires_isolated_computer",
                                  "requires_format_identification","specialized_processing_required")
                    or self.result.get("timed_out") is True
                    or self.result.get("exit_code",0)!=0):
                raise ValueError("Failed receipt is not successful reconciliation")
        elif self.result is not None:
            raise ValueError("Unknown or undispatched proof cannot contain a result")
        return self


class ReconciliationRegistry:
    """Run-local trusted proof adapters, separate from callable mutation tools."""
    def __init__(self):
        self._resolvers={}

    def register(self,tool,resolver):
        if not isinstance(tool,str) or not tool or tool in self._resolvers or not callable(resolver):
            raise ValueError("Invalid reconciliation resolver")
        self._resolvers[tool]=resolver

    async def prove(self,attempt,authorize):
        await authorize()
        resolver=self._resolvers.get(attempt.tool)
        if resolver is None:
            return None
        try:
            proof=await resolver(attempt)
            if proof is None:
                return None
            if not isinstance(proof,EffectProof):
                raise ValueError("Untrusted reconciliation result")
            proof.validate(attempt)
            await authorize()
            return proof
        except Exception:
            return None


_current=ContextVar("dz_effect_attempt",default=None)


@contextmanager
def observe_attempt(checkpoint,step):
    token=_current.set((checkpoint,step) if checkpoint is not None else None)
    try:
        yield
    finally:
        _current.reset(token)


async def record_observation(result,*,source,verified=False):
    """Checkpoint an already-observed trusted adapter return before outer delivery."""
    current=_current.get()
    if current is not None:
        checkpoint,step=current
        attempt=checkpoint.attempt(step)
        proof=EffectProof(attempt.identity,"verified_applied" if verified else "returned",source,result)
        await checkpoint.observe(step,proof.validate(attempt))
    return result


async def _ready_artifact(db,attempt,fid,expected_digest=None):
    from . import artifacts
    row=await db.fetchrow("""SELECT id,sha256 FROM dz_agent_artifacts WHERE owner_id=$1
        AND run_id=$2 AND id=$3 AND direction='generated' AND storage_state='ready'""",
        attempt.owner,attempt.run_id,fid)
    if row is None or expected_digest is not None and row["sha256"]!=expected_digest:
        return None
    info,raw=await artifacts.get(db,owner=attempt.owner,file_id=fid)
    if info["sha256"]!=row["sha256"] or hashlib.sha256(raw).hexdigest()!=row["sha256"]:
        return None
    return info


def native_reconcilers(db,*,workspace=None):
    """Exact native artifact and metered media readback; never re-invoke a provider."""
    registry=ReconciliationRegistry()

    async def text(attempt):
        from . import artifacts
        args=attempt.args
        raw=args["content"].encode("utf-8")
        name=artifacts.filename(args["name"])
        mime=args.get("content_type","text/plain")
        sha=hashlib.sha256(raw).hexdigest()
        fid=uuid5(attempt.run_id,sha+"\x00"+name+"\x00"+mime)
        info=await _ready_artifact(db,attempt,fid,sha)
        if info is not None and info["filename"]==name and info["content_type"]==artifacts.media_type(mime):
            return EffectProof(attempt.identity,"verified_applied","native_artifact_readback",info)

    async def native_document(attempt):
        from . import artifacts
        args=attempt.args
        name=artifacts.filename(args["name"])
        if attempt.tool=="create_spreadsheet_artifact":
            kind="xlsx"
            specification={"rows":args["rows"],"formulas":args.get("formulas") or {},
                "number_formats":args.get("number_formats") or {},"expected_values":args.get("expected_values") or {},
                "sheets":args.get("sheets") or [],"charts":args.get("charts") or []}
        elif attempt.tool=="create_document_from_workspace":
            kind=args["kind"]
            specification=None
            expected_spec_digest=args["specification_sha256"]
            if not isinstance(expected_spec_digest,str) or len(expected_spec_digest)!=64:
                return None
        else:
            kind=args["kind"]
            specification=args["specification"]
        rows=await db.fetch("""SELECT id,sha256,editor_source FROM dz_agent_artifacts
            WHERE owner_id=$1 AND run_id=$2 AND filename=$3 AND direction='generated'
            AND storage_state='ready' AND editor_source IS NOT NULL LIMIT 3""",attempt.owner,attempt.run_id,name)
        matches=[]
        for row in rows:
            source=artifacts.open_editor_source(attempt.owner,row["id"],row["sha256"],row["editor_source"])
            if attempt.tool=="create_document_from_workspace":
                if isinstance(source,dict) and source.get("kind")==kind and digest(source.get("specification"))==expected_spec_digest:
                    matches.append(row)
            elif source=={"kind":kind,"specification":specification}:
                matches.append(row)
        if len(matches)!=1:
            return None
        row=matches[0]
        info=await _ready_artifact(db,attempt,row["id"],row["sha256"])
        if info is None:
            return None
        return EffectProof(attempt.identity,"verified_applied","native_document_source_readback",info)

    async def computer_publish(attempt):
        if workspace is None:
            return None
        import io,zipfile
        from . import artifacts
        from .computer_workspace_recovery import validate_archive
        from .computer_contract import workspace_path as _path
        validate_archive(workspace)
        args=attempt.args
        with zipfile.ZipFile(io.BytesIO(workspace)) as archive:
            raw=archive.read(_path(args["path"]))
        name=artifacts.filename(args["filename"])
        mime=artifacts.media_type(args.get("content_type","application/octet-stream"))
        sha=hashlib.sha256(raw).hexdigest()
        fid=uuid5(attempt.run_id,sha+"\x00"+name+"\x00"+mime)
        info=await _ready_artifact(db,attempt,fid,sha)
        if info is not None and info["filename"]==name and info["content_type"]==mime:
            return EffectProof(attempt.identity,"verified_applied","computer_artifact_readback",info)

    async def media(attempt):
        from .media_policy import configured_operations,bounded_text
        kind="speech" if attempt.tool=="generate_speech" else "image"
        operations=configured_operations()
        if kind not in operations:
            return None
        _,model=operations[kind]
        if kind=="speech":
            body={"input":bounded_text(attempt.args["text"],1200),"response_format":"mp3"}
            if model.startswith("openai/"):body["voice"]="alloy"
            elif model=="hexgrad/kokoro-82m":body["voice"]="af_alloy"
        else:
            body={"prompt":bounded_text(attempt.args["prompt"],1600),"n":1}
        sha=digest({"model":model,**body})
        fid=uuid5(attempt.run_id,kind+":"+sha)
        receipt=await db.fetchrow("""SELECT gateway_request_id,trace_id FROM dz_agent_media_attempts
            WHERE owner_id=$1 AND run_id=$2 AND operation_id=$3 AND kind=$4
            AND request_sha256=$5 AND state='returned'""",attempt.owner,attempt.run_id,fid,kind,sha)
        if receipt is None or not all(isinstance(receipt[k],str) and receipt[k] for k in ("gateway_request_id","trace_id")):
            return None
        info=await _ready_artifact(db,attempt,fid)
        if info is None or not info["content_type"].startswith("audio/" if kind=="speech" else "image/"):
            return None
        result={"artifact":info,"receipt":{"gateway_request_id":receipt["gateway_request_id"],
                    "trace_id":receipt["trace_id"],"model":model},
                "byte_integrity_verified":True,"objective_verified":False}
        return EffectProof(attempt.identity,"verified_applied","metered_media_artifact_readback",result)

    registry.register("create_text_artifact",text)
    registry.register("create_document_artifact",native_document)
    registry.register("create_document_from_workspace",native_document)
    registry.register("create_spreadsheet_artifact",native_document)
    registry.register("computer_publish_file",computer_publish)
    registry.register("generate_image",media)
    registry.register("generate_speech",media)
    return registry
