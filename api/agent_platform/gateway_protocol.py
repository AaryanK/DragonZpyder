"""Bounded OpenAI-compatible TOOL-CALLING protocol for internal agents.

No tool is ever executed by this gateway. It only transports function calls
between a registered agent service and an allowlisted OpenRouter model.
"""
from __future__ import annotations

import json
import math
import re
from typing import Any


OUTPUT_LIMIT_CODE = "agent_output_limit_reached"
INVALID_TOOL_ARGUMENTS_CODE = "agent_invalid_tool_arguments"
PAYMENT_REQUIRED_CODE = "agent_provider_payment_required"
PROVIDER_ACCESS_DENIED_CODE = "agent_provider_access_denied"
# Fixed provider-stream failures. Never expose the rejected provider frame.
STREAM_FRAME_CODES=frozenset({
    "agent_stream_bounds","agent_stream_invalid_json","agent_stream_error_frame",
    "agent_stream_choice_shape","agent_stream_choice_index","agent_stream_delta_invalid",
    "agent_stream_tool_fragment","agent_stream_finish_invalid","agent_stream_duplicate_finish",
    "agent_stream_finish_conflict",
    "agent_stream_post_finish_data","agent_stream_incomplete","agent_stream_after_done",
    "agent_stream_incomplete_tools","agent_stream_transport_interrupted","agent_stream_rejected",
})

def stream_failure_code(error):
    """Only a gateway-authored error envelope from the internal SDK boundary."""
    seen=set()
    current=error
    for _ in range(5):
        if current is None or id(current) in seen:break
        seen.add(id(current))
        if isinstance(current,AgentProtocolError):
            code=current.code
            if isinstance(code,str) and code in STREAM_FRAME_CODES:return code
        elif type(current).__module__.startswith(("openai","langchain_openai")) and (getattr(current,"status_code",None)==502 or type(current).__name__=="APIError" and getattr(current,"status_code",None) is None):
            body=getattr(current,"body",None)
            detail=body.get("error",body) if isinstance(body,dict) else None
            if isinstance(detail,dict) and detail.get("type")=="dragonzpyder_inference_error":
                code=detail.get("code")
                if isinstance(code,str) and code in STREAM_FRAME_CODES:return code
        current=getattr(current,"__cause__",None) or getattr(current,"__context__",None)
    return None


MAX_AGENT_OUTPUT_TOKENS = 128_000
MAX_AGENT_REQUEST_BYTES = 2 * 1024 * 1024
MAX_AGENT_TOOL_ARGUMENTS = 512_000
MAX_AGENT_RESPONSE_TEXT = 512_000
TOOL_SELECTION_CODE = "agent_tool_selection_rejected"
REQUEST_SHAPE_CODE = "agent_request_shape_rejected"
TOOL_COUNT_CODE = "agent_tool_count_rejected"
TOOL_BATCH_CODE = "agent_tool_batch_rejected"
MAX_TOOL_CALLS_PER_RESPONSE = 12
TOOL_BATCH_GUIDANCE = (
    f"Emit at most {MAX_TOOL_CALLS_PER_RESPONSE} tool calls in a single response. "
    "Split independent work into bounded batches; wait for results before dependent calls."
)
# Permit the full native/authorized catalog on ordinary runs. Retain a finite
# protocol ceiling; larger catalogs use model-led schema selection.
MAX_AGENT_TOOLS = 128
MAX_MESSAGE_TEXT = 256_000
MAX_INSTRUCTION_TEXT = 384_000
MAX_CONVERSATION_TEXT = 1_500_000
# Bound native visual input independently of the normal wire and text budgets.
MAX_NATIVE_IMAGE_BYTES = 600_000
MAX_NATIVE_IMAGES = 5
MAX_NATIVE_IMAGE_PIXELS = 16_000_000


