"""The final editor: Antigravity reads and corrects the Georgian LAST, so the published text is the text it read.

The owner, 2026-12-19, on story 150622 („690 000 ლარი თაღლითურად დაეფარა დააკავეს“): „რა ქართულია?“. Two things
let that through, and this module removes both:

- the Antigravity proofread ran BEFORE a free-model edit pass (`writer._edit`), so the narration, hook and labels
  that went out had never been read by Antigravity at all;
- the proofread only asks whether a single word exists (proofread.PROMPT, narrowed on 2026-11-18 after false
  findings), so a real word in the wrong place (დაიფარა for დაეუფლა), a wrong case, two clauses glued into one
  headline, or „9 ლარი“ for nine years of prison passed every gate.

What this does instead, in one structured agy call (Neon first, Claude Sonnet in agy second: proofread.agy_models):
the reader gets the narration as numbered sentences, every on-screen text, and the source articles, and returns the
corrected sentences (same count, same order), the corrected screen texts and the corrections as notes. Code then
puts the words in place, moves each scene's anchor to the same word of the same sentence, re-wraps the hook and
runs every check again (numbers may not change). An answer that fails a check goes back to the reader once with the
problems named. No answer from any agy model raises proofread.Unavailable: the story is held and retried, the weak
draft is never published unread. An edit that still fails is returned with its problems and the writer fails the
job. The reader rewrites, it does not block: a false finding cannot cost a correct story, which is what forced the
old proofread to be narrow.
"""
from __future__ import annotations

import copy
import json
import os
import re
import sys
import time
from collections import Counter

from tt_shorts import kaeasy, normalise, normalize_ka, proofread

# A sentence ends at . ! ? … followed by space. „tbilisi.today-ზე“ has no space after its dot and is not split.
_SENT = re.compile(r"(?<=[.!?…])\s+(?=\S)")
_NUM = re.compile(r"\d+")
# Text slots the reader may correct. Never: quote text and its attribution (N3, verbatim), names, places, dates,
# numbers, and every code-owned key (at, type, art, icon, style ...).
EDITABLE = ("kicker", "headline", "heading", "label", "caption", "sub", "title", "note", "text", "role")
NEVER_TYPES = {"quote"}  # a quote's words are the source's; only its kicker may change
ITEM_KEYS = ("label", "text", "role", "caption", "title")
TRIES = proofread.TRIES
RETRY_ROUNDS = 1  # one more reading with the checks' problems named


def on() -> bool:
    """The final editor runs whenever the Antigravity gate is on (TT_PROOFREAD), unless TT_FINAL_EDITOR=0."""
    return proofread.on() and os.environ.get("TT_FINAL_EDITOR", "1") != "0"


def sentences(narration: str) -> list[str]:
    return [s.strip() for s in _SENT.split((narration or "").strip()) if s.strip()]


def screen_items(story: dict) -> list[tuple[str, str]]:
    """(id, text) for every on-screen string the reader may correct. Ids: `3.label`, `0.hook` (the hook's lines read
    as one headline), `2.items.1` (a string item), `4.items.0.role` (a text field of an object item)."""
    out = []
    for i, sc in enumerate(story.get("scenes") or []):
        if not isinstance(sc, dict):
            continue
        kind = sc.get("type")
        if kind == "hook" and isinstance(sc.get("lines"), list) and any(str(x).strip() for x in sc["lines"]):
            out.append((f"{i}.hook", " ".join(str(x).strip() for x in sc["lines"] if str(x).strip())))
        for key in EDITABLE:
            if kind in NEVER_TYPES and key != "kicker":
                continue
            value = sc.get(key)
            if isinstance(value, str) and value.strip():
                out.append((f"{i}.{key}", value.strip()))
        items = sc.get("items")
        if isinstance(items, list) and kind not in NEVER_TYPES:
            for j, item in enumerate(items):
                if isinstance(item, str) and item.strip():
                    out.append((f"{i}.items.{j}", item.strip()))
                elif isinstance(item, dict):
                    for key in ITEM_KEYS:
                        if isinstance(item.get(key), str) and item[key].strip():
                            out.append((f"{i}.items.{j}.{key}", item[key].strip()))
    return out


