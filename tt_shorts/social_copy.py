"""Pack-driven social caption builder for every brand.

Format:
    📰 <kicker> · <category>   badge line, one emoji
    <HEADLINE>                 Georgian Mtavruli capitals (<= UPPER_MAX chars)
    <lede>                     opening sentences
    🔗 სრული სტატია (<mark>): <url>
    #tags                      pack hashtags first, then category, up to HASHTAG_LIMIT
"""
from __future__ import annotations

import os
import re
import sys

from tt_shorts import brand as packs

HASHTAG_LIMIT = 10
# A headline longer than this reads as a wall in capitals: the eye loses the words.
UPPER_MAX = 96

_BADGE_EMOJI = {"photo": "📰", "video": "🎬"}
_KAEASY_CACHE: dict[str, tuple[object | None, object | None]] = {}


def clean(text: str) -> str:
    """Collapse whitespace and replace em/en dashes with hyphens."""
    return re.sub(r"[\u2013\u2014]", "-", " ".join((text or "").split()))


def mtavruli(text: str) -> str:
    """Georgian capitals (Mtavruli, U+1C90..). Latin and digits pass through untouched."""
    out = []
    for ch in text or "":
        code = ord(ch)
        out.append(chr(code + 0xBC0) if 0x10D0 <= code <= 0x10FF else ch)
    return "".join(out)


def headline(title: str) -> str:
    """Headlines in Mtavruli when short enough to stay legible."""
    t = clean(title)
    return mtavruli(t) if len(t) <= UPPER_MAX else t


def category_label(category: str | None, *, brand=None) -> str | None:
    """Resolve a category key against the brand pack's categories map."""
    if not category:
        return None
    b = brand if isinstance(brand, dict) else packs.load(brand)
    return (b.get("categories") or {}).get(category) or category


def hashtags(category_ka: str | None = None, extra: list[str] | None = None,
             *, brand=None, category: str | None = None) -> list[str]:
    """Up to ten hashtags from the pack's social config, followed by category and extras."""
    b, soc = packs.require_social(brand)
    tags: list[str] = list(soc.get("hashtags") or b["package"]["hashtags"])
    cat_label = category_ka or (b["categories"].get(category) if category else None)
    if cat_label:
        tag = "#" + re.sub(r"\s+", "", cat_label)
        if tag not in tags:
            tags.append(tag)
    for t in extra or []:
        t = t if t.startswith("#") else "#" + t
        if t not in tags:
            tags.append(t)
    return tags[:HASHTAG_LIMIT]


def same_text(a: str, b: str) -> bool:
    """Equal apart from case, spacing and the punctuation at the ends: a lede that only repeats the title."""
    def norm(t: str) -> str:
        return re.sub(r"[\s\W_]+", " ", clean(t), flags=re.UNICODE).strip().casefold()
    return bool(norm(a)) and norm(a) == norm(b)


def without_title(summary: str, title: str) -> str:
    """The summary minus a first sentence that only repeats the title (fb_news 48025 and 47924 posted the
    headline twice). Equal to the title: "". Title plus more: the more."""
    s = clean(summary)
    parts = re.split(r"(?<=[.!?])\s+", s, maxsplit=1)
    if parts and same_text(parts[0], title):
        return parts[1] if len(parts) > 1 else ""
    return s


def _summary_line(summary: str, limit: int) -> str:
    s = clean(summary)
    if not s:
        return ""
    if len(s) <= limit:
        return s
    cut = s[:limit]
    dot = cut.rfind(". ")
    if dot >= 40:
        return cut[:dot + 1]
    space = cut.rfind(" ")
    return (cut[:space] if space > 40 else cut).rstrip(",;:") + "…"


def first_sentences(text: str, limit: int = 300) -> str:
    """Opening of a story as whole sentences, capped cleanly at a word boundary."""
    s = clean(text)
    if not s:
        return ""
    if len(s) <= limit:
        return s
    out = ""
    for sentence in re.split(r"(?<=[.!?])\s+", s):
        candidate = (out + " " + sentence).strip()
        if len(candidate) > limit:
            break
        out = candidate
        if out.count(".") >= 2:
            break
    if out:
        return out
    space = s[:limit].rfind(" ")
    return (s[:space] if space > 40 else s[:limit]).rstrip(",;:") + "…"


