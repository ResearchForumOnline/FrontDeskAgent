from unittest.mock import Mock, patch

import pytest

from frontdeskagent import knowledge
from frontdeskagent._knowledge_math import zmath_call
from frontdeskagent.llm import _collapse_echoes, safe_reply


A = "I can pass on your message."
B = "Which day would you prefer?"
C = "Would you like a morning appointment?"
D = "You can also leave a note."


@pytest.mark.parametrize("request_text,keep", [
    ("Please read the instructions twice.", True),
    ("Say the message three times for me.", True),
    ("Please repeat the reminder verbatim.", True),
    ("My appointment moved twice.", False),
    ("Could you read this? Our meeting moved twice.", False),
])
def test_explicit_copies_are_preserved_for_this_request_only(request_text, keep):
    model = Mock()
    block = A + " " + B
    model.reply.return_value = block + " " + block
    assert safe_reply(model, None, request_text, [])[0] == (model.reply.return_value if keep else block)
    assert safe_reply(model, None, "What are your hours?", []) == (block, None)
    assert model.reply.call_count == 2


@pytest.mark.parametrize("block", [A, A + " " + B, A + "\n" + B + "\r\n" + C])
@pytest.mark.parametrize("separator", [" ", "\n", "\r\n"])
def test_adjacent_loops_keep_the_first_block_and_distinct_followup(block, separator):
    reply = separator.join([block] * 4) + "\n\n" + D
    expected = block + "\n\n" + D
    assert _collapse_echoes(reply) == expected
    with patch.object(knowledge, "zmath_call", None):
        assert _collapse_echoes(reply) == expected


@pytest.mark.parametrize("text", [
    " ".join([A, B, A, C]),
    " ".join([A, B, C, A, B, D]),
    " ".join([A, B, C, D] * 2),
    " ".join([A, B]) + "\n\n" + " ".join([A, B]),
    " ".join([A, B]) + "  " + " ".join([A, B]),
    " ".join([A, B]) + "\t" + " ".join([A, B]),
    " ".join([A, "The price is £50."] * 2),
    " ".join([A, "I can offer an appointment at 10."] * 2),
    " ".join([A, "The desk is closed.", A, "The desk is not closed."]),
    " ".join([A, '"This is a quoted sentence."'] * 2),
    " ".join([A, "Wait!"] * 2),
    " ".join([A, "- Please leave your preferred number."] * 2),
    " ".join([A, B] * 2) + " " * 16384,
])
def test_preserve_distinct_or_structured_content(text):
    assert _collapse_echoes(text) == text
    with patch.object(knowledge, "zmath_call", None):
        assert _collapse_echoes(text) == text


def test_zmath_eligibility_boundaries_and_malformed_masks():
    for chars in [0, 17, 18, 280, 281, 16384]:
        for words in [0, 3, 4, 5]:
            assert zmath_call("prose_size", chars, words) == int(18 <= chars <= 280 and words >= 4)
    for invalid in [(-1, 0, 0), (64, 0, 0), (0, 32, 0), (0, 0, 64), (0.5, 0, 0)]:
        with pytest.raises(ValueError):
            zmath_call("echo_width", *invalid)


def test_visitor_text_never_reaches_the_integer_kernel():
    message = " ".join([A, B, A, B, D])
    with patch.object(knowledge, "zmath_call", wraps=zmath_call) as call:
        assert _collapse_echoes(message) == " ".join([A, B, D])
    assert any(c.args[0] == "echo_width" for c in call.call_args_list)
    assert all(type(i) is int for c in call.call_args_list for i in c.args[1:])


def test_old_generated_module_does_not_suppress_a_valid_reply_or_retry_the_provider():
    model = Mock()
    model.reply.return_value = A + " " + B
    with patch.object(knowledge, "zmath_call", side_effect=ValueError("Unknown ZMath function")):
        assert safe_reply(model, None, "Hours?", []) == (model.reply.return_value, None)
    model.reply.assert_called_once()