class AgentProtocolError(ValueError):
    def __init__(self, status: int, message: str, *, code: str | None = None):
        super().__init__(message)
        self.status = status
        self.message = message
        self.code = code


_NAME = re.compile(r"^[A-Za-z_][A-Za-z0-9_-]{0,79}$")
_ID = re.compile(r"^[A-Za-z0-9_-]{1,128}$")


def _reject(message: str, status: int = 400):
    raise AgentProtocolError(status, message)


def _bounded_text(value: Any, *, limit: int = MAX_MESSAGE_TEXT, nullable: bool = False):
    if nullable and value is None:
        return None
    # LangChain's OpenAI client can send text-only content as structured blocks.
    # Flatten text blocks, but reject image/audio/file or arbitrary object blocks.
    if isinstance(value, list):
        if not 1 <= len(value) <= 12:
            _reject("Unsupported message content")
        text_parts = []
        for item in value:
            if (not isinstance(item, dict) or item.get("type") != "text"
                    or not isinstance(item.get("text"), str)):
                _reject("Unsupported nontext message block")
            text_parts.append(item["text"])
        value = "\n".join(text_parts)
    if not isinstance(value, str):
        _reject("Unsupported text field type")
    if len(value) > limit:
        _reject("Text field exceeded size limit", 413)
    return value


def _tool_call(value: Any) -> dict:
    if not isinstance(value, dict) or value.get("type") != "function":
        _reject("Invalid tool call")
    if not isinstance(value.get("id"), str) or not _ID.fullmatch(value["id"]):
        _reject("Invalid tool call ID")
    fn = value.get("function")
    if not isinstance(fn, dict) or not isinstance(fn.get("name"), str) or not _NAME.fullmatch(fn["name"]):
        _reject("Invalid tool call function")
    arguments = _bounded_text(fn.get("arguments"), limit=MAX_AGENT_TOOL_ARGUMENTS)
    try:
        parsed = json.loads(arguments)
    except (ValueError, TypeError):
        raise AgentProtocolError(400, "Tool call arguments must be JSON", code=INVALID_TOOL_ARGUMENTS_CODE) from None
    if not isinstance(parsed, dict):
        raise AgentProtocolError(400, "Tool call arguments must be a JSON object", code=INVALID_TOOL_ARGUMENTS_CODE)
    return {"id": value["id"], "type": "function", "function": {
        "name": fn["name"], "arguments": arguments,
    }}


def _tools(value: Any) -> list:
    # Deep Agents adds virtual filesystem/delegation tools alongside up to 20
    # independently scoped Personal MCP tools. Preserve a strict finite cap.
    if not isinstance(value, list) or not 1 <= len(value) <= MAX_AGENT_TOOLS:
        raise AgentProtocolError(400, "Invalid tool count", code=TOOL_COUNT_CODE)
    out = []
    seen = set()
    for tool in value:
        if not isinstance(tool, dict) or tool.get("type") != "function":
            _reject("Only function tools are allowed")
        fn = tool.get("function")
        if not isinstance(fn, dict) or not isinstance(fn.get("name"), str) or not _NAME.fullmatch(fn["name"]):
            _reject("Invalid tool name")
        if fn["name"] in seen:
            _reject("Duplicate tool name")
        seen.add(fn["name"])
        desc = _bounded_text(fn.get("description") or "", limit=8000)
        schema = fn.get("parameters", {"type": "object", "properties": {}})
        if not isinstance(schema, dict) or schema.get("type") != "object":
            _reject("Function parameters must be a JSON object schema")
        if len(json.dumps(schema, separators=(",", ":"))) > 12000:
            _reject("Function schema is too large", 413)
        out.append({"type": "function", "function": {
            "name": fn["name"], "description": desc, "parameters": schema,
        }})
    return out


