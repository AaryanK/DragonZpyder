"""Bounded OpenAI-compatible stream assembly.

Tool arguments remain inert until a complete, validated provider response.
Reasoning deltas are deliberately excluded from public output.
"""
import json
from .gateway_protocol import AgentProtocolError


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
                if len(self.content) > 90000:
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
                for field, ceiling in (("name",128),("arguments",32000)):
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


async def read_completion_stream(response):
    assembler = CompletionAssembler()
    async for line in response.aiter_lines():
        if line.startswith("data:"):
            assembler.feed(line[5:].lstrip())
            if assembler.done:
                break
    return assembler.response()
