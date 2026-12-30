"""Local relevance ranking over the existing knowledge window."""
from __future__ import annotations

import re
from unicodedata import normalize

try:
    from ._knowledge_math import zmath_call
except ModuleNotFoundError as exc:
    if exc.name != __package__ + "._knowledge_math":
        raise
    zmath_call = None


_WORD = re.compile(r"[^\W_]+")
_FILLERS = frozenset(
    "a an the about and are can could do does for have how i is me my of our "
    "please tell that to what when where which with would you your".split()
)
MAX_TERMS = 48


def _words(text: str):
    for match in _WORD.finditer(normalize("NFKC", text).casefold()):
        yield match.group()


def _query_bits(query: str) -> dict[str, int]:
    bits = {}
    for word in _words(query[:4096]):
        if word in _FILLERS or word in bits or len(word) > 64:
            continue
        bits[word] = 1 << len(bits)
        if len(bits) == MAX_TERMS:
            break
    return bits


def _mask(text: str, bits: dict[str, int], covered: int = 0) -> int:
    full = (1 << len(bits)) - 1
    if covered == full:
        return 0
    mask = 0
    for word in _words(text):
        mask |= bits.get(word, 0)
        if (mask | covered) == full:
            break
    return mask


def relevance(count: int, title: int, tags: int, body: int) -> int:
    """One point per term. Title and additional tag matches break ties."""
    if zmath_call is not None:
        return zmath_call("relevance", count, title, tags, body)
    # Source-only deployments missing the generated module keep the same
    # strict bounds and ranking. No shell, service or dependency lookup.
    if (type(count) is not int or not 1 <= count <= MAX_TERMS
            or any(type(x) is not int or not 0 <= x < 1 << count for x in (title, tags, body))):
        raise ValueError("Invalid knowledge term mask")
    return ((title | tags | body).bit_count() << 12) + (title.bit_count() << 6) + (tags & ~title).bit_count()


def _title_phrase(title: str, query: tuple[str, ...]) -> bool:
    # Ignore conversational fillers. Preserve order and require contiguous whole words.
    title_words = tuple(w for w in _words(title[:512]) if w not in _FILLERS)
    width = len(query)
    return any(title_words[i:i + width] == query for i in range(len(title_words) - width + 1))


def ranked_notes(query: str, items: list[dict], limit: int) -> list[dict]:
    bits = _query_bits(query)
    if not bits or limit <= 0:
        return []
    scored = []
    for item in items:
        title = _mask(item["title"], bits)
        tags = _mask(item["tags"], bits, title)
        body = _mask(item["body"], bits, title | tags)
        if title or tags or body:
            scored.append((relevance(len(bits), title, tags, body), item))
    # Only pay for phrase disambiguation on tied multi-word results.
    if len(bits) > 1 and len(scored) > 1:
        from collections import Counter
        groups = Counter(score for score, _ in scored)
        terms = tuple(bits)
        ordered = []
        for score, item in scored:
            phrase = int(groups[score] > 1 and _title_phrase(item["title"], terms))
            priority = decision("phrase_rank", score, phrase)
            ordered.append((2 * score + phrase if priority is None else priority, item))
        scored = ordered
    # Stable order preserves the database's newest-first tie break.
    scored.sort(key=lambda pair: pair[0], reverse=True)
    return [item for _, item in scored[:limit]]


def decision(name: str, *numbers) -> int | None:
    """During an in-place update an old or absent host can lack a new rule."""
    if zmath_call is not None:
        try:
            return zmath_call(name, *numbers)
        except ValueError as exc:
            if str(exc) != "Unknown ZMath function":
                raise
    return None
