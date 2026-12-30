from importlib.resources import files
from itertools import product
from random import Random
from types import SimpleNamespace
from unittest.mock import patch

import pytest

from frontdeskagent import knowledge
from frontdeskagent._knowledge_math import zmath_call
from frontdeskagent.db import Database
from frontdeskagent.llm import safe_reply


def test_multiword_title_tie_break_preserves_coverage_and_fallback():
    inverted = dict(title="Refund for booking", body="", tags="")
    phrase = dict(title="Booking refund", body="", tags="")
    most = dict(title="Refund for booking", body="Monday", tags="")
    for host in (zmath_call, None):
        with patch.object(knowledge, "zmath_call", host):
            assert knowledge.ranked_notes("booking refund", [inverted, phrase], 2) == [phrase, inverted]
            assert knowledge.ranked_notes("booking refund Monday", [phrase, most], 2) == [most, phrase]
            assert knowledge.ranked_notes("booking refund", [phrase, dict(phrase, body="old")], 1) == [phrase]


def test_runtime_files_are_available_to_the_package():
    package = files("frontdeskagent")
    for name in ("_knowledge_math.py", "knowledge.zm", "templates/dashboard.html",
                 "templates/base.html", "static/app.css", "static/app.js"):
        assert package.joinpath(name).is_file()


def test_rank_matches_sets_for_overlapping_fields_and_high_bits():
    cases = []
    for size in (1, 2, 3):
        cases.extend((size, *masks) for masks in product(range(1 << size), repeat=3))
    rng = Random(82931)
    for size in (4, 10, 31, 32, 47, 48):
        cases.append((size, (1 << size) - 1, 0, 1 << (size - 1)))
        cases.extend((size, *(rng.getrandbits(size) for _ in range(3))) for _ in range(64))
    for size, title, tags, body in cases:
        t, g, b = [{i for i in range(size) if mask & (1 << i)} for mask in (title, tags, body)]
        expected = (len(t | g | b), len(t), len(g - t))
        value = knowledge.relevance(size, title, tags, body)
        assert (value // 4096, value // 64 % 64, value % 64) == expected
        with patch.object(knowledge, "zmath_call", None):
            assert knowledge.relevance(size, title, tags, body) == value


@pytest.mark.parametrize("values", [
    (0, 0, 0, 0), (49, 0, 0, 0), (-1, 0, 0, 0), (True, 1, 0, 0),
    (3, -1, 0, 0), (3, 0, -2, 0), (3, 0, 1, -1), (3, 8, 0, 0),
    (48, 0, 1 << 48, 1), (3, 0, 1, 8), (3, 0, 0, 1 << 63), (3, 1.0, 2, 4),
])
def test_invalid_masks_and_counts_fail_in_both_implementations(values):
    with pytest.raises(ValueError):
        zmath_call("relevance", *values)
    with patch.object(knowledge, "zmath_call", None), pytest.raises(ValueError):
        knowledge.relevance(*values)


def test_knowledge_matches_words_without_duplicate_votes(tmp_path):
    db = Database(str(tmp_path / "knowledge.sqlite"))
    db.add_knowledge("Parking", "Accessible bays behind reception.")
    db.add_knowledge("Hours", "Opening times vary.")
    db.add_knowledge("Membership card", "Bring your card.")
    db.add_knowledge("Menu", "Crème brûlée is available.", "desserts")
    assert [i["title"] for i in db.search_knowledge("Where is your PARKING?")] == ["Parking"]
    assert not db.search_knowledge("car")
    assert not db.search_knowledge("the and where?")
    assert db.search_knowledge("Cre\u0300me bru\u0302le\u0301e!")[0]["title"] == "Menu"
    assert [i["title"] for i in db.search_knowledge("parking " * 5 + "opening times")] == ["Hours", "Parking"]


def test_ties_use_title_then_tags_then_newest_with_original_notes(tmp_path):
    db = Database(str(tmp_path / "knowledge.sqlite"))
    db.add_knowledge("Parking", "First")
    db.add_knowledge("Parking", "Second")
    db.add_knowledge("Facilities", "Tagged", "Parking")
    db.add_knowledge("Access", "Parking is nearby")
    assert [i["body"] for i in db.search_knowledge("parking?")] == [
        "Second", "First", "Tagged", "Parking is nearby"
    ]
    assert len(db.search_knowledge("parking?", limit=2)) == 2
    assert not db.search_knowledge("parking?", limit=0)
    assert len(db.list_knowledge()) == 4


def test_search_passes_bounded_integer_masks_only():
    query = " ".join(f"word{i}" for i in range(80))
    match = dict(title="word47", body="Private note", tags="word1")
    late = dict(title="word48", body="", tags="")
    with patch.object(knowledge, "zmath_call", wraps=zmath_call) as embedded:
        assert knowledge.ranked_notes(query, [late, match], 5) == [match]
    embedded.assert_called_once_with("relevance", 48, 1 << 47, 2, 0)


def test_remove_only_adjacent_plain_sentence_echoes_in_one_reply():
    first = "Which day would you prefer?"
    followup = "Would you prefer a morning slot?"
    value = first + " " + first + "\n" + first + " " + followup
    client = SimpleNamespace(reply=lambda *_: value)
    for _ in range(2):
        assert safe_reply(client, None, "question", []) == (first + " " + followup, None)


@pytest.mark.parametrize("reply", [
    "I can offer Monday at 10. I can offer Monday at 11.",
    "I can offer Monday at 10. I can offer Monday at 10.",
    "The total would be £10. The total would be £20.",
    "The desk is open today. The desk is not open today.",
    "Wait! Wait!",
    "Which day would you prefer? I can check. Which day would you prefer?",
    "- What time would you like?\n- What time would you like?",
    "Which day would you prefer?\n\nWhich day would you prefer?",
])
def test_preserve_distinct_data_and_structured_or_emphatic_repetition(reply):
    client = SimpleNamespace(reply=lambda *_: reply)
    assert safe_reply(client, None, "question", []) == (reply, None)