def native_image_pixels(raw, mime):
    """Validate format/dimensions without rendering, OCR or raw pixel expansion."""
    from io import BytesIO
    from PIL import Image
    from .media_policy import image_mime
    if image_mime(raw) != mime:
        raise ValueError("Image type mismatch")
    try:
        with Image.open(BytesIO(raw)) as image:
            width, height = image.size
            if (not 0 < width <= 4096 or not 0 < height <= 4096
                    or width * height > MAX_NATIVE_IMAGE_PIXELS
                    or getattr(image, "n_frames", 1) != 1):
                raise ValueError("Native image dimensions exceed bound")
            image.verify()
            return width * height
    except (OSError, SyntaxError, Image.DecompressionBombError) as exc:
        raise ValueError("Invalid native image") from None


def _native_image_content(parts):
    from .media_policy import decode_inline
    if not 2 <= len(parts) <= 1 + MAX_NATIVE_IMAGES:
        _reject("Invalid native image block count")
    first = parts[0]
    if not isinstance(first, dict) or set(first) != {"type", "text"} or first["type"] != "text":
        _reject("Native image input requires one leading text block")
    text = _bounded_text(first["text"])
    clean = [{"type": "text", "text": text}]
    total = pixels = 0
    for part in parts[1:]:
        if (not isinstance(part, dict) or set(part) != {"type", "image_url"}
                or part["type"] != "image_url" or not isinstance(part["image_url"], dict)
                or set(part["image_url"]) != {"url"}):
            _reject("Unsupported native image block")
        url = part["image_url"]["url"]
        if not isinstance(url, str) or not url.startswith("data:") or ";base64," not in url:
            _reject("Only inline native image data is accepted")
        mime, encoded = url[5:].split(";base64,", 1)
        try:
            raw = decode_inline(encoded, MAX_NATIVE_IMAGE_BYTES - total)
            pixels += native_image_pixels(raw, mime)
            if pixels > MAX_NATIVE_IMAGE_PIXELS:
                raise ValueError()
        except (ValueError, TypeError):
            _reject("Invalid native image MIME or byte budget")
        total += len(raw)
        clean.append({"type": "image_url", "image_url": {"url": url}})
    return clean, len(text) + sum(len(p["image_url"]["url"]) for p in clean[1:])


