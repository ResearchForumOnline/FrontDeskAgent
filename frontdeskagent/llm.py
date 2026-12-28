from __future__ import annotations

import json
import re
from typing import Iterator, Protocol
from urllib.parse import urlparse

import requests

from . import knowledge as local_math
from .config import AppConfig
from .intake import detect_urgency
from .prompts import chat_messages


class LLMClient(Protocol):
    def reply(self, user_text: str, knowledge: list[dict]) -> str:
        ...


class RuleBasedClient:
    def __init__(self, config: AppConfig):
        self.config = config

    def reply(self, user_text: str, knowledge: list[dict]) -> str:
        urgency = detect_urgency(user_text)
        greeting = f"Thanks for contacting {self.config.business_name}."
        if urgency == "urgent":
            return (
                f"{greeting} This sounds urgent, so I will capture the key details for fast handoff. "
                "Please send your name, best phone number, location or postcode, and what is happening right now."
            )
        if "book" in user_text.lower() or "appointment" in user_text.lower():
            return (
                f"{greeting} I can log an appointment request. What day or time works best, "
                "and what should the team prepare for?"
            )
        if knowledge:
            return (
                f"{greeting} I found relevant business notes. Please share your name, phone number, "
                "reason for contacting us, and your preferred time for a reply."
            )
        return (
            f"{greeting} I can help capture the enquiry and route it to the right person. "
            "What is your name, best contact number, and what do you need help with?"
        )


class OllamaClient:
    def __init__(self, config: AppConfig, timeout_seconds: int | None = None):
        self.config = config
        self.timeout_seconds = timeout_seconds or config.llm_timeout_seconds

    def reply(self, user_text: str, knowledge: list[dict]) -> str:
        messages = chat_messages(self.config, user_text, knowledge)
        response = requests.post(
            f"{self.config.ollama_url}/api/chat",
            json={"model": self.config.ollama_model, "messages": messages, "stream": False},
            timeout=self.timeout_seconds,
        )
        response.raise_for_status()
        data = response.json()
        return data.get("message", {}).get("content", "").strip() or RuleBasedClient(self.config).reply(user_text, knowledge)


class OpenAICompatibleClient:
    def __init__(self, config: AppConfig, url: str, model: str, api_key: str = "", timeout_seconds: int | None = None):
        self.config = config
        self.url = url
        self.model = model or "local"
        self.api_key = api_key
        self.timeout_seconds = timeout_seconds or config.llm_timeout_seconds

    def reply(self, user_text: str, knowledge: list[dict]) -> str:
        headers = {"Content-Type": "application/json"}
        if self.api_key:
            headers["Authorization"] = f"Bearer {self.api_key}"
        response = requests.post(
            self.url,
            headers=headers,
            json={"model": self.model, "messages": chat_messages(self.config, user_text, knowledge), "temperature": 0.3},
            timeout=self.timeout_seconds,
        )
        response.raise_for_status()
        data = response.json()
        return data.get("choices", [{}])[0].get("message", {}).get("content", "").strip() or RuleBasedClient(self.config).reply(user_text, knowledge)


class OpenZeroClient:
    """Resolve 'local' against the node for each turn without retaining visitor data."""

    def __init__(self, config: AppConfig, timeout_seconds: int | None = None):
        self.config = config
        self.url = config.openzero_llm_url
        self.key = config.openzero_llm_api_key or config.openzero_api_key
        self.timeout = timeout_seconds or config.llm_timeout_seconds

    def _selection(self) -> tuple[str, bool]:
        """Return a model ID and whether model availability was verified."""
        pin = self.config.openzero_model.strip() or "local"
        parsed = urlparse(self.url)
        path = parsed.path.rstrip("/")
        if not self.url:
            raise ValueError("OpenZero URL is not configured")
        if not path.endswith("/chat/completions"):
            # Custom bridges may only implement POST.
            return pin, False
        endpoint = parsed._replace(path=path.removesuffix("/chat/completions") + "/models", fragment="")
        headers = {"Authorization": f"Bearer {self.key}"} if self.key else {}
        response = requests.get(endpoint.geturl(), headers=headers, timeout=2, allow_redirects=False)
        if response.status_code in (404, 405):
            return pin, False
        if response.status_code != 200:
            raise ValueError("OpenZero model list is unavailable")
        payload = response.json()
        if not isinstance(payload, dict) or not isinstance(payload.get("data"), list):
            raise ValueError("Unexpected OpenZero model list")
        ids = {
            row["id"] for row in payload["data"]
            if isinstance(row, dict) and isinstance(row.get("id"), str) and row["id"].strip()
        }
        if pin == "local":
            # An offline active model must not silently become a different model.
            pin = payload.get("active_model") or payload.get("recommended_model") or pin
        if pin not in ids:
            raise ValueError("The selected OpenZero model is not ready")
        return pin, True

    def reply(self, user_text: str, knowledge: list[dict]) -> str:
        model, _ = self._selection()
        client = OpenAICompatibleClient(self.config, self.url, model, self.key, self.timeout)
        return client.reply(user_text, knowledge)

    def status(self) -> dict:
        try:
            model, verified = self._selection()
        except (ValueError, TypeError, requests.RequestException):
            return {"backend": "openzero", "ok": False, "detail": "Check OpenZero API access and model availability"}
        detail = ("SpectraMind Q ZChip Fit 3" if model == "spectramind-q" else "Local model listed")
        if not verified:
            detail = "Custom bridge configured, model status unknown"
        return {"backend": "openzero", "ok": verified, "detail": detail}


