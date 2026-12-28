"""Synthetic model routes, note budgets and Voicebox boundaries. No services."""
from dataclasses import replace
from itertools import product
from unittest.mock import Mock, patch

import pytest

from frontdeskagent import knowledge, llm
from frontdeskagent._knowledge_math import zmath_call
from frontdeskagent.config import load_config
from frontdeskagent.integrations import speak_with_voicebox
from frontdeskagent.prompts import chat_messages


def test_route_order_and_no_hosted_fallback_without_explicit_settings():
    for flags in product([False, True], repeat=4):
        expected = [i for i, flag in enumerate(flags) if flag]
        with patch.object(knowledge, "zmath_call", wraps=zmath_call) as call:
            assert list(llm._engine_order(list(flags))) == expected
            assert call.call_args_list[0].args == ("next_engine", list(map(int, flags)), -1)
        with patch.object(knowledge, "zmath_call", None):
            assert list(llm._engine_order(list(flags))) == expected
    with patch.object(knowledge, "zmath_call", return_value=3):
        assert list(llm._engine_order([True, False, False, False])) == []
    with pytest.raises(ValueError):
        zmath_call("next_engine", [1, 1, 1, 1], -2)


@pytest.mark.parametrize("seconds", [-1, 0, 2, 7, 8, 16, 20, 1000, 2**80])
def test_model_timeouts(seconds):
    cfg = replace(load_config(), llm_timeout_seconds=seconds)
    client = llm.AutoRouterClient(cfg)
    assert client.local_timeout_seconds == max(2, min(8, seconds))
    assert client.api_timeout_seconds == max(4, min(18, seconds))


def test_only_whole_notes_in_model_request_and_no_text_in_the_kernel():
    notes = [{"title": "A", "body": "x" * 5987}, {"title": "B", "body": "too large"}]
    cfg = replace(load_config(), llm_backend="ollama", ollama_url="http://127.0.0.1:1")
    with patch.object(knowledge, "zmath_call", wraps=zmath_call) as kernel, \
         patch.object(llm.requests, "post") as post:
        post.return_value.json.return_value = {"message": {"content": "Good morning."}}
        assert llm.build_client(cfg).reply("Visitor question", notes) == "Good morning."
        sent = post.call_args.kwargs["json"]["messages"]
        assert sent[1] == {"role": "user", "content": "Visitor question"}
        assert "x" * 5987 in sent[0]["content"] and "too large" not in sent[0]["content"]
        kernel.assert_called_once_with("note_mask", [6000, 22])
    notes[0]["body"] += "!"
    prompt = chat_messages(cfg, "Visitor", notes)[0]["content"]
    assert "too large" in prompt and "xxxx" not in prompt
    assert zmath_call("note_mask", [2999, 2999]) == 3
    assert zmath_call("note_mask", [3000, 2999]) == 1
    assert zmath_call("note_mask", [2**63 - 1, 100]) == 2


@pytest.mark.parametrize("text, expected", [
    ("a" * 5000, "a" * 5000),
    ("A complete sentence. " + "word " * 1010, "A complete sentence."),
    ("The total is 5.00 " + "b" * 5000, "The total is 5.00"),
    ("Hours " * 980, ("Hours " * 833).strip()),
    ("a" * 5001, None),
])
def test_spoken_boundary_and_single_request(monkeypatch, text, expected):
    cfg = replace(load_config(), voice_tts_provider="voicebox", voicebox_url="http://127.0.0.1:1")
    post = Mock()
    monkeypatch.setattr("frontdeskagent.integrations.requests.post", post)
    with patch.object(knowledge, "zmath_call", wraps=zmath_call) as kernel:
        result = speak_with_voicebox(cfg, text)
        assert kernel.call_args.args[0] == "spoken_end"
        assert all(type(x) is int for x in kernel.call_args.args[1:])
    if expected is None:
        post.assert_not_called()
        assert not result["spoken"]
    else:
        post.assert_called_once()
        assert post.call_args.kwargs["json"]["text"] == expected
        assert result["truncated"] == (len(text.strip()) > 5000)



def test_partial_update_and_oversize_note_do_not_leak_or_mask_runtime_errors():
    with patch.object(knowledge, "zmath_call", side_effect=ValueError("Unknown ZMath function")):
        messages = chat_messages(load_config(), "Question", [{"title": "Fee", "body": "x" * 6000}])
        assert "No complete note fits" in messages[0]["content"]
        assert "xxxx" not in messages[0]["content"]
        assert list(llm._engine_order([True, False, True, False])) == [0, 2]
    with patch.object(knowledge, "zmath_call", side_effect=ValueError("unexpected host fault")):
        with pytest.raises(ValueError, match="unexpected host fault"):
            knowledge.decision("note_mask", [7])
