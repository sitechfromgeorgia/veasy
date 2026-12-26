"""Proofread: a second model (Antigravity) reads the Georgian before anything is published.

The owner, 2026-11-18: "ტექსტები სანამ დადებ რილსებზე გადაამოწმე დიფსიკის მოდელით რითაც შენ ხარ თორე
ძალიან ყლეობები იწერება რა". He is right: the rule gate checks numbers, quotes, lengths and pattern
rules, but nobody read the sentences. "80 წლის მოქცევარი" is not a Georgian word and no rule had an
opinion about it.

This module asks the reader, with one narrow question per story: read
this Georgian, list every word or phrase that is not Georgian, not used, or says something the sources
do not. It answers as strict JSON. A story with a blocking finding is repaired once and re-read; a story
that still fails is refused, not published.

Design rules:
- The reader is Antigravity (`agy`), never the writer. Until 2026-12-15 the writer's own model id was passed
  on to `agy --model`; agy logged "not recognized as a known model" 142 + 16 times, `reader.ask` fell back
  to the writer, and the "proofread" was the writer reading its own text (audit P0-1). Now the model is an
  agy id (`gemini-4-neon-medium`, then `claude-sonnet-5-5-high`, both in `agy models`), the call is one
  structured turn, and when no agy answered the story is HELD: `Unavailable` is raised, never `[]`.
- The check is deterministic in shape: a JSON array we validate, never prose we interpret.
- A finding is only blocking when it names a span that exists in the text. A hallucinated finding about
  words that are not there cannot block a story.
- The gate never rewrites. A repair is the writer's job, and only for a span the reader named.
"""

from __future__ import annotations

import json
import os
import re
import sys
import time

# agy model ids, as `agy models` lists them (checked 2026-12-15). The second is a separate quota from the first.
# Medium since 2026-12-26: on ten scripts of that week it made the same corrections as high for 7,600 tokens of answer instead of 18,600, and the
# videos had taken half of the owner's Gemini week („სამი დღე გყოფნის"). Low let calques through („შეკვეთილი მკვლელი"). High reads a script
# only when the checks refused the first edit (editor.final).
MODEL = os.environ.get("TT_PROOFREAD_MODEL") or "gemini-4-neon-medium"
HARD_MODEL = "gemini-4-neon-high" if MODEL.startswith("gemini-") else MODEL
FALLBACK_MODEL = os.environ.get("TT_PROOFREAD_FALLBACK_MODEL") or "claude-sonnet-5-5-high"

# One structured turn (reader._agy: `--json-schema`). Without a schema agy behaves as an agent loop.
SCHEMA = {
    "type": "object",
    "properties": {"findings": {"type": "array", "items": {
        "type": "object",
        "properties": {"span": {"type": "string"}, "problem": {"type": "string"}, "fix": {"type": "string"}},
        "required": ["span"]}}},
    "required": ["findings"],
}


# A call that answers nothing is tried again, a few times, with a growing pause, before the next model is asked. Bounded
# by TRIES per model and by BUDGET seconds for the whole proofread, so a dead agy holds the story within about a
# minute and a half and a flaky one (a killed run, a busy shared server) still gets a reading. The gate itself does not
# change: no verdict from either model = the story is held, never published unread.
TRIES = max(1, int(os.environ.get("TT_PROOFREAD_TRIES", "3")))
BACKOFF = float(os.environ.get("TT_PROOFREAD_BACKOFF", "6"))  # seconds before the 2nd try; doubles after that
BUDGET = float(os.environ.get("TT_PROOFREAD_BUDGET", "420"))  # seconds of retrying for one proofread, all models
_sleep = time.sleep  # a test replaces it
_clock = time.monotonic


class Unavailable(RuntimeError):
    """No agy backend gave a usable answer, so this text has not been proofread and must not go out.

    `transient` tells the queue to try again later (queue.classify) instead of calling the job a content
    failure; after its attempts the job is failed, never published."""
    transient = True