def _engine_order(enabled: list[bool]) -> Iterator[int]:
    # No generated result is allowed to enable a disabled route. Resolve
    # only the next candidate, even when the optional host is unavailable.
    flags = [int(bool(item)) for item in enabled]
    previous = -1
    while previous < 3:
        candidate = local_math.decision("next_engine", flags, previous)
        if candidate is None:
            candidate = next((i for i, valid in enumerate(flags) if i > previous and valid), 4)
        if not previous < candidate < 4 or not flags[candidate]:
            return
        yield candidate
        previous = candidate


class AutoRouterClient:
    """Prefer self-hosted AI routes and keep paid APIs as an explicit fallback."""

    def __init__(self, config: AppConfig):
        self.config = config
        seconds = max(-1, min(2**31 - 1, config.llm_timeout_seconds))
        self.local_timeout_seconds = local_math.decision("auto_timeout", seconds, 0) or max(2, min(seconds, 8))
        self.api_timeout_seconds = local_math.decision("auto_timeout", seconds, 1) or max(4, min(seconds, 18))

    def reply(self, user_text: str, knowledge: list[dict]) -> str:
        for _name, client in self._clients():
            try:
                return client.reply(user_text, knowledge)
            except Exception:
                continue
        return RuleBasedClient(self.config).reply(user_text, knowledge)

    def _clients(self) -> Iterator[tuple[str, LLMClient]]:
        # Resolve only the next candidate. Healthy nodes need no fallback probes.
        cfg = self.config
        enabled = [bool(cfg.openzero_llm_url), bool(cfg.ollama_url), bool(cfg.llamacpp_url),
                   bool(cfg.openai_compat_url and cfg.openai_compat_model)]
        for route in _engine_order(enabled):
            if route == 0:
                yield "openzero", OpenZeroClient(cfg, self.local_timeout_seconds)
            elif route == 1 and _ollama_reachable(cfg.ollama_url):
                yield "ollama", OllamaClient(cfg, self.local_timeout_seconds)
            elif route == 2 and _endpoint_reachable(cfg.llamacpp_url):
                yield "llamacpp", OpenAICompatibleClient(
                    cfg, cfg.llamacpp_url, cfg.openai_compat_model or cfg.ollama_model,
                    timeout_seconds=self.local_timeout_seconds,
                )
            elif route == 3:
                yield "openai_compat", OpenAICompatibleClient(
                    cfg, cfg.openai_compat_url, cfg.openai_compat_model,
                    cfg.openai_compat_api_key, self.api_timeout_seconds,
                )


def build_client(config: AppConfig) -> LLMClient:
    if config.llm_backend == "auto":
        return AutoRouterClient(config)
    if config.llm_backend == "ollama":
        return OllamaClient(config)
    if config.llm_backend == "llamacpp":
        return OpenAICompatibleClient(config, config.llamacpp_url, config.openai_compat_model or config.ollama_model)
    if config.llm_backend == "openai_compat":
        return OpenAICompatibleClient(
            config,
            config.openai_compat_url,
            config.openai_compat_model,
            config.openai_compat_api_key,
        )
    if config.llm_backend == "openzero":
        return OpenZeroClient(config)
    return RuleBasedClient(config)


_SOFT_GAPS = (" ", "\n", "\r\n")
_PAIRS = ((0, 1), (0, 2), (1, 3), (0, 3), (1, 4), (2, 5))
_INTENTIONAL_COPIES = re.compile(
    r"\b(?:say|read|write|repeat|print)\b[^.!?\n]{0,120}?"
    r"\b(?:twice|thrice|(?:\d{1,3}|two|three|four|five|several)\s+times|verbatim)\b",
    re.IGNORECASE,
)


def _ordinary(sentence: str) -> bool:
    if not (sentence and sentence[0].isalpha() and sentence[-1] in ".!?"
            and all(c.isalpha() or c in " ,’-'" for c in sentence[:-1])):
        return False
    size, words = len(sentence), len(sentence.split())
    if local_math.zmath_call is None:
        return 18 <= size <= 280 and words >= 4
    return bool(local_math.zmath_call("prose_size", size, words))


