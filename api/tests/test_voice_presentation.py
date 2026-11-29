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


def test_incremental_phrase_buffer_and_fast_path():
    from agent_platform.voice_presentation import PhraseBuffer, permits_provisional_speech
    b=PhraseBuffer()
    assert b.push("Hello th")==[]
    assert b.push("ere! How")==["Hello there!"]
    assert b.push(" are you?")==[" How are you?"]
    assert b.finish()==""
    assert permits_provisional_speech("How are you?")
    assert not permits_provisional_speech("Send this email")
    assert not permits_provisional_speech("What is the weather?")


def test_compaction_preserves_active_tool_pair():
    from langchain_core.messages import HumanMessage, AIMessage, ToolMessage
    from agent_platform.progress_guard import compact_model_history
    old_user=HumanMessage(content="Old question")
    old_call=AIMessage(content="",tool_calls=[{"id":"old","name":"read_file","args":{}}])
    old_tool=ToolMessage(content="x"*1000,tool_call_id="old")
    old_answer=AIMessage(content="Old answer")
    user=HumanMessage(content="Current question")
    call=AIMessage(content="",tool_calls=[{"id":"now","name":"read_file","args":{}}])
    result=ToolMessage(content="Current result",tool_call_id="now")
    original=[old_user,old_call,old_tool,old_answer,user,call,result]
    compacted=compact_model_history(original,target_count=5,target_chars=500)
    assert compacted==[old_user,old_answer,user,call,result]
    assert len(original)==7
