"""Kaeasy inside the engine: SiTech's Georgian writing plugin (github.com/sitechfromgeorgia/kaeasy), used as a gate.

The videos go out without a human review, so the Georgian check can't depend on an agent remembering to load a
skill. The engine loads kaeasy's deterministic linter and its shared mistakes memory straight from the plugin folder
every agent on the server already uses (KAEASY_DIR), so a rule added to kaeasy reaches the videos with no copy here.

  narration          -> lint mode "article"
  on-screen text     -> lint mode "social"
  the spoken text    -> lint mode "speech" (after normalize_ka: numbers in words, brands in Georgian letters)

Blocking: kaeasy's STRICT rules (near-zero false positives) plus the rules ka_check maps to its K numbers.
Everything else is a warning. Before writing, the writer model gets kaeasy's ten most-broken rules and the fleet's
most frequent mistakes; after an editor pass, the phrases it changed go back into the shared memory.

When kaeasy isn't installed, nothing breaks: the checks run without it and `engine doctor` says so. On the server set
SHORTS_REQUIRE_KAEASY=1, so a render refuses to run without it.
"""
import difflib
import importlib.util
import os
import pathlib
import re
import sys

DEFAULT_DIR = "/root/.hermes/shared-plugins/kaeasy"
LEARNED_AGENTS = {"corpus-review", "human", "teacher"}
AGENT = "tt-shorts"
_mods = {}


def directory():
    return pathlib.Path(os.environ.get("KAEASY_DIR", DEFAULT_DIR))


def _load(name):
    """kaeasy's lint.py or memory.py as a module, or None. Cached; a broken file must not stop the videos."""
    if name in _mods:
        return _mods[name]
    path = directory() / f"{name}.py"
    mod = None
    try:
        present = path.is_file()
    except OSError:  # e.g. /root not readable for this user (CI runners): the same as not installed
        present = False
    if present:
        try:
            spec = importlib.util.spec_from_file_location(f"kaeasy_{name}", path)
            mod = importlib.util.module_from_spec(spec)
            sys.modules[f"kaeasy_{name}"] = mod
            spec.loader.exec_module(mod)
        except Exception as e:  # noqa: BLE001
            print(f"kaeasy: {path} failed to load: {e}", file=sys.stderr)
            mod = None
    _mods[name] = mod
    return mod


def reset():
    """Forget the loaded modules (tests, or after KAEASY_DIR changes)."""
    _mods.clear()


def available():
    return _load("lint") is not None


def lessons_module():
    """kaeasy's lessons.py as a module, or None.

    Loaded the same standalone way as lint.py, by file path, so `sys.modules` is never given a
    `kaeasy` package entry. Importing it as a package shadowed the temporary package that
    tests/test_social_copy.py builds, which broke that test with no relation to the code it checks
    (found 2026-11-20). lessons.py falls back to its own package imports when loaded this way.

    A failure returns None: the gate keeps working without the evidence log, and a missing log must
    never stop a render.
    """
    return _load("lessons")


def version():
    """'0.1.0+b7cca49' (plugin.yaml version + git commit when the folder is a clone), or None when missing."""
    if not available():
        return None
    d = directory()
    v = "unknown"
    try:
        m = re.search(r"^version:\s*(\S+)", (d / "plugin.yaml").read_text(encoding="utf-8"), re.M)
        v = m.group(1) if m else v
    except OSError:
        pass
    try:
        head = (d / ".git" / "HEAD").read_text(encoding="utf-8").strip()
        sha = (d / ".git" / head[5:]).read_text(encoding="utf-8").strip() if head.startswith("ref: ") else head
        v += f"+{sha[:7]}"
    except OSError:
        pass
    return v


def strict_rules():
    lint = _load("lint")
    return set(getattr(lint, "STRICT", ())) if lint else set()