DEFAULT_PLUGINS = "/root/.hermes/shared-plugins"


class Blocked(Exception):
    """A text must not go public: KAeasy found strict errors that `ka_fix` could not repair, or KAeasy could
    not be asked at all (`GateError`). The caller holds the post, quarantines it (`tt_shorts.quarantine.hold`)
    and moves on. `text` is the text after ka_fix, `findings` the blocking findings as dicts, `reasons` one
    short string each, `version` the KAeasy that judged it, `field` the part of a caption (title, summary)."""

    def __init__(self, text: str, findings: list, reasons: list, version: str | None = None,
                 field: str | None = None):
        super().__init__("blocked by KAeasy" + (f" ({field})" if field else "") + ": " + "; ".join(reasons[:4]))
        self.text, self.findings, self.reasons, self.version, self.field = text, findings, reasons, version, field


class GateError(Blocked):
    """KAeasy did not import or did not run. Fail-closed: until 2026-12-15 this silently passed the text
    (audit P0-3). It is a Blocked, so every caller that holds on Blocked holds on this too."""

    def __init__(self, text: str, why: str, field: str | None = None):
        super().__init__(text, [], [f"gate_error: {why}"], None, field)


def _kaeasy_mods(plugins_dir: str | None):
    """(kaeasy.fix, kaeasy.lint), or GateError. A failure is not cached: the next call tries again."""
    parent = os.environ.get("KAEASY_DIR")
    if parent:
        p = os.path.dirname(os.path.abspath(parent))
    else:
        p = plugins_dir or DEFAULT_PLUGINS
    if p in _KAEASY_CACHE:
        return _KAEASY_CACHE[p]
    if p and p not in sys.path:
        sys.path.insert(0, p)
    try:
        from kaeasy import fix as ka_fix_mod
        from kaeasy import lint as ka_lint_mod
    except Exception as e:  # noqa: BLE001 - any import failure means the gate cannot run
        raise GateError("", f"kaeasy import failed from {p!r}: {type(e).__name__}: {str(e)[:160]}") from e
    _KAEASY_CACHE[p] = (ka_fix_mod, ka_lint_mod)
    return _KAEASY_CACHE[p]


def _as_dict(f) -> dict:
    return f.as_dict() if hasattr(f, "as_dict") else dict(f)


def _count(outcome: str, channel: str | None, reasons: list | None = None) -> None:
    """Tell KAeasy's statistics what the gate decided. A counter must never break a gate: every failure
    here is swallowed, and an older KAeasy without `stats` simply counts nothing."""
    try:
        from kaeasy import stats as ka_stats
        ka_stats.record_gate(outcome, channel, reasons)
    except Exception:  # noqa: BLE001
        pass