def validate_agent_body(value: Any, allowed_models: list[str], *, allow_native_images=False) -> dict:
    if not isinstance(value, dict):
        _reject("Invalid JSON request")
    model = value.get("model")
    if not isinstance(model, str) or model not in allowed_models:
        _reject("Model is not in the agent gateway allowlist", 403)
    messages = value.get("messages")
    if not isinstance(messages, list) or not 1 <= len(messages) <= 2048:
        _reject("Invalid message count")
    sanitized = []
    total = 0
    last_user = max((i for i, item in enumerate(messages) if isinstance(item, dict) and item.get("role") == "user"), default=-1)
    for index, item in enumerate(messages):
        if not isinstance(item, dict):
            _reject("Invalid message")
        role = item.get("role")
        if role not in {"system", "developer", "user", "assistant", "tool"}:
            _reject("Invalid message role")
        # The assembled harness is a trusted instruction message, not a user/tool
        # payload. Its independent bound must accommodate enabled capabilities.
        # All roles still count towards the same aggregate input budget.
        # LangChain represents an empty list tool result (e.g. no search matches)
        # as zero content blocks. Preserve its JSON meaning instead of rejecting
        # the next inference. Other roles and nonempty blocks remain strict.
        raw_content = item.get("content")
        if role == "tool" and isinstance(raw_content, list) and not raw_content:
            raw_content = "[]"
        if (allow_native_images and role == "user" and index == last_user
                and isinstance(raw_content, list)
                and any(isinstance(p, dict) and p.get("type") == "image_url" for p in raw_content)):
            content, size = _native_image_content(raw_content)
            total += size
        else:
            content = _bounded_text(raw_content,
                limit=(MAX_INSTRUCTION_TEXT if role in {"system", "developer"} else
                       MAX_AGENT_RESPONSE_TEXT if role == "assistant" else MAX_MESSAGE_TEXT),
                nullable=role == "assistant")
            total += len(content or "")
        clean = {"role": role, "content": content}
        if role == "tool":
            call_id = item.get("tool_call_id")
            if not isinstance(call_id, str) or not _ID.fullmatch(call_id):
                _reject("Tool response must reference a tool call ID")
            clean["tool_call_id"] = call_id
        elif role == "assistant" and "tool_calls" in item:
            calls = item["tool_calls"]
            if not isinstance(calls, list) or not 1 <= len(calls) <= MAX_TOOL_CALLS_PER_RESPONSE:
                _reject("Invalid assistant tool call count")
            clean["tool_calls"] = [_tool_call(call) for call in calls]
            total += sum(len(call["function"]["arguments"]) for call in clean["tool_calls"])
        sanitized.append(clean)
    # A client cannot invent successful tool results or skip results
    # for a prior assistant tool-call turn. Enforce local protocol history.
    pending: set[str] = set()
    seen_tool_ids: set[str] = set()
    for item in sanitized:
        if pending and item["role"] != "tool":
            _reject("Unresolved assistant tool calls")
        if item["role"] == "assistant" and item.get("tool_calls"):
            identifiers = [call["id"] for call in item["tool_calls"]]
            if len(set(identifiers)) != len(identifiers):
                _reject("Duplicate tool call IDs")
            if any(identifier in seen_tool_ids for identifier in identifiers):
                _reject("Replayed tool call ID across turns")
            seen_tool_ids.update(identifiers)
            pending = set(identifiers)
        elif item["role"] == "tool":
            call_id = item["tool_call_id"]
            if call_id not in pending:
                _reject("Tool result has no outstanding call")
            pending.remove(call_id)
    if pending:
        _reject("Missing tool results")
    if total > MAX_CONVERSATION_TEXT:
        _reject("Agent conversation exceeds input budget", 413)
    tokens = value.get("max_tokens", value.get("max_completion_tokens", 1200))
    if type(tokens) is not int or not 1 <= tokens <= MAX_AGENT_OUTPUT_TOKENS:
        _reject("Invalid output token limit")
    if value.get("stream") is not False and value.get("stream") is not None:
        _reject("Streaming is not enabled for agent gateway")
    body = {"model": model, "messages": sanitized, "max_tokens": tokens,
            "stream": False}
    # gpt-oss can consume an entire small completion budget in hidden
    # reasoning, returning finish_reason=length without text or tool calls.
    # Request a smaller reasoning share for the internal agent protocol;
    # preserve the exact output ceiling and cost/accounting limits.
    if model in {"openai/gpt-oss-120b", "openai/gpt-oss-20b"}:
        body["reasoning"] = {"effort": "low"}
    # Never inject a temperature default. Some providers/models reject it,
    # particularly when strict parameter routing is enabled.
    if "temperature" in value:
        temperature = value["temperature"]
        if type(temperature) not in (float, int) or not math.isfinite(temperature) or not 0 <= temperature <= 1.5:
            _reject("Invalid temperature")
        body["temperature"] = temperature
    if "tools" in value:
        body["tools"] = _tools(value["tools"])
        # OpenRouter must route ONLY to endpoints honoring our tool schema.
        # A model without a compatible endpoint fails clearly before
        # presenting a fake text-only tool response.
        body["provider"] = {"require_parameters": True}
    if "tool_choice" in value:
        choice = value["tool_choice"]
        if "tools" not in body:
            _reject("Tool choice requires declared tools")
        if choice in ("auto", "none", "required"):
            body["tool_choice"] = choice
        elif (isinstance(choice, dict) and choice.get("type") == "function" and
              isinstance(choice.get("function"), dict) and
              isinstance(choice["function"].get("name"), str) and
              _NAME.fullmatch(choice["function"]["name"])):
            selected_name = choice["function"]["name"]
            if selected_name not in {
                tool["function"]["name"] for tool in body["tools"]
            }:
                _reject("Tool choice references undeclared function")
            body["tool_choice"] = {"type": "function", "function": {
                "name": selected_name,
            }}
        else:
            _reject("Invalid tool choice")
    if "parallel_tool_calls" in value:
        if type(value["parallel_tool_calls"]) is not bool:
            _reject("Invalid parallel_tool_calls")
        body["parallel_tool_calls"] = value["parallel_tool_calls"]
    return body


