from agent_platform.voice_presentation import spoken_text
from agent_platform.first_party_chat import ChatInput, _fingerprint


def test_speech_keeps_plain_answer():
    assert spoken_text("The result is 42. It is not verified.") == "The result is 42. It is not verified."


def test_speech_omits_display_markup_and_source_markers():
    answer = "**It is 8:19 PM.**【source0†text_truncated】 [Read more](https://example.com)"
    assert spoken_text(answer) == "It is 8:19 PM. Read more"


def test_code_only_answer_points_to_chat():
    assert spoken_text("```python\nprint(42)\n```") == "The details are in your chat."


def test_voice_fingerprint_is_distinct_but_default_text_is_unchanged():
    default = ChatInput(message="Hello")
    assert _fingerprint(default) == _fingerprint(ChatInput(message="Hello", interaction_modality="text"))
    assert _fingerprint(default) != _fingerprint(ChatInput(message="Hello", interaction_modality="voice"))