def guard(text: str, mode: str = "social", *, plugins_dir: str | None = None, brand=None,
          block: bool = True, field: str | None = None, channel: str | None = None) -> tuple[str, list]:
    """KAeasy's mechanical fixer, then its strict linter, over copy that is about to be public.

    Returns (fixed text, findings): every finding of the full lint as a dict, blocking or not.
    Raises Blocked when a strict finding of severity error remains after the fix (`block=False` only
    reports), and GateError (a Blocked) when KAeasy cannot be imported or fails: nothing goes public
    unchecked. URLs are masked while the text is judged and restored after.

    Every decision is counted per channel (`channel`, else the name of the running script) for KAeasy's weekly
    statistics: passed, fixed by `ka_fix`, held, or held because KAeasy could not run.
    """
    if not text:
        return text, []
    if plugins_dir is None and brand is not None:
        _, soc = packs.require_social(brand)
        plugins_dir = soc.get("kaeasy_plugins")
    try:
        ka_fix_mod, ka_lint_mod = _kaeasy_mods(plugins_dir)
    except GateError as e:
        e.text, e.field = text, field
        _count("error", channel, e.reasons)
        raise
    urls: list[str] = []

    def _stash(match):
        urls.append(match.group(0))
        return f" ‹URL{len(urls) - 1}› "

    def _restore(t: str) -> str:
        for i, url in enumerate(urls):
            t = t.replace(f"‹URL{i}›", url)
        return t

    masked = re.sub(r"https?://\S+", _stash, text)
    before_fix = masked
    try:
        masked, _changes = ka_fix_mod.fix_text(masked)
        strict = [_as_dict(f) for f in ka_lint_mod.check_text(masked, mode=mode, strict=True)]
        findings = [_as_dict(f) for f in ka_lint_mod.check_text(masked, mode=mode)]
    except Exception as e:  # noqa: BLE001 - a linter that crashed has not cleared this text
        _count("error", channel, [f"gate_error: {type(e).__name__}"])
        raise GateError(text, f"kaeasy failed: {type(e).__name__}: {str(e)[:160]}", field) from e
    fixed = _restore(masked)
    bad = [f for f in strict if f.get("severity") == "error"]
    if bad and block:
        from tt_shorts import quarantine
        _count("held", channel, [str(f.get("check") or "unknown") for f in bad])
        raise Blocked(fixed, bad, [f"{f.get('check')}: {f.get('snippet')}" for f in bad],
                      quarantine.kaeasy_version(getattr(ka_lint_mod, "__file__", None)), field)
    _count("fixed" if masked != before_fix else "pass", channel)
    return fixed, findings


def _badge_line(soc: dict, kind: str, cat_label: str | None) -> str:
    kicker = (soc.get("cover") or {}).get("kicker") or "სიახლე"
    line = f"{_BADGE_EMOJI.get(kind, '📰')} {'ვიდეო' if kind == 'video' else kicker}"
    return f"{line} · {cat_label}" if cat_label else line


def badge(kind: str = "photo", *, category: str | None = None, category_ka: str | None = None, brand=None) -> str:
    """The first line of a caption, built once for every lane: "🎬 ვიდეო · კრიმინალი" for a video (Facebook's
    caption and Telegram's post both start with it), "📰 <kicker> · <category>" for a photo. `category` is the
    pack's key (`crime`), `category_ka` a label already in Georgian. A category the pack has no word for adds
    nothing: the raw key is never shown."""
    b, soc = packs.require_social(brand)
    return _badge_line(soc, kind, category_ka or (b["categories"].get(category) if category else None))


def caption(title: str, summary: str = "", link: str = "", *, kind: str = "photo",
            category: str | None = None, category_ka: str | None = None, summary_limit: int = 320,
            extra_tags: list[str] | None = None, brand=None) -> str:
    """Build a full social caption using the brand pack's social config."""
    b, soc = packs.require_social(brand)
    cover = soc.get("cover") or {}
    wordmark = cover.get("wordmark") or b["wordmark"]["text"]
    plugins_dir = soc.get("kaeasy_plugins")
    cat_label = category_ka or (b["categories"].get(category) if category else None)

    # Guard what will be published, and raise Blocked if KAeasy objects. The lede is cut BEFORE it is
    # judged: a defect in the tail of a long narration that never reaches the post must not hold it.
    title, _f1 = guard(title, plugins_dir=plugins_dir, field="title")
    lede = _summary_line(without_title(summary, title), summary_limit)
    lede, _f2 = guard(lede, plugins_dir=plugins_dir, field="summary")

    blocks = [_badge_line(soc, kind, cat_label), headline(title)]
    if lede:
        blocks.append(lede)
    if link:
        blocks.append(f"🔗 სრული სტატია ({wordmark}): {link}")
    else:
        cta = (b.get("ctas") or [""])[0]
        blocks.append(f"📌 {wordmark} · {cta}" if cta else f"📌 {wordmark}")
    tags = hashtags(cat_label, extra_tags, brand=b)
    if tags:
        blocks.append(" ".join(tags))
    return "\n\n".join(blocks)