def _limit_of(sid: str, limits: dict) -> int | None:
    key = sid.split(".")[-1]
    if key == "hook":
        return 40
    if key.isdigit():  # a string item
        return 40
    return limits.get(key)


SCHEMA = {
    "type": "object",
    "properties": {
        "narration": {"type": "array", "items": {"type": "string"}},
        "screen": {"type": "array", "items": {"type": "object", "properties": {
            "id": {"type": "string"}, "text": {"type": "string"}}, "required": ["id", "text"]}},
        "notes": {"type": "array", "items": {"type": "object", "properties": {
            "wrong": {"type": "string"}, "right": {"type": "string"}, "why": {"type": "string"},
            "kind": {"type": "string", "enum": ["case", "verb", "agreement", "postposition", "word_order", "calque",
                                                "lexical", "punctuation", "style", "other"]}},
            "required": ["wrong", "right"]}},
    },
    "required": ["narration", "screen", "notes"],
}

RULES = """You are the final copy editor of a Georgian news video for tbilisi.today. A weaker model wrote this script.
What you return is published as is: a voice reads the narration and the screen shows the screen texts.

Make every sentence grammatical, natural, neutral Georgian news language that says exactly what the sources say.
- Fix case government and agreement: an aorist transitive verb takes an ergative subject (-მა/-მ) and a nominative
  object; a present-tense verb takes a nominative subject; an inversion verb (აქვს, სჭირდება, უყვარს, ჰყავს) takes
  a dative subject; a relative verb like დაეუფლა takes a nominative subject and a dative object (ბრალდებული თანხას
  დაეუფლა). Fix wrong or non-existent words, verbs that do not mean what the sources say (taking money by fraud is
  „დაეუფლა“, never „დაიფარა“), calques, broken word order and two clauses glued together.
- Keep every fact exactly: names, numbers (digits exactly as written), dates, article numbers, and any quote inside
  „…“ word for word. Never add a fact the sources do not state; never drop or change a number.
- Narration: return exactly {n} sentences in the same order; your sentence k replaces sentence k. Keep each about
  as long as the original, because the video is timed to it. Keep „tbilisi.today-ზე“ and the closing call to
  action as they are. Prefer the sources' own wording when the draft garbled it.
- Screen texts: return every id you were given, with the same id. „…hook“ is the big headline: ONE short natural
  Georgian sentence, never two clauses glued together, and it must not repeat its kicker. A label must name what
  its number is: a number of years is never labelled „ლარი“. Respect the maximum length given for each id.
- Brand names stay in Latin script with a hyphen before a Georgian ending (tbilisi.today-ზე). No em dash or en dash.
  Georgian quotes „…“.
- If a text is already correct, return it unchanged.
List each correction in "notes" as {{"wrong": the wrong span copied exactly from the text together with the word
that governs it (2-5 words, e.g. „ბრალდებულმა 690 000 ლარი დაიფარა“), "right": its corrected form, "why": one short
reason in Georgian, "kind": one of case, verb, agreement, postposition, word_order, calque, lexical, punctuation,
style, other}}. Return only the JSON object."""


def build_prompt(story: dict, articles: list[str], problems: list[str] | None = None) -> tuple[str, list[str], list]:
    sents = sentences(story.get("narration", ""))
    items = screen_items(story)
    limits = normalise._limits()
    lines = [RULES.format(n=len(sents)), "", f"NARRATION ({len(sents)} sentences):"]
    lines += [f"{k + 1}. {s}" for k, s in enumerate(sents)]
    lines += ["", "SCREEN:"]
    for sid, text in items:
        lim = _limit_of(sid, limits)
        lines.append(f"{sid}" + (f" (max {lim} characters)" if lim else "") + f": {text}")
    known = kaeasy.editor_lessons()
    if known:
        lines += ["", "KNOWN MISTAKES (this newsroom made these before; where the same construction appears, fix it "
                  "the same way; change nothing these rules do not cover):"] + known
    if problems:
        lines += ["", "YOUR PREVIOUS ANSWER WAS REFUSED BY THE CHECKS. Fix exactly these and keep the rest:"]
        lines += [f"- {p}" for p in problems[:10]]
    lines += ["", "SOURCES:"]
    lines += [f"--- source {i + 1} ---\n{str(a)[:1800]}" for i, a in enumerate(articles[:3])]
    return "\n".join(lines), sents, items


