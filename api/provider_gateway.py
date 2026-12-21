"""Scoped OpenRouter transport for DragonZpyder first-party applications.

The gateway owns OpenRouter credentials. Image-generation requests use a
separate, capped test key and fail closed when it is absent; no images ever
fall back to the ordinary inference key. AI Mesh retains its session, model,
confirmation and daily-limit checks. The gateway enforces an operation
allowlist, caller identity, bounds, tracing and usage accounting.
"""
from __future__ import annotations

import hashlib
import asyncio
import base64
import json
import logging
import os
import re
import time
from uuid import uuid4

import httpx
import anyio
from fastapi import Request
from fastapi.responses import JSONResponse, Response, StreamingResponse
from opentelemetry import trace
from opentelemetry.propagate import extract
from opentelemetry.trace import Status, StatusCode

from usage_ledger import ledger, token_usage

log = logging.getLogger(__name__)
OPENROUTER = "https://openrouter.ai/api/v1"
FISH_FREE_TTS_URL = "https://api.fish.audio/v1/tts"
FISH_FREE_TTS_MODEL = "s3-pro-free"
FISH_OPENROUTER_TTS_MODEL = "fish-audio/s3-pro"
PAID_PATHS = {"/chat/completions", "/images", "/audio/transcriptions", "/audio/speech", "/videos"}
CATALOG_PATHS = {"/models", "/images/models", "/videos/models"}
VIDEO_PATH = re.compile(r"^/videos/[-\w]{1,150}(?:/content)?$")
MAX_PAYLOAD = 12 * 1024 * 1024
MAX_RESULT = 16 * 1024 * 1024


def error_response(code, message):
    return JSONResponse({"error": {"message": message, "code": code}}, status_code=code)


def _provider_key(path):
    # Image models and generation MUST use the capped test key, never the
    # unrestricted key shared by other apps. Fail closed while unconfigured.
    if path in ("/images/models", "/images"):
        return os.getenv("DRAGONZPYDER_IMAGE_OPENROUTER_API_KEY", "")
    return os.getenv("OPENROUTER_API_KEY", "")


def _operation(method: str, path: str) -> str | None:
    if method == "GET" and (path in CATALOG_PATHS or VIDEO_PATH.fullmatch(path)):
        return "lookup"
    if method == "POST" and path in PAID_PATHS:
        return "generation"
    return None


def _json_payload(raw: bytes, path: str):
    try:
        body = json.loads(raw)
    except (ValueError, UnicodeDecodeError):
        raise ValueError("JSON request required")
    if not isinstance(body, dict):
        raise ValueError("Request body must be a JSON object")
    model = body.get("model")
    if not isinstance(model, str) or not re.fullmatch(r"[a-zA-Z0-9_.:/-]{3,120}", model):
        raise ValueError("Missing or invalid model")
    if path == "/chat/completions":
        messages = body.get("messages")
        if not isinstance(messages, list) or not 1 <= len(messages) <= 30:
            raise ValueError("Invalid conversation")
        if any(not isinstance(m, dict) or m.get("role") not in
               ("system", "developer", "user", "assistant", "tool") for m in messages):
            raise ValueError("Invalid message role")
        limit = body.get("max_tokens", 1024)
        if type(limit) is not int or not 1 <= limit <= 4096:
            raise ValueError("Invalid output token limit")
        if body.get("tools") or body.get("tool_choice"):
            raise ValueError("Tool calling is unavailable in AI Mesh")
        if body.get("stream") is True:
            # Ask OpenRouter for the final usage frame while streaming.
            body["stream_options"] = {"include_usage": True}
        elif body.get("stream") not in (False, None):
            raise ValueError("Invalid streaming option")
    else:
        if body.get("stream"):
            raise ValueError("Streaming is supported for chat completions only")
    if path == "/images":
        prompt = body.get("prompt")
        if not isinstance(prompt, str) or not 1 <= len(prompt.strip()) <= 1600:
            raise ValueError("Invalid image prompt")
        # Enforce the one-image smoke-test contract at the central gateway too.
        if type(body.get("n", 1)) is not int or body.get("n", 1) != 1:
            raise ValueError("Only one image per request is permitted")
        body["n"] = 1
    return body


