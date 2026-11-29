"""Speech-only projection of a committed answer; never modifies chat evidence."""
import re

_FALLBACK = "The details are in your chat."

def spoken_text(answer: str) -> str:
    """Remove common display-only syntax without inventing or summarizing facts."""
    text = re.sub(r"(?ms)^\s*(?:\x60{3,}|~{3,}).*?^\s*(?:\x60{3,}|~{3,})[^\n]*", " ", answer)
    text = re.sub(r"(?m)^\s*\|.*$", " ", text)
    text = re.sub(r"【[^】\n]*】", " ", text)
    text = re.sub(r"\[(?:source|citation)\s*\d+[^\]\n]*\]", " ", text, flags=re.I)
    text = re.sub(r"!?\[([^\]\n]*)\]\((?:https?://|sandbox:)[^)\n]*\)", r"\1", text)
    text = re.sub(r"https?://[^\s<>]+", " ", text)
    text = re.sub(r"(?m)^\s{0,3}(?:#{1,6}\s+|[-*+]\s+|\d+\.\s+|>\s*)", "", text)
    text = re.sub(r"(\*\*|__|\x60)", "", text)
    return " ".join(text.split()) or _FALLBACK


def speech_phrases(answer: str, max_chars: int = 180):
    """Yield sentence-sized text chunks, preserving all words and punctuation."""
    text=spoken_text(answer)
    while text:
        if len(text)<=max_chars:
            yield text
            return
        candidate=text[:max_chars+1]
        stops=list(re.finditer(r"[.!?;:](?:\s|$)",candidate))
        end=stops[-1].start()+1 if stops else candidate.rfind(" ")
        if end<=0:
            end=max_chars
        yield text[:end].rstrip()+" "
        text=text[end:].lstrip()


async def speech_input(answer: str):
    for phrase in speech_phrases(answer):
        yield phrase