def validate_agent_response(
    provider_response: Any, requested_model: str,
    allowed_tool_names: set[str] | None = None,
    output_token_limit: int | None = None,
) -> dict:
    if not isinstance(provider_response, dict):
        _reject("Invalid model response", 502)
    choices = provider_response.get("choices")
    if not isinstance(choices, list) or not choices:
        _reject("Missing model choice", 502)
    choice = choices[0]
    message = choice.get("message") if isinstance(choice, dict) else None
    if not isinstance(message, dict) or message.get("role") != "assistant":
        _reject("Invalid model message", 502)
    if choice.get("finish_reason") == "length":
        raise AgentProtocolError(502, "Model response stopped at output limit",
                                 code=OUTPUT_LIMIT_CODE)
    content = _bounded_text(message.get("content"), limit=MAX_AGENT_RESPONSE_TEXT, nullable=True)
    out_message = {"role": "assistant", "content": content}
    raw_calls = message.get("tool_calls")
    if raw_calls is not None:
        # Some OpenAI-compatible providers send tool_calls=[] on normal text
        # completions. An empty array is no call; preserve content if present.
        if not isinstance(raw_calls, list):
            _reject("Invalid model tool calls", 502)
        if len(raw_calls) > MAX_TOOL_CALLS_PER_RESPONSE:
            raise AgentProtocolError(502, "Model tool batch exceeds the response limit", code=TOOL_BATCH_CODE)
        if raw_calls:
            try:
                calls = [_tool_call(call) for call in raw_calls]
                ids = [call["id"] for call in calls]
                if len(set(ids)) != len(ids):
                    _reject("Duplicate model tool call IDs", 502)
                if allowed_tool_names is not None and any(
                    call["function"]["name"] not in allowed_tool_names
                    for call in calls
                ):
                    raise AgentProtocolError(502, "Model selected unapproved tool", code=TOOL_SELECTION_CODE)
                out_message["tool_calls"] = calls
            except AgentProtocolError as error:
                # Only an authored validation error label; never a tool's
                # arguments, reasoning content, or external response data.
                if error.code == TOOL_SELECTION_CODE:
                    raise
                if error.code == INVALID_TOOL_ARGUMENTS_CODE:
                    usage = provider_response.get("usage")
                    used = usage.get("completion_tokens") if isinstance(usage, dict) else None
                    if (type(used) is int and type(output_token_limit) is int
                            and output_token_limit > 0 and used >= output_token_limit):
                        raise AgentProtocolError(502, "Malformed tool arguments at output token limit",
                                                 code=OUTPUT_LIMIT_CODE) from None
                    raise AgentProtocolError(502, "Invalid model tool call arguments",
                                             code=INVALID_TOOL_ARGUMENTS_CODE) from None
                _reject("Invalid model tool call format: " + error.message, 502)
        elif content is None:
            _reject("Missing model content", 502)
    elif content is None:
        _reject("Missing model content", 502)
    return {
        "id": str(provider_response.get("id") or ""),
        "object": "chat.completion",
        "model": str(provider_response.get("model") or requested_model),
        "choices": [{"index": 0, "message": out_message,
                     "finish_reason": choice.get("finish_reason") or "stop"}],
        **({"usage": provider_response["usage"]} if isinstance(provider_response.get("usage"), dict) else {}),
    }