def check(text, mode):
    """kaeasy findings for one text as dicts {check, severity, message, snippet}; [] when kaeasy is missing.

    Besides the deterministic linter, this reports a learned wrong -> right pair as a finding. It is a
    WARNING, not a block: `ka_check._blocking` accepts only the checks in `LINT_RULES` or in kaeasy's own
    `STRICT`, and `learned` is in neither. An earlier commit claimed otherwise and was wrong.

    That is deliberate for now. A learned pair is one model's opinion until it has been attested against
    human-written Georgian and has fired as a warning for a few days without a human calling it wrong;
    until then it must be visible and must not stop a story. The proofread gate at write time is what
    actually holds a story, and it holds on one word only.

    Only rows a language job produced (`LEARNED_AGENTS`) are read. The shared memory also holds 442
    editor-pass diffs whose pairs are context edits ("შესახებ -> ბრალდებას", "ბრძანებას -> ბრძანება"),
    and matched as substrings those fired on 22 of 34 published records.
    """
    findings = []
    lint = _load("lint")
    if lint and (text or "").strip():
        try:
            findings = [f.as_dict() if hasattr(f, "as_dict") else dict(f) for f in lint.check_text(text, mode=mode)]
        except Exception as e:  # noqa: BLE001
            print(f"kaeasy: check_text failed ({mode}): {e}", file=sys.stderr)
    return findings


def ten_rules():
    """The 'ten rules broken most often' section of kaeasy's georgian-writing skill, or ''."""
    path = directory() / "skills" / "georgian-writing" / "SKILL.md"
    try:
        text = path.read_text(encoding="utf-8")
    except OSError:
        return ""
    m = re.search(r"^## The ten rules broken most often\s*\n(.*?)(?=^## |\Z)", text, re.S | re.M)
    return m.group(1).strip() if m else ""


def mistakes(limit=15):
    """The fleet's Georgian mistakes worth showing a writer, as '- ❌ … → ✅ …' lines, or ''.

    Only rows a language job produced. The shared memory also holds editor-pass diffs whose pairs are
    context edits; as prompt advice they teach a writer to swap a correct word for an unrelated one.

    A fixed phrase is kept: the damage that ships is a collocation ("მკვლელობა დაიწყო"), and a writer
    that only ever sees single-word advice cannot learn it. The old single-word filter here is why the
    gate's phrase lessons would have stopped at the prompt even after kaeasy learned to hold them
    (2026-11-19). The 2-4 word shape is the same one kaeasy's _is_fixed_phrase accepts, so an editor's
    long context diff still cannot enter as advice.
    """
    mem = _load("memory")
    if not mem:
        return ""
    try:
        rows = mem.top(200) or []
    except Exception as e:  # noqa: BLE001
        print(f"kaeasy: memory read failed: {e}", file=sys.stderr)
        return ""
    keep = [r for r in (rows or [])
            if str((r or {}).get("agent") or "") in LEARNED_AGENTS
            and str((r or {}).get("wrong") or "").strip()
            and str((r or {}).get("right") or "").strip()
            and 1 <= len(str((r or {}).get("wrong")).split()) <= 4]
    if not keep:
        return ""
    try:
        return mem.as_markdown(keep[:limit])
    except Exception:  # noqa: BLE001
        return ""


def prompt_block(limit=15):
    """What the writer model reads before writing (free: no model call, no network).

    KAeasy owns the card (kaeasy/prompt.py, `writer_card`: the same ten rules and learned pairs, bounded and shared
    with every other project). When the plugin has it, that is the answer; an older kaeasy without prompt.py is
    built here exactly as before, so this works before and after the plugin is updated.
    """
    prompt = _load("prompt")
    if prompt is not None:
        try:
            card = prompt.writer_card(limit)
        except Exception as e:  # noqa: BLE001
            print(f"kaeasy: writer_card failed: {e}", file=sys.stderr)
            card = ""
        if card:
            return card
    parts = []
    rules = ten_rules()
    if rules:
        parts.append("Georgian: the ten rules broken most often (kaeasy):\n" + rules)
    seen = mistakes(limit)
    if seen and not seen.startswith("ჯერ"):
        parts.append("Georgian mistakes other SiTech agents made before (avoid them):\n" + seen)
    return "\n\n".join(parts)


