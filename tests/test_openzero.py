"""Local routing tests. No model, outside network or customer records required."""
from dataclasses import replace
from unittest.mock import Mock

import pytest
import requests

from frontdeskagent import llm
from frontdeskagent.config import load_config, public_config
from frontdeskagent.openzero import send_openzero_event

FIT3 = "spectramind-q"
SMALL = "on-desk:1.7b"


def reply(payload, code=200):
    return Mock(status_code=code, ok=code == 200, json=lambda: payload)


@pytest.fixture
def desk(monkeypatch):
    cfg = replace(
        load_config(), llm_backend="auto", openzero_model="local", llm_timeout_seconds=20,
        openzero_llm_url="http://127.0.0.1:1024/desk/v1/chat/completions",
        openzero_webhook_url="http://127.0.0.1:1024/event",
        openzero_llm_api_key="fixture-chat", openzero_api_key="fixture-event",
        ollama_url="http://127.0.0.1:11434", llamacpp_url="http://127.0.0.1:8080/v1/chat/completions",
        openai_compat_url="", openai_compat_model="",
    )
    get, post = Mock(), Mock()
    monkeypatch.setattr(requests, "get", get)
    monkeypatch.setattr(requests, "post", post)
    post.return_value = reply({"choices": [{"message": {"content": "Open until five."}}]})
    return cfg, get, post


def listing(active, ready):
    return reply({"active_model": active, "recommended_model": next(iter(ready), ""),
                  "large_model": FIT3, "data": [{"id": k} for k in ready]})


def test_local_follows_active_node_without_eager_fallback_probes(desk):
    cfg, get, post = desk
    get.side_effect = [listing(FIT3, [SMALL, FIT3]), listing(SMALL, [FIT3, SMALL])]
    client = llm.build_client(cfg)
    for index, active in enumerate([FIT3, SMALL], 1):
        assert client.reply("What time do you close?", []) == "Open until five."
        assert get.call_count == post.call_count == index
        assert get.call_args.args == ("http://127.0.0.1:1024/desk/v1/models",)
        assert get.call_args.kwargs["headers"] == {"Authorization": "Bearer fixture-chat"}
        assert get.call_args.kwargs["allow_redirects"] is False
        assert "json" not in get.call_args.kwargs
        assert post.call_args.args == (cfg.openzero_llm_url,)
        assert post.call_args.kwargs["json"]["model"] == active
        assert post.call_args.kwargs["timeout"] == 8
        assert [m["role"] for m in post.call_args.kwargs["json"]["messages"]] == ["system", "user"]


@pytest.mark.parametrize("invalid", [
    listing(FIT3, [SMALL]), listing(FIT3, []), reply({}, 401), reply({}, 503),
    reply({"data": [None, {}, {"id": 1}]}), reply({"data": "missing"}), reply(None),
])
def test_unavailable_pinned_route_never_swaps_models(desk, invalid):
    cfg, get, post = desk
    cfg = replace(cfg, llm_backend="openzero", openzero_model=FIT3)
    get.return_value = invalid
    assert not llm.model_status(cfg)["ok"]
    result, failure = llm.safe_reply(llm.build_client(cfg), cfg, "Book next week", [])
    assert failure and "appointment request" in result
    post.assert_not_called()


def test_ready_pin_works_even_when_inactive(desk):
    cfg, get, post = desk
    get.return_value = listing(SMALL, [SMALL, FIT3])
    cfg = replace(cfg, llm_backend="openzero", openzero_model=FIT3)
    assert "Fit 3" in llm.model_status(cfg)["detail"]
    assert llm.build_client(cfg).reply("Hello", []) == "Open until five."
    assert post.call_args.kwargs["json"]["model"] == FIT3
    assert post.call_args.kwargs["timeout"] == cfg.llm_timeout_seconds


def test_offline_auto_uses_next_configured_route(desk):
    cfg, get, post = desk
    get.side_effect = [requests.Timeout(), reply({"models": []})]
    post.return_value = reply({"message": {"content": "Ollama answer"}})
    assert llm.build_client(cfg).reply("Hello", []) == "Ollama answer"
    assert post.call_count == 1 and post.call_args.args == (cfg.ollama_url + "/api/chat",)


@pytest.mark.parametrize("code", [404, 405])
def test_old_post_only_bridge(desk, code):
    cfg, get, post = desk
    get.return_value = reply({}, code)
    assert llm.build_client(cfg).reply("Hello", []) == "Open until five."
    assert post.call_args.kwargs["json"]["model"] == "local"


def test_chat_key_and_event_key_are_separate(desk):
    cfg, get, post = desk
    get.return_value = listing(SMALL, [SMALL])
    llm.build_client(cfg).reply("Hello", [])
    assert post.call_args.kwargs["headers"]["Authorization"] == "Bearer fixture-chat"
    post.return_value = Mock(status_code=200, text="ok")
    send_openzero_event(cfg, "test", {})
    assert post.call_args.kwargs["headers"]["Authorization"] == "Bearer fixture-event"
    assert "fixture-" not in str(public_config(cfg))


def test_error_details_do_not_reach_visitors(desk):
    cfg, get, post = desk
    cfg = replace(cfg, llm_backend="openzero")
    get.side_effect = requests.Timeout("unavailable private hostname")
    text, failure = llm.safe_reply(llm.build_client(cfg), cfg, "Book a visit", [])
    assert failure and "private hostname" not in text + failure
    post.assert_not_called()