def _metadata(response, binary: bool = False):
    if binary:
        return {"media_bytes": len(response.content),
                "media_sha256": hashlib.sha256(response.content).hexdigest(),
                "content_type": response.headers.get("content-type", "application/octet-stream")}
    try:
        result = response.json()
        return result if isinstance(result, dict) else {"result_type": "non_object"}
    except ValueError:
        return {"unparseable_response": True, "media_sha256": hashlib.sha256(response.content).hexdigest()}


def _start_span(request, app_id, path, request_id, model):
    tracer = trace.get_tracer("dragonzpyder.provider.gateway", "1.0")
    span = tracer.start_span("openrouter." + path.strip("/").replace("/", "."),
                             context=extract(dict(request.headers)))
    span.set_attribute("gen_ai.system", "openrouter")
    span.set_attribute("gen_ai.operation.name", path.strip("/"))
    span.set_attribute("gen_ai.request.model", model)
    span.set_attribute("dragonzpyder.app_id", app_id)
    span.set_attribute("dragonzpyder.request_id", request_id)
    context = span.get_span_context()
    trace_id = f"{context.trace_id:032x}" if context.is_valid else request_id.replace("-", "")
    return span, trace_id


def _finish_span(span, result, code, duration_ms):
    span.set_attribute("http.response.status_code", code)
    span.set_attribute("dragonzpyder.latency_ms", duration_ms)
    if code >= 400:
        span.set_status(Status(StatusCode.ERROR))
    if isinstance(result, dict):
        model = result.get("model")
        if isinstance(model, str):
            span.set_attribute("gen_ai.response.model", model)
        usage = token_usage(result)
        for field in ("cache_read_tokens","reasoning_tokens","provider_cost_usd"):
            if usage[field] is not None:
                span.set_attribute("dragonzpyder."+field,str(usage[field]) if field=="provider_cost_usd" else usage[field])
        for key, attr in (("input_tokens", "gen_ai.usage.input_tokens"),
                          ("output_tokens", "gen_ai.usage.output_tokens"),
                          ("total_tokens", "dragonzpyder.usage.total_tokens")):
            if usage[key] is not None:
                span.set_attribute(attr, usage[key])
    span.end()