# The lessons the final editor reads (2026-12-20). Until then the editor read none, and the writers' card held only
# source typos, so a grammar correction made today could come back tomorrow (the owner's goal for KAeasy is that it
# does not). The editor is a strong model and the last hand, so it may see what a weak writer's card leaves out, its
# own earlier grammar notes, each with its reason, and apply the rule where it fits instead of swapping words.
GRAMMAR_KINDS = ("case", "verb", "agreement", "postposition", "word_order", "calque")
NOTE_KINDS = GRAMMAR_KINDS + ("lexical",)
_READER_TAG = re.compile(r"\s*\([A-Za-z0-9._-]+(?: \(fallback\))?\)\s*$")


def _lesson_ok(r):
    wrong, right = str(r.get("wrong") or "").strip(), str(r.get("right") or "").strip()
    if not wrong or not right or wrong == right:
        return False
    if any(ch.isdigit() for ch in wrong + right):  # numbers are facts, not language
        return False
    if "…" in wrong + right or "..." in wrong + right:  # an abbreviated context edit, not a rule
        return False
    return len(wrong.split()) <= 5 and len(right.split()) <= 6


def editor_lessons(limit=20, max_chars=2400, notes_max=8):
    """Explained Georgian lessons for the final editor as '- ❌ wrong → ✅ right: why' lines, or [].

    In this order: a person's (human) corrections, then a teacher's, newest first; the corpus review's grammar
    findings (its lexical rows are typos in source texts, which a rewrite cannot repeat); then this lane's own editor
    notes of a grammar or lexical kind (learn_notes; learn_edit's word diffs are stored as 'style' and stay out), at
    most notes_max of them, so a busy day of notes cannot push the owner's corrections out. One line per wrong form.
    Off with TT_EDITOR_LESSONS=0. Never raises: a broken memory gives an editor without lessons, not a held story.
    """
    if os.environ.get("TT_EDITOR_LESSONS", "1") == "0":
        return []
    mem = _load("memory")
    if not mem:
        return []
    try:
        taught = list(mem.top(100, agents=("human", "teacher")) or [])
        grammar = [r for k in GRAMMAR_KINDS for r in (mem.top(100, category=k, agents=("corpus-review",)) or [])]
        notes = [r for k in NOTE_KINDS for r in (mem.top(100, category=k, agents=(AGENT,)) or [])]
    except Exception as e:  # noqa: BLE001
        print(f"kaeasy: editor lessons unavailable: {e}", file=sys.stderr)
        return []
    newest = lambda r: -int((r or {}).get("ts") or 0)  # noqa: E731
    taught.sort(key=lambda r: (0 if (r or {}).get("agent") == "human" else 1, newest(r)))
    grammar.sort(key=newest)
    notes = sorted((r for r in notes if _lesson_ok(r or {})), key=newest)[:max(0, int(notes_max))]
    lines, seen, size = [], set(), 0
    for r in taught + grammar + notes:
        r = r or {}
        if len(lines) >= limit:
            break
        if not _lesson_ok(r):
            continue
        wrong, right = str(r["wrong"]).strip(), str(r["right"]).strip()
        if wrong.casefold() in seen:
            continue
        why = _READER_TAG.sub("", re.sub(r"\s+", " ", str(r.get("reason") or ""))).strip()[:160]
        line = f"- ❌ {wrong} → ✅ {right}" + (f": {why}" if why else "")
        if size + len(line) + 1 > max_chars:
            break
        seen.add(wrong.casefold())
        lines.append(line)
        size += len(line) + 1
    return lines


def changed_phrases(before, after, max_words=5, limit=5):
    """Short (wrong, right) phrase pairs an edit made, word by word; long rewrites are skipped (not a lesson)."""
    a, b = before.split(), after.split()
    out = []
    for op, i1, i2, j1, j2 in difflib.SequenceMatcher(None, a, b, autojunk=False).get_opcodes():
        if op != "replace":
            continue
        if not (0 < i2 - i1 <= max_words and 0 < j2 - j1 <= max_words):
            continue
        strip = lambda ws: " ".join(ws).strip(".,:;!?„“\"")  # noqa: E731
        wrong, right = strip(a[i1:i2]), strip(b[j1:j2])
        if wrong and right and wrong != right and re.search(r"[ა-ჰ]", wrong + right):
            out.append((wrong, right))
        if len(out) >= limit:
            break
    return out


