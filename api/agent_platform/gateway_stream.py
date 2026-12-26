"""Bounded OpenAI-compatible stream assembly.

Tool arguments remain inert until a complete, validated provider response.
Reasoning deltas are deliberately excluded from public output.
"""
import json
from .gateway_protocol import AgentProtocolError, MAX_AGENT_TOOL_ARGUMENTS, MAX_AGENT_RESPONSE_TEXT, STREAM_FRAME_CODES


class StreamProtocolError(AgentProtocolError):
    def __init__(self, code, *, frames, finish_seen, tool_fragments_seen, accounting):
        # Only producer-owned shape counters and accounting metadata. The
        # original SSE frame, exception text, reasoning or tool payload is not retained.
        super().__init__(502,"Provider stream rejected before completion",code=code)
        self.frames=frames
        self.finish_seen=finish_seen
        self.tool_fragments_seen=tool_fragments_seen
        self.accounting=accounting


_MAX_TRAILING_FRAMES=8


class CompletionAssembler:
    def __init__(self):
        self.id = ""
        self.model = ""
        self.usage = None
        self.provider = None
        self.content = ""
        self.calls = {}
        self.finish = None
        self.done = False
        self.rejected=False
        self.frames = 0
        self.trailing_frames=0
        self.duplicate_finishes=0

    def _accounting(self):
        # Preserve only already-observed bounded numeric usage and actual
        # generation/model identifiers if a later frame is rejected.
        import math,re
        def integer(value):
            return value if type(value) is int and 0<=value<=1_000_000_000 else None
        receipt={}
        if re.fullmatch(r"[A-Za-z0-9_.:-]{1,128}",self.id):receipt["id"]=self.id
        if re.fullmatch(r"[A-Za-z0-9/_.:-]{1,256}",self.model):receipt["model"]=self.model
        if isinstance(self.usage,dict):
            usage={key:integer(self.usage.get(key)) for key in ("prompt_tokens","completion_tokens","total_tokens")}
            for name,key in (("completion_tokens_details","reasoning_tokens"),("prompt_tokens_details","cached_tokens")):
                if isinstance(self.usage.get(name),dict):
                    value=integer(self.usage[name].get(key))
                    if value is not None:usage[name]={key:value}
            cost=self.usage.get("cost")
            if type(cost) in (int,float) and 0<=cost<=1_000_000 and math.isfinite(cost):
                usage["cost"]=cost
            receipt["usage"]={key:value for key,value in usage.items() if value is not None}
        return receipt

    def _reject(self,code,*,poison=True):
        if poison:self.rejected=True
        raise StreamProtocolError(code,frames=self.frames,finish_seen=self.finish is not None,
            tool_fragments_seen=bool(self.calls),accounting=self._accounting()) from None

    def _metadata(self,value):
        for field in ("id","model","provider"):
            item=value.get(field)
            if isinstance(item,str) and item and len(item)<=256:
                setattr(self,field,item)
        if isinstance(value.get("usage"),dict):
            self.usage=value["usage"]

    def _tail(self,choice):
        # Some compatible providers send a final zero-index no-op chunk
        # before their empty-choice usage receipt and [DONE], sometimes
        # repeating exactly the terminal marker. Normalization is restricted
        # to the same reason and a reviewed empty delta; conflicting reasons
        # and any payload are rejected, and the existing tail bound applies.
        if any(k not in {"index","delta","finish_reason","logprobs","native_finish_reason"} for k in choice):
            self._reject("agent_stream_post_finish_data")
        if choice.get("logprobs") is not None or choice.get("native_finish_reason") is not None:
            self._reject("agent_stream_post_finish_data")
        delta=choice.get("delta")
        if delta is None:delta={}
        if not isinstance(delta,dict):self._reject("agent_stream_delta_invalid")
        for key,value in delta.items():
            if key in {"content","role","reasoning","reasoning_content"}:
                if value is not None and value!="":self._reject("agent_stream_post_finish_data")
            elif key in {"tool_calls","reasoning_details"}:
                if value is not None and value!=[]:self._reject("agent_stream_post_finish_data")
            else:self._reject("agent_stream_post_finish_data")
        finish=choice.get("finish_reason")
        if finish is not None:
            if not isinstance(finish,str) or finish!=self.finish:
                self._reject("agent_stream_finish_conflict")
            self.duplicate_finishes+=1

    def feed(self,data):
        if self.rejected:self._reject("agent_stream_rejected")
        if self.done:self._reject("agent_stream_after_done")
        if data=="[DONE]":
            self.done=True
            return
        self.frames+=1
        if self.frames>32768 or not isinstance(data,str) or len(data)>262144:
            self._reject("agent_stream_bounds")
        try:value=json.loads(data)
        except (ValueError,TypeError,RecursionError):self._reject("agent_stream_invalid_json")
        if not isinstance(value,dict):self._reject("agent_stream_invalid_json")
        if value.get("error") is not None:self._reject("agent_stream_error_frame")
        choices=value.get("choices")
        if choices is None and isinstance(value.get("usage"),dict) and "choices" not in value:
            choices=[]
        if not isinstance(choices,list) or len(choices)>1:self._reject("agent_stream_choice_shape")
        if self.finish is not None:
            self.trailing_frames+=1
            if self.trailing_frames>_MAX_TRAILING_FRAMES:self._reject("agent_stream_bounds")
        if not choices:
            self._metadata(value)
            return
        choice=choices[0]
        if not isinstance(choice,dict):self._reject("agent_stream_choice_shape")
        index=choice.get("index",0)
        if type(index) is not int or index!=0:self._reject("agent_stream_choice_index")
        if self.finish is not None:
            if "index" not in choice:self._reject("agent_stream_choice_index")
            self._tail(choice)
            self._metadata(value)
            return
        delta=choice.get("delta")
        if delta is None:delta={}
        if not isinstance(delta,dict):self._reject("agent_stream_delta_invalid")
        text=delta.get("content")
        if text is not None:
            if not isinstance(text,str):self._reject("agent_stream_delta_invalid")
            self.content+=text
            if len(self.content)>MAX_AGENT_RESPONSE_TEXT:self._reject("agent_stream_bounds")
        fragments=delta.get("tool_calls")
        if fragments is None:fragments=[]
        if not isinstance(fragments,list) or len(fragments)>16:self._reject("agent_stream_tool_fragment")
        indices=set()
        for fragment in fragments:
            if not isinstance(fragment,dict):self._reject("agent_stream_tool_fragment")
            index=fragment.get("index")
            if type(index) is not int or not 0<=index<16 or index in indices:self._reject("agent_stream_tool_fragment")
            indices.add(index)
            call=self.calls.setdefault(index,{"id":"","type":"function","function":{"name":"","arguments":""}})
            if fragment.get("type","function")!="function":self._reject("agent_stream_tool_fragment")
            ident=fragment.get("id")
            if ident is not None:
                if not isinstance(ident,str):self._reject("agent_stream_tool_fragment")
                call["id"]+=ident
            fn=fragment.get("function")
            if fn is None:fn={}
            if not isinstance(fn,dict):self._reject("agent_stream_tool_fragment")
            for field,ceiling in (("name",128),("arguments",MAX_AGENT_TOOL_ARGUMENTS)):
                item=fn.get(field)
                if item is not None:
                    if not isinstance(item,str):self._reject("agent_stream_tool_fragment")
                    call["function"][field]+=item
                if len(call["function"][field])>ceiling:self._reject("agent_stream_bounds")
            if len(call["id"])>256:self._reject("agent_stream_bounds")
        finish=choice.get("finish_reason")
        if finish is not None:
            if finish not in ("stop","length","tool_calls","content_filter"):
                self._reject("agent_stream_finish_invalid")
            self.finish=finish
        self._metadata(value)

    def response(self):
        if self.rejected:self._reject("agent_stream_rejected")
        if not self.done or self.finish is None:self._reject("agent_stream_incomplete",poison=self.done)
        message={"role":"assistant","content":self.content or None}
        if self.finish=="tool_calls" and not self.calls:self._reject("agent_stream_incomplete_tools")
        if self.calls:
            if sorted(self.calls)!=list(range(len(self.calls))):self._reject("agent_stream_incomplete_tools")
            message["tool_calls"]=[self.calls[i] for i in sorted(self.calls)]
        return {"id":self.id,"model":self.model,"provider":self.provider,
            "choices":[{"index":0,"message":message,"finish_reason":self.finish}],"usage":self.usage}