async def provider_request(request: Request, path: str, *, app_id: str, runtime, agent_media: bool = False, voice_payload: dict | None = None, voice_origin: tuple | None = None, voice_provider: str | None = None):
    """Called only after the central gateway validates the app-specific key."""
    op = _operation(request.method, path)
    if op is None:
        return error_response(404, "Unsupported provider route")
    voice_audio = voice_payload is not None
    if voice_audio:
        if app_id!="agent-voice" or request.method!="POST" or path not in {"/audio/transcriptions","/audio/speech"}:
            return error_response(403,"Voice operation not approved")
    elif agent_media:
        if (app_id!="agent-media" or request.method!="POST" or path not in
                {"/chat/completions","/images","/audio/transcriptions","/audio/speech"}):
            return error_response(403,"Agent media operation not approved")
    elif not (app_id == "ai-mesh" or (app_id in {"chat-lab", "operly"} and path == "/chat/completions" and request.method == "POST")):
        return error_response(403, "This provider operation is not enabled for the application")
    # The /models endpoint defaults to text output. Audio model discovery
    # requires explicit, tightly allowlisted output-modality filters.
    model_filter = None
    if path == "/models":
        filters = list(request.query_params.multi_items())
        if filters:
            if len(filters) != 1 or filters[0][0] != "output_modalities" or filters[0][1] not in {
                "text", "speech", "transcription"
            }:
                return error_response(400, "Unsupported model catalogue filter")
            model_filter = filters[0][1]
    if voice_provider is not None:
        from agent_platform.fish_voice_policy import buffered_allowed
        if not (voice_audio and path=="/audio/speech" and voice_provider=="openrouter" and buffered_allowed()):
            return error_response(403,"Alternate voice provider not approved")
    fish_openrouter = (
        voice_provider is None and voice_audio and path == "/audio/speech"
        and voice_origin is not None
        and os.getenv("RAILWAY_ENVIRONMENT_NAME") == "production"
        and os.getenv("DRAGONZPYDER_OPENROUTER_FISH_TTS") == "1"
    )
    fish_evaluation = (not fish_openrouter and voice_provider is None and voice_audio
                       and path == "/audio/speech" and os.getenv("DRAGONZPYDER_FISH_FREE_TTS_EVALUATION") == "1")
    fish_reference = None
    fish_stream = fish_evaluation and request.headers.get('x-dz-voice-stream') == 'pcm-v1'
    if voice_audio:
        from agent_platform.openrouter_voice import provider_key as voice_key, speech_budget_ready
        provider_key=voice_key()
        if not await speech_budget_ready(request.app.state.http):
            return error_response(503,"Voice admission or accounting unavailable")
        if fish_evaluation:
            # The provider explicitly limits the free model to development use.
            # Do not route production or staging requests, even with credentials.
            provider_key=os.getenv("DRAGONZPYDER_FISH_FREE_TTS_API_KEY","")
            fish_reference=os.getenv("DRAGONZPYDER_FISH_FREE_TTS_REFERENCE_ID","")
            if (os.getenv("RAILWAY_ENVIRONMENT_NAME") not in ("development","test")
                or len(provider_key)<20 or not re.fullmatch(r"[A-Za-z0-9_-]{1,128}",fish_reference)):
                return error_response(503,"Free speech evaluation is not configured")
            from decimal import Decimal
            from agent_platform.fish_key_budget import verify_fish_budget
            # Reserve for the worst-case paid equivalent, even though we request
            # the free model. A typo or provider fallback must not open unbounded spend.
            if not await verify_fish_budget(request.app.state.http,provider_key,"tts:write",Decimal("0.06")):
                return error_response(503,"Fish speech key or budget unavailable")
    elif agent_media:
        from agent_platform.media_policy import media_provider_key,configured_operations,media_key_ceiling
        from agent_platform.inference_telemetry import read_correlation,span_correlation
        kind={"/images":"image","/audio/speech":"speech","/audio/transcriptions":"transcribe","/chat/completions":"vision"}[path]
        admission_started=time.monotonic()
        async def reject_media(reason):
            operation="transcription" if kind=="transcribe" else kind
            correlation=read_correlation(request.headers,trusted=True,operation=operation)
            model=configured_operations().get(kind,("","unconfigured"))[1]
            rid=str(uuid4())
            span,tid=_start_span(request,app_id,path,rid,model)
            span_correlation(span,correlation)
            span.set_attribute("dragonzpyder.failure_code",reason)
            elapsed=int((time.monotonic()-admission_started)*1000)
            _finish_span(span,None,503,elapsed)
            try:
                await ledger.record(request_id=rid,app_id=app_id,trace_id=tid,requested_model=model,
                    served_model=None,generation_id=None,status="rejected",duration_ms=elapsed,
                    response=None,request_payload=None,failure_code=reason,**correlation)
            except Exception:
                pass
            return JSONResponse({"error":{"message":"Agent media admission denied before provider generation","code":reason}},status_code=503,headers={"x-dragonzpyder-media-dispatched":"false"})
        provider_key,shared_audio=media_provider_key(kind)
        if not ledger.available or len(provider_key)<20:
            return await reject_media("media_credential_or_ledger_unavailable")
        if shared_audio:
            from agent_platform.openrouter_voice import speech_budget_ready
            if not await speech_budget_ready(request.app.state.http):
                return await reject_media("production_audio_admission_unavailable")
        else:
            from agent_platform.key_budget import verify_key_budget
            cap=await verify_key_budget(request.app.state.http,provider_key,max_total=media_key_ceiling(kind))
            if cap.get("approved") is not True:
                return await reject_media(cap.get("reason") if cap.get("reason") in {"key_has_no_verified_hard_cap","key_hard_cap_exceeds_approved_total","resettable_key_cap_not_permitted","invalid_remaining_budget","key_budget_exhausted","provider_budget_lookup_failed","provider_key_unavailable","invalid_provider_budget_response","provider_key_rejected","provider_budget_rate_limited","provider_budget_http_rejected"} else "media_budget_unavailable")
    else:
        provider_key=_provider_key(path)
    if not provider_key:
        return error_response(503, "Image test provider is not configured" if
                              path in ("/images", "/images/models") else
                              "Inference provider is not configured")
    if op == "generation" and ledger.required and not ledger.available:
        return error_response(503, "Usage accounting unavailable")
    if not await runtime.enter():
        return error_response(503, "Inference capacity reached")
    release = True
    request_id = str(uuid4())
    started = time.monotonic()
    try:
        payload = None
        is_stream = False
        if op == "generation":
            if not ((voice_audio or agent_media) and os.getenv("RAILWAY_ENVIRONMENT_NAME") == "production") and not await runtime.charge():
                return error_response(429, "Inference rate limit reached")
            if request.headers.get("content-type", "").split(";", 1)[0].lower().strip() != "application/json":
                return error_response(415, "JSON request required")
            raw = json.dumps(voice_payload).encode() if voice_audio else await request.body()
            if len(raw) > MAX_PAYLOAD:
                return error_response(413, "Request too large")
            try:
                payload = _json_payload(raw, path)
                if voice_audio:
                    from agent_platform.openrouter_voice import validate_voice_payload
                    validate_voice_payload(path,payload)
                elif agent_media:
                    from agent_platform.media_policy import validate_media_payload
                    validate_media_payload(path,payload)
            except (ValueError,TypeError,KeyError,AttributeError,IndexError) as exc:
                return error_response(400,"Invalid agent media request" if agent_media else str(exc))
            if voice_audio:
                from agent_platform.openrouter_voice import admit_production_speech
                if not await admit_production_speech():
                    return error_response(429,"Shared speech admission unavailable or exhausted")
            if fish_openrouter:
                # Translate validated canonical speech to Fish's OpenRouter
                # contract and let the provider choose its default voice.
                payload = {
                    "model": FISH_OPENROUTER_TTS_MODEL,
                    "input": payload["input"],
                    "response_format": "mp3",
                    "provider": {"only": ["fish-audio"], "allow_fallbacks": False},
                }
            is_stream = payload.get("stream") is True
        model = "fish-audio/"+FISH_FREE_TTS_MODEL if fish_evaluation else str((payload or {}).get("model") or "catalog")
        span, trace_id = _start_span(request, app_id, path, request_id, model)
        if fish_evaluation:
            span.set_attribute("gen_ai.system","fish-audio")
        from agent_platform.inference_telemetry import read_correlation,span_correlation
        operation={"/images":"image","/audio/speech":"speech","/audio/transcriptions":"transcription","/chat/completions":"vision"}.get(path)
        correlation=read_correlation(request.headers,trusted=agent_media,operation=operation)
        if voice_audio and voice_origin is not None:
            # Server-derived from authenticated voice event, never browser headers.
            from agent_platform.inference_telemetry import origin_headers
            owner, voice_request_id=voice_origin
            headers={k.lower():v for k,v in origin_headers(owner,voice_request_id,role="media").items()}
            correlation=read_correlation(headers,trusted=True,operation=operation)
        span_correlation(span,correlation)
        headers = {"authorization": "Bearer " + provider_key,
                   "HTTP-Referer": "https://dragonzpyder.xyz",
                   "X-Title": "DragonZpyder Gateway",
                   "X-DragonZpyder-Request-Id": request_id}
        if payload is not None:
            headers["content-type"] = "application/json"
        query = ({"index": "0"} if path.endswith("/content") else
                 {"output_modalities": model_filter} if model_filter else None)
        if fish_stream:
            # Stream only canonical committed answer text with the exact free
            # developer model. A terminal event follows persistent accounting.
            if voice_origin is None:
                _finish_span(span,None,403,int((time.monotonic()-started)*1000))
                return error_response(403,"Voice stream origin required")
            try:
                outgoing=request.app.state.http.build_request(
                    "POST",FISH_FREE_TTS_URL,
                    headers={"authorization":"Bearer "+provider_key,"content-type":"application/json","model":FISH_FREE_TTS_MODEL},
                    json={"text":payload["input"],"reference_id":fish_reference,"format":"pcm","sample_rate":24000,"latency":"balanced"},
                    timeout=25)
                upstream=await request.app.state.http.send(outgoing,stream=True,follow_redirects=False)
            except httpx.HTTPError:
                _finish_span(span,None,502,int((time.monotonic()-started)*1000))
                return error_response(502,"Speech stream unavailable")
            release=False
            async def fish_relay():
                total=0;digest=hashlib.sha256();pending=b"";failure="stream_interrupted";recorded=False
                def event(value):
                    return ("data: "+json.dumps(value,separators=(",",":"))+"\n\n").encode()
                try:
                    media=upstream.headers.get("content-type","").split(";",1)[0].strip().lower()
                    if upstream.status_code!=200 or media not in {"audio/pcm","audio/raw","application/octet-stream","audio/x-pcm"}:
                        failure="provider_rejected" if upstream.status_code!=200 else "invalid_audio_type"
                    else:
                        async with asyncio.timeout(60):
                            async for block in upstream.aiter_bytes(chunk_size=4800):
                                if not block:continue
                                total+=len(block)
                                if total>5*1024*1024:
                                    failure="audio_bound_exceeded";break
                                digest.update(block)
                                data=pending+block
                                size=len(data)-(len(data)%2)
                                pending=data[size:]
                                if size:
                                    yield event({"type":"pcm","data":base64.b64encode(data[:size]).decode("ascii")})
                            else:
                                failure=None if total>=16 and not pending else "invalid_pcm_length"
                except (httpx.HTTPError,TimeoutError,OSError):
                    failure="stream_interrupted"
                finally:
                    # Cancellation still closes upstream and releases capacity.
                    # Never mark the stream complete on cancellation or a failed ledger write.
                    # Starlette cancels the streaming task on client disconnect;
                    # shield only bounded cleanup, never continued synthesis.
                    with anyio.CancelScope(shield=True):
                        elapsed=int((time.monotonic()-started)*1000)
                        report={"provider":"fish-audio","media_bytes":total,"media_sha256":digest.hexdigest(),"content_type":"audio/pcm"}
                        try:
                            with anyio.move_on_after(3):
                                await upstream.aclose()
                            with anyio.move_on_after(5):
                                recorded=await ledger.record(request_id=request_id,app_id=app_id,trace_id=trace_id,
                                    requested_model=model,served_model=model,generation_id=None,status="error" if failure else "ok",
                                    duration_ms=elapsed,response=report,request_payload={"model":model,"operation":path},
                                    failure_code=failure,**correlation)
                        except Exception:
                            recorded=False
                        finally:
                            _finish_span(span,report,200 if recorded and not failure else 502,elapsed)
                            with anyio.move_on_after(3):
                                await runtime.leave()
                yield event({"type":"done"} if recorded and not failure else {"type":"error","code":failure or "accounting_unavailable"})
            return StreamingResponse(fish_relay(),media_type="text/event-stream",
                headers={"cache-control":"no-store, no-transform","x-accel-buffering":"no","x-dz-voice-stream":"pcm-v1"})
        if is_stream:
            try:
                upstream = await request.app.state.http.send(
                    request.app.state.http.build_request(
                        "POST", OPENROUTER + path,
                        json=payload, headers=headers, timeout=120),
                    stream=True)
            except httpx.HTTPError:
                _finish_span(span, None, 502, int((time.monotonic()-started)*1000))
                return error_response(502, "Model streaming unavailable")
            if upstream.status_code != 200:
                code = 429 if upstream.status_code == 429 else 502
                await upstream.aclose()
                _finish_span(span, None, code, int((time.monotonic()-started)*1000))
                return error_response(code, "Model provider rejected the request")
            release = False
            async def relay():
                buffer = b""
                usage = None
                chunks = []
                content_bytes = 0
                generation_id = None
                served_model = None
                completed = False
                failed = None
                try:
                    # MockTransport and some middleware pre-consume responses;
                    # ordinary OpenRouter SSE remains a true byte stream.
                    async def source_blocks():
                        if upstream.is_stream_consumed:
                            yield upstream.content
                        else:
                            async for piece in upstream.aiter_raw():
                                yield piece
                    async for block in source_blocks():
                        buffer += block
                        while b"\n" in buffer:
                            line, buffer = buffer.split(b"\n", 1)
                            if line.startswith(b"data:"):
                                value = line[5:].strip()
                                if value == b"[DONE]":
                                    completed = True
                                else:
                                    try:
                                        event = json.loads(value)
                                    except (ValueError, UnicodeDecodeError):
                                        event = None
                                    if isinstance(event, dict):
                                        if isinstance(event.get("usage"), dict):
                                            usage = event["usage"]
                                        if event.get("error"):
                                            failed = "stream_error"
                                        if isinstance(event.get("id"), str):
                                            generation_id = event["id"]
                                        if isinstance(event.get("model"), str):
                                            served_model = event["model"]
                                        delta = ((event.get("choices") or [{}])[0].get("delta") or {}).get("content") if event.get("choices") else None
                                        if isinstance(delta, str):
                                            size = len(delta.encode("utf-8"))
                                            content_bytes += size
                                            if content_bytes <= MAX_RESULT and ledger.encryption_key:
                                                chunks.append(delta)
                        yield block
                    if not completed and failed is None:
                        failed = "stream_interrupted"
                except (httpx.HTTPError, OSError):
                    failed = "stream_interrupted"
                    raise
                finally:
                    await upstream.aclose()
                    report = {"id": generation_id, "model": served_model or model,
                              "usage": usage} if usage is not None else {
                                  "id": generation_id, "model": served_model or model}
                    if ledger.encryption_key and chunks:
                        report["streamed_content"] = "".join(chunks)
                        if content_bytes > MAX_RESULT:
                            report["streamed_content_truncated"] = True
                    elapsed = int((time.monotonic()-started)*1000)
                    code = 200 if completed and not failed else 502
                    try:
                        if op == "generation":
                            await ledger.record(
                                request_id=request_id, app_id=app_id, trace_id=trace_id,
                                requested_model=model, served_model=served_model,
                                generation_id=generation_id, status="ok" if code == 200 else "error",
                                duration_ms=elapsed, response=report, request_payload=payload,
                                failure_code=failed)
                    except Exception:
                        log.exception("Streaming usage persistence failed %s", request_id)
                    _finish_span(span, report, code, elapsed)
                    await runtime.leave()
            return StreamingResponse(relay(), media_type="text/event-stream",
                 headers={"cache-control": "no-store, no-transform",
                          "x-accel-buffering": "no", "x-dragonzpyder-request-id": request_id,
                          "x-dragonzpyder-trace-id": trace_id})
        try:
            if fish_evaluation:
                # Only canonical answer text reaches this exact developer model.
                # Mixed-language text leaves language unset for chunk detection.
                # Never redirect, retry with a paid model, or expose a credential.
                upstream = await request.app.state.http.request(
                    "POST", FISH_FREE_TTS_URL,
                    headers={"authorization":"Bearer "+provider_key,"content-type":"application/json","model":FISH_FREE_TTS_MODEL},
                    json={"text":payload["input"],"reference_id":fish_reference,"format":"mp3","latency":"normal"},
                    timeout=25,follow_redirects=False)
            else:
                upstream = await request.app.state.http.request(
                    request.method, OPENROUTER + path, headers=headers,
                    json=payload, params=query, timeout=25 if voice_audio else 120)
        except httpx.HTTPError as exc:
            if voice_audio:
                logging.getLogger(__name__).warning("Voice provider transport failure operation=%s kind=%s",path,type(exc).__name__)
            _finish_span(span, None, 502, int((time.monotonic()-started)*1000))
            return error_response(502, "Model provider unavailable")
        if len(upstream.content) > MAX_RESULT:
            _finish_span(span, None, 502, int((time.monotonic()-started)*1000))
            return error_response(502, "Provider response size exceeded")
        is_binary = path.endswith("/content") or path == "/audio/speech"
        report = _metadata(upstream, binary=is_binary)
        if fish_evaluation or fish_openrouter:report["provider"]="fish-audio"
        # The production Fish adapter requests MP3. Do not record a successful
        # generation for an empty/error body or relay JSON as playable speech.
        # Some binary responses use a generic MIME type; only normalize it when
        # the body actually starts with an MP3/ID3 signature.
        fish_media_error = False
        fish_media_type = None
        if fish_openrouter and 200 <= upstream.status_code < 300:
            media = upstream.headers.get("content-type", "").split(";", 1)[0].strip().lower()
            raw = upstream.content
            mp3_signature = raw.startswith(b"ID3") or (len(raw) >= 2 and raw[0] == 0xff and raw[1] & 0xe0 == 0xe0)
            if (media in {"audio/mpeg", "audio/mp3", "application/octet-stream"}
                    and 16 <= len(raw) <= 5 * 1024 * 1024 and mp3_signature):
                fish_media_type = "audio/mpeg"
            else:
                fish_media_error = True
        # The media response is returned only to the authenticated agent
        # transport. Persist accounting metadata, never media bytes, prompts,
        # source image URLs or transcription/speech content in the usage log.
        audit_report=report
        audit_payload=payload
        if agent_media or voice_audio:
            audit_report={k:report[k] for k in ("id","model","provider","usage","media_bytes","media_sha256","content_type")
                          if k in report}
            audit_payload={"model":model,"operation":path}
        if voice_audio:
            generation_id=upstream.headers.get("x-generation-id","")
            if re.fullmatch(r"[A-Za-z0-9_.:-]{1,128}",generation_id):
                audit_report["id"]=generation_id
        elapsed = int((time.monotonic()-started)*1000)
        status_code = 502 if fish_media_error else upstream.status_code
        if voice_audio and not 200<=status_code<300:
            logging.getLogger(__name__).warning("Voice upstream rejected operation=%s status=%s",path,status_code)
        recorded = True
        if op == "generation":
            try:
                recorded = await ledger.record(
                    request_id=request_id, app_id=app_id, trace_id=trace_id,
                    requested_model=model,
                    served_model=report.get("model") if isinstance(report.get("model"), str) else model,
                    generation_id=str(audit_report.get("id") or "") or None,
                    status="ok" if 200 <= status_code < 300 else "error",
                    duration_ms=elapsed, response=audit_report, request_payload=audit_payload,
                    failure_code="invalid_audio_type" if fish_media_error else (None if 200 <= status_code < 300 else str(status_code)),**correlation)
            except Exception:
                recorded = False
        _finish_span(span, report, status_code, elapsed)
        if op == "generation" and (ledger.required or agent_media or voice_audio) and not recorded:
            if voice_audio:
                logging.getLogger(__name__).warning("Voice accounting write failed operation=%s",path)
            return error_response(503, "Inference accounting unavailable")
        # Do not expose raw upstream provider errors or headers to the browser.
        if not 200 <= status_code < 300:
            return error_response(429 if status_code == 429 else 502, "Provider request failed")
        media = fish_media_type or upstream.headers.get("content-type", "application/json")
        if is_binary and not (media.startswith("audio/") or media.startswith("video/")):
            return error_response(502, "Unexpected provider media type")
        return Response(content=upstream.content, status_code=status_code,
                        media_type=media.split(";", 1)[0],
                        headers={"cache-control": "no-store",
                                 "x-dragonzpyder-request-id": request_id,
                                 "x-dragonzpyder-trace-id": trace_id,
                                 "x-dragonzpyder-audit": "persisted" if recorded else "unavailable"})
    finally:
        if release:
            await runtime.leave()