def learn_edit(before, after, reason="ვიდეოს სცენარის რედაქტორის ჩასწორება"):
    """Record an editor pass's phrase fixes in kaeasy's shared memory. Off with SHORTS_KAEASY_LEARN=0."""
    mem = _load("memory")
    if not mem or os.environ.get("SHORTS_KAEASY_LEARN", "1") == "0":
        return []
    saved = []
    for wrong, right in changed_phrases(before, after):
        try:
            saved.append(mem.learn(wrong, right, reason=reason, category="style", agent=AGENT))
        except Exception as e:  # noqa: BLE001
            print(f"kaeasy: learn failed: {e}", file=sys.stderr)
    return saved


def _ending_only(wrong, right):
    """One word on each side with the same stem: a case ending changed, which only its sentence can explain
    („ლარი“ -> „ლარს“ is right after „დაეუფლა“ and wrong elsewhere), so it is no lesson on its own."""
    if len(wrong.split()) != 1 or len(right.split()) != 1:
        return False
    common = 0
    for a, b in zip(wrong, right):
        if a != b:
            break
        common += 1
    return common >= 3 and common * 2 >= min(len(wrong), len(right))


def learn_notes(notes, reader="agy", limit=8):
    """Record the final editor's corrections (editor.py: {wrong, right, why}) in kaeasy's shared memory as grammar
    lessons, with the reader named in the reason, so a Haiku lesson can be told from a Neon one. Numbers are facts,
    not language, so a note that touches a digit is skipped; so is a span longer than a phrase, and a bare case
    ending changed on one word (_ending_only), which teaches nothing without its sentence.
    Off with SHORTS_KAEASY_LEARN=0."""
    mem = _load("memory")
    if not mem or os.environ.get("SHORTS_KAEASY_LEARN", "1") == "0":
        return []
    saved = []
    for note in (notes or [])[:limit]:
        if not isinstance(note, dict):
            continue
        wrong, right = str(note.get("wrong") or "").strip(), str(note.get("right") or "").strip()
        if not wrong or not right or wrong == right or len(wrong.split()) > 5 or len(right.split()) > 6:
            continue
        if any(ch.isdigit() for ch in wrong + right) or _ending_only(wrong, right):
            continue
        why = str(note.get("why") or "").strip() or "ვიდეოს საბოლოო რედაქტორის ჩასწორება"
        # kaeasy's own categories (memory.CATEGORIES); anything else is stored as "other" by memory.learn itself
        kind = str(note.get("kind") or "").strip() or "other"
        try:
            saved.append(mem.learn(wrong, right, reason=f"{why[:160]} ({reader})", category=kind, agent=AGENT))
        except Exception as e:  # noqa: BLE001 - a lesson never fails a story
            print(f"kaeasy: learn failed: {e}", file=sys.stderr)
    return saved


def learn(wrong: str, right: str, reason: str = "", category: str = "grammar", agent: str = "veasy"):
    """Teach kaeasy one wrong -> right pair, the same shared memory the editor pass writes to.

    The daily corpus review needs a single entry point: `learn_edit` only diffs two versions of one
    text, and a reviewer has pairs without a diff. Same store, same agent attribution, so every agent
    that reads kaeasy's memory (this lane and the others) refuses the wrong form from then on.
    """
    mem = _load("memory")
    if not mem or os.environ.get("SHORTS_KAEASY_LEARN", "1") == "0":
        return None
    try:
        return mem.learn(wrong, right, reason=reason or "corpus review", category=category, agent=agent)
    except Exception as e:  # noqa: BLE001
        print(f"kaeasy: learn failed: {e}", file=sys.stderr)
        return None