# One narrow instruction. The reader is asked for defects, not for style, and told to be silent when the
# text is clean: a gate that always finds something is a gate that never passes.
PROMPT = """შენ ხარ ქართული ტექსტის რედაქტორი, რომელიც ამოწმებს ერთ ტექსტს.

**მთავარი წესი: თუ ტექსტი სწორია, დააბრუნე ცარიელი სია.** ცრუ შეცდომა უარესია გამოტოვებულზე.

დაწერე შეცდომა მხოლოდ მაშინ, როცა **ერთი სიტყვა** ქართულ ენაში საერთოდ არ არსებობს და ეს ცხადია.
მაგალითი: "მოქცევარი" - ასეთი სიტყვა არ არის, სწორია "მამაკაცი" ან "მოხუცი".
მაგალითი: "პატროლი" - არ არის, სწორია "პატრული".

**არასდროს დაწერო:**
- ორსიტყვიანი ან მრავალსიტყვიანი ფრაზა. ფრაზა ყოველთვის სწორია, თუ მისი სიტყვები ცალკე სწორია.
  "შუა დერეფანი", "საგარეო საქმეთა სამინისტრო", "ეროვნული ბანკი" ყველა სწორია.
- ტერმინი, პროფესიული სიტყვა ან დარგის ცნება (ეკონომიკა, იურიდიული, სამედიცინო, პოლიტიკური).
- სახელი, გვარი, ბრენდი, ორგანიზაცია, ტოპონიმი.
- ციფრი, თარიღი, ერთეული.
- სიტყვა, რომელიც იშვიათია მაგრამ ლექსიკონში არის.
- თუ ეჭვი გაქვს ერთი პროცენტითაც.

**თუ შესწორება გიჭირს ან არ იცი ზუსტი სწორი ფორმა, არ დაწერო.** არასწორი შესწორება უარესია.

უპასუხე მხოლოდ JSON-ით:
{"findings": [{"span": "ზუსტად ერთი სიტყვა ტექსტიდან", "problem": "რატომ არ არსებობს", "fix": "სწორი ფორმა"}]}

თუ ვერაფერი იპოვე: {"findings": []}

ტექსტი:
"""


# A span must be one word, and must actually occur in the text. A multi-word span is the shape of a
# guess: measured 2026-11-18, the reader named "შუა დერეფანი" (the Middle Corridor, a real trade term
# in every Georgian newsroom) as non-existent and offered "შუა დირექტორი" as the fix. The gate blocked
# a legitimate story. One word at a time is the only shape that has produced a true finding so far.
MIN_SPAN = 3


def _text_of(story: dict) -> str:
    """Everything a viewer hears or reads: the narration and every text field a scene shows."""
    parts = [str(story.get("narration") or "")]
    for sc in story.get("scenes") or []:
        if not isinstance(sc, dict):
            continue
        for key, value in sc.items():
            # "icon", "motif", "morph_from" and "art" are library names for drawings, never shown as
            # words. Reading them as text produced a false finding on a live reel (measured 2026-11-18:
            # "building-complex" named as English text when it is an icon key), and a false finding on
            # a clean story is worse than a missed one.
            if key in ("at", "type", "art", "say", "icon", "motif", "morph_from", "verb", "value",
                       "unit", "style", "variant", "layout", "tone"):
                continue
            if isinstance(value, str) and value.strip():
                parts.append(value)
            elif isinstance(value, list):
                parts.extend(str(x) for x in value if isinstance(x, str) and x.strip())
    return "\n".join(p for p in parts if p.strip())


def _parse(answer: str) -> list[dict]:
    """The model's JSON, or nothing. A malformed answer must not block a story."""
    m = re.search(r"\{.*\}", answer or "", re.S)
    if not m:
        return []
    try:
        data = json.loads(m.group(0))
    except (ValueError, TypeError):
        return []
    out = []
    for f in (data.get("findings") or []) if isinstance(data, dict) else []:
        if not isinstance(f, dict):
            continue
        span = str(f.get("span") or "").strip()
        if len(span) < MIN_SPAN:
            continue
        # One word only. A multi-word span is a phrase, and phrases are never coined words: the reader
        # named "შუა დერეფანი" as wrong and cost a legitimate story (measured 2026-11-18).
        if len(span.split()) > 1:
            continue
        out.append({"span": span, "problem": str(f.get("problem") or "").strip(),
                    "fix": str(f.get("fix") or "").strip()})
    return out