def _answered(answer: str) -> dict | None:
    m = re.search(r"\{.*\}", answer or "", re.S)
    if not m:
        return None
    try:
        data = json.loads(m.group(0))
    except (ValueError, TypeError):
        return None
    if isinstance(data, dict) and isinstance(data.get("narration"), list) and isinstance(data.get("screen"), list):
        return data
    return None


def ask(prompt: str, model: str | None = None) -> tuple[dict, str]:
    """The first usable agy answer over proofread.agy_models(model), bounded like proofread.findings (TRIES per model,
    BACKOFF, BUDGET); a model whose quota is spent is left at once. Raises proofread.Unavailable."""
    from tt_shorts import reader
    tried: list[str] = []
    started = proofread._clock()
    for m in proofread.agy_models(model):
        for attempt in range(TRIES):
            if attempt:
                pause = proofread.BACKOFF * 2 ** (attempt - 1)
                if proofread._clock() - started + pause > proofread.BUDGET:
                    tried.append(f"{m}: retry budget of {proofread.BUDGET:g} s spent")
                    break
                proofread._sleep(pause)
            try:
                got = reader.ask(prompt, model=m, max_tokens=3000, json_out=True, schema=SCHEMA, agy_only=True)
            except Exception as e:  # noqa: BLE001 - recorded, then the next try or model
                tried.append(f"{m}#{attempt + 1}: {type(e).__name__}: {str(e)[:160]}")
                continue
            if reader.last_backend() != "agy":
                tried.append(f"{m}#{attempt + 1}: answered by backend {reader.last_backend()!r}, not agy")
                continue
            data = _answered(got)
            if data is None:
                why = reader.last_error() if hasattr(reader, "last_error") else ""
                tried.append(f"{m}#{attempt + 1}: no edit in the answer" + (f" ({why[:120]})" if why else ""))
                if re.search(r"RESOURCE_EXHAUSTED|quota|429", why or "", re.I):
                    break  # this model's allowance is spent: the next model, not another try
                continue
            return data, m
    # The owner, 2026-12-19: when Antigravity's quota is at zero, Claude Haiku helps. It reads through the Claude Code
    # CLI with the same long-lived login Hermes uses, one structured turn, no tools.
    for attempt in range(2):
        data, why = _haiku(prompt)
        if data is not None:
            return data, f"claude-{fallback_model()} (fallback)"
        tried.append(f"claude-{fallback_model()}#{attempt + 1}: {why}")
        if why in ("off", "no claude binary", "no login token"):
            break
    raise proofread._hold("no agy backend answered the final edit (" + "; ".join(tried) + ")")


_NO_TOOLS = "Bash,Edit,Write,Read,Glob,Grep,WebFetch,WebSearch,Task,NotebookEdit,TodoWrite"
CLAUDE_TIMEOUT = 240


def fallback_model() -> str:
    """The Claude model that edits when no agy model answered; TT_EDITOR_FALLBACK=0 turns the fallback off."""
    return os.environ.get("TT_EDITOR_FALLBACK", "haiku")


def _claude_bin() -> str:
    import shutil
    found = os.environ.get("TT_CLAUDE_BIN") or shutil.which("claude") or ""
    if not found and os.path.exists("/root/.local/bin/claude"):  # the systemd tick's PATH has no ~/.local/bin
        found = "/root/.local/bin/claude"
    return found


def _claude_env() -> dict:
    env = dict(os.environ)
    token = env.get("CLAUDE_CODE_OAUTH_TOKEN") or env.get("ANTHROPIC_TOKEN") or ""
    if token:
        env["CLAUDE_CODE_OAUTH_TOKEN"] = token
    env.pop("ANTHROPIC_API_KEY", None)  # an empty key would take precedence over the login
    env.setdefault("HOME", "/root")
    return env


