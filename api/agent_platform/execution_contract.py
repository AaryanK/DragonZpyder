"""Shared bounded execution semantics for all DragonZpyder agent surfaces.

The graph limit covers middleware supersteps, not inference spending. Model
and tool middleware and the inference gateway retain their independent caps.
Never replay uncertain actions or infer objective success from a checkpoint.
"""
from __future__ import annotations

from dataclasses import dataclass
import os
import re
from typing import Any

GRAPH_SUPERSTEPS = 128
STRESS_GRAPH_SUPERSTEPS = 384
RECOVERY_TIMEOUT_SECONDS = 10
_STRESS_FLAGS = (
    "DRAGONZPYDER_AGENT_HARNESS_V2",
    "DRAGONZPYDER_AGENT_STRESS_EVAL_ENABLED",
    "DRAGONZPYDER_AGENT_EVAL_ALLOW_PAID",
    "DRAGONZPYDER_AGENT_USE_GATEWAY",
    "DRAGONZPYDER_AGENT_PRODUCTION_MODE",
)


@dataclass(frozen=True)
class ExecutionLimits:
    graph_supersteps: int
    deadline_seconds: int


def execution_limits(*, parent_job: bool = False) -> ExecutionLimits:
    stress = all(os.getenv(flag) == "1" for flag in _STRESS_FLAGS)
    if stress:
        return ExecutionLimits(STRESS_GRAPH_SUPERSTEPS, 110 if parent_job else 220)
    return ExecutionLimits(GRAPH_SUPERSTEPS, 90)


def exact_turn_state(values: Any, *, turn_id: str, prompt: str,
                     require_answer: bool) -> dict:
    """Scope evidence to the uniquely identified latest persisted human turn.

    Fail closed if compaction removed the exact turn or a concurrent writer
    advanced the thread. The caller generates the ID; model data never grants
    access. Files remain context, not proof of writes during this turn.
    """
    messages = values.get("messages") if isinstance(values, dict) else None
    if not isinstance(messages, list):
        raise ValueError("Current turn missing")
    positions = [i for i, m in enumerate(messages)
                 if getattr(m, "type", None) == "human"
                 and getattr(m, "id", None) == turn_id
                 and getattr(m, "content", None) == prompt]
    if len(positions) != 1:
        raise ValueError("Current turn not uniquely persisted")
    tail = messages[positions[0]:]
    if any(getattr(m, "type", None) == "human" for m in tail[1:]):
        raise ValueError("Current turn superseded")
    if require_answer:
        last = tail[-1]
        if (getattr(last, "type", None) != "ai"
                or getattr(last, "tool_calls", None)
                or getattr(last, "invalid_tool_calls", None)
                or not getattr(last, "content", None)):
            raise ValueError("No final assistant answer")
    return {**values, "messages": tail}


# Conservative explicit output guard, not a universal intent classifier.
_ARTIFACT_FORMATS = r"pdf|docx|xlsx|pptx|csv|json|png|jpe?g|webp|gif|py|txt|md|html|zip|wav|mp3|mp4"
_FORMAT_ALIASES = {"word document":"docx", "excel workbook":"xlsx", "powerpoint presentation":"pptx"}
_CREATE = r"(?:create|generate|make|produce|export|convert|turn|deliver|publish|provide|save)"
_PREFIX = r"^\s*(?:(?:please|can you|could you|would you|i need you to)\s+)?"
_REQUEST_START = re.compile(_PREFIX + _CREATE + r"\b", re.I)
_FILE_LIST_HEADER = re.compile(
    r"\b" + _CREATE + r"\b[^.!?\n]{0,160}\b(?:downloadable|output)\s+files?\b", re.I)
_FILE_LIST_ENTRY = re.compile(
    r"^\s*(?:\d+[.)]\s+|[-*]\s+)(?:\*\*|\x60)?"
    r"([A-Za-z0-9][A-Za-z0-9_. -]{0,168}\.(?:" + _ARTIFACT_FORMATS
    + r"))(?=\*\*|\x60|\s*(?:—|–|:|$))", re.I)
_FORMAT_WORD = r"(?:" + _ARTIFACT_FORMATS + r"|word document|excel workbook|powerpoint presentation)"
_MODIFIERS = r"(?:(?:a|an|me|the|new|actual|real|professional|professionally|well|well-formatted|formatted|downloadable|editable)\s+){0,6}"
_DIRECT_FORMAT = re.compile(_PREFIX + _CREATE + r"\s+" + _MODIFIERS + r"(" + _FORMAT_WORD + r")\b", re.I)
_CONVERSION_FORMAT = re.compile(r"\b(?:into|as|to|in)\s+" + _MODIFIERS + r"(" + _FORMAT_WORD + r")\b", re.I)


def explicit_artifact_requirements(prompt: str) -> list[dict[str, str]]:
    """Recognize explicit named output lists or direct format requests.

    Mere format mentions are not output obligations. This limited guard
    complements (rather than replaces) semantic objective verification.
    """
    if not isinstance(prompt, str) or not _REQUEST_START.match(prompt):
        return []
    header = _FILE_LIST_HEADER.search(prompt)
    if header:
        names = []
        for line in prompt[header.end():].splitlines():
            match = _FILE_LIST_ENTRY.match(line)
            if match:
                name = match.group(1).strip()
                if name not in names:
                    names.append(name)
        if names:
            return [{"filename": name} for name in names[:30]]
    clause = re.split(r"[.!?\n]", prompt, maxsplit=1)[0]
    if re.search(r"\b(?:not|never|without|instead of)\b", clause, re.I):
        return []
    match = _DIRECT_FORMAT.match(clause) or _CONVERSION_FORMAT.search(clause)
    if not match:
        return []
    kind = match.group(1).lower()
    return [{"format": _FORMAT_ALIASES.get(kind, kind)}]


def artifact_matches(requirement: dict[str, str], file: dict) -> bool:
    name = file.get("filename")
    if not isinstance(name, str):
        return False
    if "filename" in requirement:
        return name == requirement["filename"]
    return "." in name and name.rsplit(".", 1)[-1].lower() == requirement.get("format")


def artifact_delivery_evidence(requirements: list[dict], verified_files: list[dict]) -> dict:
    """Compare explicit obligations with independently verified current-run files."""
    verified = [req for req in requirements if any(artifact_matches(req, file) for file in verified_files)]
    return {"expected": requirements, "verified": verified,
            "missing": [req for req in requirements if req not in verified]}