def agy_models(model: str | None = None) -> list[str]:
    """The agy ids to try, in order. A caller's `model` is honoured only when it looks like an agy id: the
    writer's ids (`nvidia/…:free`, `deepseek/…`) carry a slash or a colon and are what broke this gate."""
    first = model if model and "/" not in model and ":" not in model else MODEL
    out = [first]
    if FALLBACK_MODEL not in out:
        out.append(FALLBACK_MODEL)
    return out


def _answered(answer: str) -> bool:
    """Did the reader give the verdict object (even an empty list)? Prose or a cut JSON is not an answer."""
    m = re.search(r"\{.*\}", answer or "", re.S)
    if not m:
        return False
    try:
        data = json.loads(m.group(0))
    except (ValueError, TypeError):
        return False
    return isinstance(data, dict) and isinstance(data.get("findings"), list)


def _hold(reason: str) -> Unavailable:
    print(f"proofread: HELD, {reason}", file=sys.stderr)
    try:
        from tt_shorts import store
        store.log("proofread_held", reason=reason[:700])
    except Exception:  # noqa: BLE001 - the log line above is the record when the store is unavailable
        pass
    return Unavailable(reason)


def findings(story: dict, model: str | None = None) -> list[dict]:
    """Every finding the reader names, kept only when its span really occurs in the story.

    Raises Unavailable when no agy model answered. A story is proofread by agy or it is not published."""
    text = _text_of(story)
    if len(text) < 40:
        return []
    from tt_shorts import reader
    answer, tried = "", []
    started = _clock()
    for m in agy_models(model):
        for attempt in range(TRIES):
            if attempt:
                if _clock() - started + BACKOFF * 2 ** (attempt - 1) > BUDGET:
                    tried.append(f"{m}: retry budget of {BUDGET:g} s spent")
                    break
                _sleep(BACKOFF * 2 ** (attempt - 1))
            try:
                got = reader.ask(PROMPT + text, model=m, max_tokens=900, json_out=True, schema=SCHEMA, agy_only=True)
            except Exception as e:  # noqa: BLE001 - recorded in `tried`, then the next try or model
                tried.append(f"{m}#{attempt + 1}: {type(e).__name__}: {str(e)[:160]}")
                continue
            if reader.last_backend() != "agy":
                tried.append(f"{m}#{attempt + 1}: answered by backend {reader.last_backend()!r}, not agy")
                continue
            if not _answered(got):
                tried.append(f"{m}#{attempt + 1}: no verdict in the answer")
                continue
            answer = got
            break
        if answer:
            break
    if not answer:
        raise _hold("no agy backend answered the proofread (" + "; ".join(tried) + ")")
    found = _parse(answer)
    # A finding about words that are not in the text is the reader's own invention.
    found = [f for f in found if f["span"] in text]
    # And a word the newsroom writes is not a defect, whatever the reader says. This is the guard that
    # would have stopped "შუა დერეფანი": 21 articles across 21 outlets carry "დერეფანი", so a reader that
    # calls it a non-word is wrong by the only standard that matters. No index means no guard, and the
    # reader's word stands, so the index is built on the same host and refreshed daily.
    return [f for f in found if not _attested(f["span"])]


def _attested(word: str) -> bool:
    """Does human-written Georgian use this word? Missing index answers False (unknown, not attested)."""
    try:
        from ops import attest_index
        return attest_index.attested(word)
    except Exception:  # noqa: BLE001 - the reader must not fail because an index is missing
        return False


def blocking(story: dict, model: str | None = None) -> list[dict]:
    """Findings that must stop the story. Today every finding is blocking: the reader is narrow by
    instruction, and a clean story returns nothing."""
    return findings(story, model)


def on() -> bool:
    """Off only when someone explicitly disables it: the owner asked for this gate to run on every
    publishable text, so silence is the surprising state, not the default."""
    import os
    return os.environ.get("TT_PROOFREAD", "1") != "0"