def _echo_width(tail: list[tuple[str, str, bool]]) -> int:
    """Receive the last six (gap, sentence, eligible) triples, newest first."""
    if local_math.zmath_call is None:
        # Source-only installation. Match the two adjacent groups directly.
        for width in range(1, 4):
            group = tail[:2 * width]
            if (len(group) == 2 * width and all(part[2] for part in group)
                    and all(part[0] in _SOFT_GAPS for part in group[:-1])
                    and all(group[i][1] == group[i + width][1] for i in range(width))):
                return width
        return 0
    equal = sum(1 << bit for bit, (i, j) in enumerate(_PAIRS)
                if j < len(tail) and tail[i][1] == tail[j][1])
    if not equal:
        return 0
    plain = sum(1 << i for i, part in enumerate(tail) if part[2])
    joined = sum(1 << i for i, part in enumerate(tail[:-1]) if part[0] in _SOFT_GAPS)
    return local_math.zmath_call("echo_width", plain, joined, equal)


def _collapse_echoes(reply: str) -> str:
    """Keep one copy of an adjacent one-, two- or three-sentence echo."""
    if len(reply) > 16384:
        return reply
    pieces = re.split(r"(?<=[.!?])(\s+)", reply)
    if len(pieces) < 3:
        return reply
    kept = [("", pieces[0], _ordinary(pieces[0]))]
    for gap, sentence in zip(pieces[1::2], pieces[2::2]):
        eligible = _ordinary(sentence)
        kept.append((gap, sentence, eligible))
        if eligible and gap in _SOFT_GAPS:
            width = _echo_width(kept[-6:][::-1])
            if width:
                del kept[-width:]
    return "".join(gap + sentence for gap, sentence, _ in kept)


def safe_reply(client: LLMClient, config: AppConfig, user_text: str, knowledge: list[dict]) -> tuple[str, str | None]:
    try:
        reply = client.reply(user_text, knowledge)
        if not isinstance(reply, str) or not reply.strip():
            raise ValueError("No text reply")
    except Exception:
        fallback = RuleBasedClient(config).reply(user_text, knowledge)
        return fallback, "Model unavailable. Used the built-in receptionist."
    # A visitor can ask for a reminder or spoken instructions twice.
    # Check only the request, never the business notes or a previous turn.
    if _INTENTIONAL_COPIES.search(user_text):
        return reply, None
    try:
        return _collapse_echoes(reply), None
    except ValueError:
        # An older generated module may lack the new functions during an
        # upgrade. Never discard a valid reply or contact the model again.
        return reply, None


def model_status(config: AppConfig) -> dict:
    if config.llm_backend == "auto":
        routes = [
            OpenZeroClient(config).status(),
            _route_status("ollama", f"{config.ollama_url}/api/tags", f"Ollama model {config.ollama_model}"),
            _route_status("llamacpp", config.llamacpp_url, "local llama.cpp OpenAI-compatible server"),
            {
                "backend": "openai_compat",
                "ok": bool(config.openai_compat_url and config.openai_compat_model),
                "detail": "configured hosted/API fallback" if config.openai_compat_url and config.openai_compat_model else "not configured",
            },
            {"backend": "rules", "ok": True, "detail": "built-in no-model fallback"},
        ]
        selected = next(_engine_order([route["ok"] for route in routes[:4]]), 4)
        ready = routes[selected]["backend"]
        return {"backend": "auto", "ok": True, "detail": f"Ready route: {ready}", "routes": routes}
    if config.llm_backend == "ollama":
        try:
            response = requests.get(f"{config.ollama_url}/api/tags", timeout=3)
            return {"backend": "ollama", "ok": response.ok, "detail": response.text[:300]}
        except Exception as exc:
            return {"backend": "ollama", "ok": False, "detail": str(exc)}
    if config.llm_backend == "openzero":
        return OpenZeroClient(config).status()
    if config.llm_backend in {"llamacpp", "openai_compat"}:
        return {"backend": config.llm_backend, "ok": True, "detail": "OpenAI-compatible endpoint configured"}
    return {"backend": "rules", "ok": True, "detail": "No model required"}


def compact_json(data: dict) -> str:
    return json.dumps(data, ensure_ascii=True, sort_keys=True)


def _endpoint_reachable(url: str) -> bool:
    root = _root_url(url)
    if not root:
        return False
    try:
        response = requests.get(root, timeout=1.5)
        return response.status_code < 500
    except Exception:
        return False


def _ollama_reachable(url: str) -> bool:
    try:
        response = requests.get(f"{url.rstrip('/')}/api/tags", timeout=1.5)
        return response.ok
    except Exception:
        return False


def _route_status(name: str, url: str, detail: str) -> dict:
    if not url:
        return {"backend": name, "ok": False, "detail": "not configured"}
    ok = _ollama_reachable(url.removesuffix("/api/tags")) if name == "ollama" else _endpoint_reachable(url)
    return {"backend": name, "ok": ok, "detail": detail if ok else "not reachable yet"}


def _root_url(url: str) -> str:
    parsed = urlparse(url)
    if not parsed.scheme or not parsed.netloc:
        return ""
    return f"{parsed.scheme}://{parsed.netloc}"