async def read_completion_stream(response, on_text=None, diagnostics=None):
    import httpx
    assembler = CompletionAssembler()
    try:
        async for line in response.aiter_lines():
            if line.startswith("data:"):
                previous = len(assembler.content)
                assembler.feed(line[5:].lstrip())
                if on_text is not None and not assembler.calls and len(assembler.content)>previous:
                    await on_text(assembler.content[previous:])
                if assembler.done:
                    break
    except httpx.HTTPError:
        # The upstream already accepted the request and sent HTTP 200.
        # A body interruption is an uncertain paid completion, not a
        # transport-connect error that may trigger another inference.
        assembler._reject("agent_stream_transport_interrupted")
    result=assembler.response()
    # Filled only after a complete [DONE] receipt. Counts are not provider
    # strings and are not interpreted as proof of the downstream objective.
    if diagnostics is not None:
        diagnostics.update(frames=assembler.frames,duplicate_finishes=assembler.duplicate_finishes)
    return result

async def sdk_events(produce):
    """Translate live text plus an atomic validated receipt to OpenAI SSE.

    Text is provisional. Only the terminal event carries validated tool calls,
    finish reason and persisted usage. A failed receipt terminates with an error.
    """
    import asyncio
    from uuid import uuid4
    queue=asyncio.Queue(maxsize=64)
    stream_id="chatcmpl-"+uuid4().hex
    sent=0
    async def on_text(text):
        await queue.put(text)
    task=asyncio.create_task(produce(on_text))
    def frame(delta, finish=None, model="", usage=None):
        value={"id":stream_id,"object":"chat.completion.chunk","created":0,
               "model":model,"choices":[{"index":0,"delta":delta,"finish_reason":finish}]}
        if usage is not None:
            value["usage"]=usage
        return "data: "+json.dumps(value,ensure_ascii=False)+"\n\n"
    try:
        yield frame({"role":"assistant"})
        while not task.done() or not queue.empty():
            try:text=await asyncio.wait_for(queue.get(),timeout=.25)
            except asyncio.TimeoutError:continue
            sent+=len(text)
            yield frame({"content":text})
        response=task.result()
        value=json.loads(response.body)
        if response.status_code!=200 or response.headers.get("x-dragonzpyder-audit")!="persisted":
            detail=value.get("error",{}) if isinstance(value,dict) else {}
            code=detail.get("code") if isinstance(detail,dict) and detail.get("type")=="dragonzpyder_inference_error" else None
            code=code if isinstance(code,str) and code in STREAM_FRAME_CODES else "stream_unconfirmed"
            yield "data: "+json.dumps({"error":{"message":"Stream receipt unavailable","type":"dragonzpyder_inference_error","code":code}})+"\n\n"
            return
        choice=value["choices"][0]
        message=choice["message"]
        content=message.get("content") or ""
        if sent<len(content):
            yield frame({"content":content[sent:]},model=value.get("model",""))
        calls=message.get("tool_calls")
        if calls:
            yield frame({"tool_calls":[{"index":i,**call} for i,call in enumerate(calls)]},model=value.get("model",""))
        yield frame({},choice["finish_reason"],value.get("model",""),value.get("usage"))
        yield "data: [DONE]\n\n"
    finally:
        if not task.done():
            # Continue accounting on disconnect; consume queued text so the
            # producer cannot be left waiting on an abandoned HTTP connection.
            async def drain():
                while not task.done():
                    try:await asyncio.wait_for(queue.get(),timeout=.25)
                    except asyncio.TimeoutError:pass
                try:task.result()
                except (Exception,asyncio.CancelledError):pass
            cleanup=asyncio.create_task(drain())
            _stream_cleanup.add(cleanup)
            cleanup.add_done_callback(_stream_cleanup.discard)

_stream_cleanup=set()