def _haiku(prompt: str) -> tuple[dict | None, str]:
    """(answer, why-not). One structured Claude turn through the Claude Code CLI: no tools, no MCP servers, no
    saved session, run from the temp directory so no project's CLAUDE.md is read into the prompt."""
    import subprocess
    import tempfile
    model = fallback_model()
    if not model or model == "0":
        return None, "off"
    binary = _claude_bin()
    if not binary or not os.path.exists(binary):
        return None, "no claude binary"
    env = _claude_env()
    if not env.get("CLAUDE_CODE_OAUTH_TOKEN"):
        return None, "no login token"
    cmd = [binary, "-p", prompt, "--model", model, "--output-format", "json", "--json-schema",
           json.dumps(SCHEMA, ensure_ascii=False), "--disallowedTools", _NO_TOOLS, "--strict-mcp-config",
           "--no-session-persistence"]
    try:
        p = subprocess.run(cmd, capture_output=True, text=True, timeout=CLAUDE_TIMEOUT, stdin=subprocess.DEVNULL,
                           env=env, encoding="utf-8", cwd=tempfile.gettempdir())
    except (subprocess.TimeoutExpired, OSError) as e:
        return None, type(e).__name__
    for line in reversed((p.stdout or "").splitlines()):
        line = line.strip()
        if not line.startswith("{"):
            continue
        try:
            envelope = json.loads(line)
        except ValueError:
            continue
        if envelope.get("is_error"):
            return None, str(envelope.get("result") or "error")[:160]
        out = envelope.get("structured_output")
        if isinstance(out, dict) and isinstance(out.get("narration"), list) and isinstance(out.get("screen"), list):
            return out, ""
        data = _answered(str(envelope.get("result") or ""))
        return (data, "") if data else (None, "no edit in the answer")
    return None, f"exit {p.returncode}: no JSON envelope ({(p.stderr or '').strip()[:120]})"


def _token_cuts(narration: str, sents: list[str]) -> list[tuple[int, int]]:
    """Token range of each sentence inside the narration's tokens (normalize_ka.tokens, the checks' splitter)."""
    out, at = [], 0
    for s in sents:
        n = len(normalize_ka.tokens(s))
        out.append((at, at + n))
        at += n
    return out


def _sentence_of(tok: int, cuts: list[tuple[int, int]]) -> tuple[int, int]:
    """(sentence index, token offset inside it) of a narration token."""
    for i, (a, b) in enumerate(cuts):
        if a <= tok < b:
            return i, tok - a
    if not cuts:
        return 0, 0
    return len(cuts) - 1, max(0, tok - cuts[-1][0])


def reanchor(old: dict, new: dict, old_sents: list[str], new_sents: list[str]) -> None:
    """Move every scene's `at` to the same word of the same sentence in the edited narration. normalise() then makes
    the anchors exact and unique, as it does after the writer."""
    narration_old = old.get("narration", "")
    starts = normalize_ka.segments(narration_old, [str(s.get("at") or "") for s in old.get("scenes") or []])
    if starts is None:
        return  # the old anchors were off already; normalise's soft cuts spread them
    old_cuts, new_cuts = _token_cuts(narration_old, old_sents), _token_cuts(new["narration"], new_sents)
    spans = normalise._spans(new["narration"])
    if not spans or not new_cuts:
        return
    prev = -1
    for scene, start, old_scene in zip(new.get("scenes") or [], starts, old.get("scenes") or []):
        i, off = _sentence_of(start, old_cuts)
        a, b = new_cuts[min(i, len(new_cuts) - 1)]
        tok = min(a + off, max(a, b - 1))
        tok = max(tok, prev + 1)
        if tok >= len(spans):
            tok = len(spans) - 1
        size = max(1, min(len(normalize_ka.tokens(str(old_scene.get("at") or ""))) or 4, len(spans) - tok))
        scene["at"] = new["narration"][spans[tok][0]:spans[tok + size - 1][1]]
        prev = tok


def _set(story: dict, sid: str, text: str) -> None:
    parts = sid.split(".")
    scene = (story.get("scenes") or [])[int(parts[0])]
    if parts[1] == "hook":
        scene["lines"] = [text]
    elif parts[1] == "items":
        j = int(parts[2])
        if len(parts) == 3:
            scene["items"][j] = text
        else:
            scene["items"][j][parts[3]] = text
    else:
        scene[parts[1]] = text


