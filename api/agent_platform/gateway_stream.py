"""Bounded OpenAI-compatible stream assembly.

Tool arguments remain inert until a complete, validated provider response.
Reasoning deltas are deliberately excluded from public output.
"""
import json
from .gateway_protocol import AgentProtocolError, MAX_AGENT_TOOL_ARGUMENTS, MAX_AGENT_RESPONSE_TEXT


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
        self.frames = 0

    def feed(self, data):
        if self.done:
            raise AgentProtocolError(502, "Unexpected data after stream terminator")
        if data == "[DONE]":
            self.done = True
            return
        self.frames += 1
        if self.frames > 32768 or len(data) > 262144:
            raise AgentProtocolError(502, "Provider stream exceeded frame bounds")
        try:
            value = json.loads(data)
            if not isinstance(value, dict) or value.get("error"):
                raise ValueError()
            for field in ("id", "model", "provider"):
                item = value.get(field)
                if isinstance(item, str) and len(item) <= 256:
                    setattr(self, field, item)
            if isinstance(value.get("usage"), dict):
                self.usage = value["usage"]
            choices = value.get("choices", [])
            if not isinstance(choices, list) or len(choices) > 1:
                raise ValueError()
            if not choices:
                return
            choice = choices[0]
            if choice.get("index", 0) != 0 or self.finish is not None:
                raise ValueError()
            delta = choice.get("delta") or {}
            if not isinstance(delta, dict):
                raise ValueError()
            text = delta.get("content")
            if text is not None:
                if not isinstance(text, str):
                    raise ValueError()
                self.content += text
                if len(self.content) > MAX_AGENT_RESPONSE_TEXT:
                    raise ValueError()
            for fragment in delta.get("tool_calls") or []:
                index = fragment["index"]
                if type(index) is not int or not 0 <= index < 16:
                    raise ValueError()
                call = self.calls.setdefault(index, {"id":"","type":"function",
                    "function":{"name":"","arguments":""}})
                if fragment.get("type", "function") != "function":
                    raise ValueError()
                if fragment.get("id"):
                    call["id"] += fragment["id"]
                fn = fragment.get("function") or {}
                for field, ceiling in (("name",128),("arguments",MAX_AGENT_TOOL_ARGUMENTS)):
                    if fn.get(field) is not None:
                        call["function"][field] += fn[field]
                    if len(call["function"][field]) > ceiling:
                        raise ValueError()
                if len(call["id"]) > 256:
                    raise ValueError()
            finish = choice.get("finish_reason")
            if finish is not None:
                if finish not in ("stop","length","tool_calls","content_filter"):
                    raise ValueError()
                self.finish = finish
        except (ValueError, TypeError, KeyError, AttributeError) as exc:
            raise AgentProtocolError(502, "Malformed provider stream") from exc

    def response(self):
        if not self.done or self.finish is None:
            raise AgentProtocolError(502, "Provider stream ended before completion")
        message = {"role":"assistant","content":self.content or None}
        if self.calls:
            if sorted(self.calls) != list(range(len(self.calls))):
                raise AgentProtocolError(502, "Incomplete streamed tool calls")
            message["tool_calls"] = [self.calls[i] for i in sorted(self.calls)]
        return {"id":self.id,"model":self.model,"provider":self.provider,
            "choices":[{"index":0,"message":message,"finish_reason":self.finish}],
            "usage":self.usage}


async def read_completion_stream(response, on_text=None):
    assembler = CompletionAssembler()
    async for line in response.aiter_lines():
        if line.startswith("data:"):
            previous = len(assembler.content)
            assembler.feed(line[5:].lstrip())
            if on_text is not None and not assembler.calls and len(assembler.content)>previous:
                await on_text(assembler.content[previous:])
            if assembler.done:
                break
    return assembler.response()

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
            yield "data: "+json.dumps({"error":{"message":"Stream receipt unavailable","code":"stream_unconfirmed"}})+"\n\n"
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