def apply(story: dict, data: dict, old_sents: list[str], items: list[tuple[str, str]]) -> tuple[dict | None, list[str]]:
    """The reader's answer put in place; (None, problems) when its shape is unusable."""
    got = [str(s).strip() for s in data.get("narration") or []]
    if len(got) != len(old_sents) or not all(got):
        return None, [f"E1: return exactly {len(old_sents)} non-empty narration sentences (got {len(got)})"]
    new = copy.deepcopy(story)
    new["narration"] = " ".join(got)
    known = dict(items)
    for row in data.get("screen") or []:
        if not isinstance(row, dict):
            continue
        sid, text = str(row.get("id") or ""), str(row.get("text") or "").strip()
        if sid in known and text:
            try:
                _set(new, sid, text)
            except (IndexError, KeyError, ValueError, TypeError):
                continue
    reanchor(story, new, old_sents, got)
    return new, []


def _numbers_in(texts) -> Counter:
    return Counter(n for t in texts for n in _NUM.findall(t or ""))


def number_problems(before: dict, after: dict) -> list[str]:
    """E2: the edit may not change a number the voice says, and may not put a number on screen that the script did
    not have. A screen text may lose its number (a hook can say the same thing in words); the stat's own value is a
    numeric field the reader never sees, so it stays."""
    said_before, said_after = _numbers_in([before.get("narration", "")]), _numbers_in([after.get("narration", "")])
    out = []
    lost, added = said_before - said_after, said_after - said_before
    if lost:
        out.append("E2: the edit dropped numbers from the narration: " + ", ".join(sorted(lost)))
    if added:
        out.append("E2: the edit added numbers to the narration: " + ", ".join(sorted(added)))
    known = set(said_before) | set(_numbers_in(text for _, text in screen_items(before)))
    new_on_screen = sorted(set(_numbers_in(text for _, text in screen_items(after))) - known)
    if new_on_screen:
        out.append("E2: the edit put numbers on screen that the script did not have: " + ", ".join(new_on_screen))
    return out


def final(story: dict, articles: list[str], *, judge, tidy, ctx: dict) -> tuple[dict, list[dict], list[str], str]:
    """(edited story, notes, problems, reader model). Raises proofread.Unavailable when no agy answered.

    judge(story) -> problems: the writer's own checks (rules, KAeasy, anchors). tidy(story): the writer's mechanical
    passes that every model answer gets (dates, hook wrap, clock times). Problems left after the retry round are
    returned, not raised: the writer decides (it fails the job, never publishing the unedited draft)."""
    problems: list[str] | None = None
    candidate, notes, model, history = story, [], "", []
    for round_ in range(RETRY_ROUNDS + 1):
        prompt, old_sents, items = build_prompt(story, articles, problems)
        data, model = ask(prompt, proofread.HARD_MODEL if problems else None)  # the harder reader only where the first one failed
        edited, shape = apply(story, data, old_sents, items)
        if edited is None:
            problems = shape
            history.append(shape[:3])
            continue
        tidy(edited)
        try:
            edited = normalise.normalise(edited, articles, ctx).story
        except Exception as e:  # noqa: BLE001 - a normalise refusal is a problem of this answer, not a crash
            problems = [f"E3: the edited script could not be normalised ({type(e).__name__}: {str(e)[:120]})"]
            history.append(problems)
            continue
        found = number_problems(story, edited) + list(judge(edited))
        candidate = edited
        notes = [n for n in data.get("notes") or [] if isinstance(n, dict)]
        if not found:
            _log(story, edited, notes, model, round_, history=history)
            return edited, notes, [], model
        problems = found
        history.append(found[:3])
    _log(story, candidate, notes, model, RETRY_ROUNDS, problems, history=history)
    return candidate, notes, problems or [], model


def _log(before, after, notes, model, round_, problems=None, history=None):
    try:
        from tt_shorts import store
        store.log("final_edit", model=model, round=round_, changed=before.get("narration") != after.get("narration"),
                  notes=len(notes), problems=(problems or [])[:4], earlier=[[str(p)[:200] for p in h] for h in history or []])
    except Exception:  # noqa: BLE001 - logging never fails a story
        print(f"final_edit: {model} round {round_} notes {len(notes)} problems {len(problems or [])}", file=sys.stderr)
