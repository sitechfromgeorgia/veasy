"""The mechanical part of the Georgian rulebook (ka_style.md): problems(story, art) → ["K12: ...", ...].

script.check() adds these for Georgian scripts, so a broken rule goes back to the writer with its rule number,
like any other failed check. What code can't judge (ergative, calques in context, naturalness) is the editor's
job (script.edit with ka_editor.md).

Kaeasy (SiTech's Georgian plugin, tt_shorts/kaeasy.py) also checks every text when it is installed: the narration
as an article, the on-screen text as social copy and the spoken text as speech. Its strict rules and the rules mapped
to K numbers below block; the rest come back from warnings(). The legacy ge_ka_lint.py (SHORTS_KA_LINT) is used only
when kaeasy is missing.
"""
import importlib.util
import os
import re
import sys

from tt_shorts import catalog, kaeasy, normalize_ka

LINT_DIR = os.environ.get("SHORTS_KA_LINT", "/root/sitech/georgian-style")
# linter rule -> rulebook rule; the linter's high-confidence set plus calques, filler and Latin country names
LINT_RULES = {"translit": "K16", "ending_hyphen": "K16", "cyrillic": "K16", "quotes": "K14", "decimal": "K21",
              "percent": "K21", "ellipsis": "K12", "number_plural": "K6", "space_punct": "K11",
              "double_space": "K11", "calque": "K3", "ai_filler": "K2", "country": "K17"}
# K9: narration words (as written) a scene needs before the next one starts, so the eye can follow it
# (brushes/<type>.json min_words: a drawing 8, a chart or a sign 7, the end card 4)
MIN_WORDS = catalog.min_words()
MIN_WORDS_DEFAULT = catalog.MIN_WORDS_DEFAULT
# The on-screen text fields: every brush's text slots (catalog.text_fields), plus a few older names stories may carry
_TOP, _INNER = catalog.text_fields()
FIELDS = tuple(dict.fromkeys(("kicker", "headline", "label", "text", "big", "from", "refused", "ok", "place", "sub", "by",
                              "via", "start", "end", "cta", "unit", "between") +
                             tuple(f for f in _TOP if f not in ("prefix", "suffix"))))  # a number's sign, not words
ITEM_FIELDS = tuple(dict.fromkeys(("text", "title", "status", "name", "role", "label", "what", "when", "sub") + _INNER))
# K20: Latin letters as Russian names them (TPM "ტე-პე-ემ"); a voice reads letters the English way ("ტი პი ემ")
RUSSIAN_LETTERS = getattr(normalize_ka, "RUSSIAN_LETTERS",
                          {"ა", "ბე", "ცე", "დე", "ე", "გე", "ხა", "კა", "ო", "პე", "კუ", "ერ", "ტე", "უ", "ვე", "ზეტ"})
# K22: imperial units a Georgian viewer doesn't use (a screen's diagonal in დიუმი stays: shops sell it that way)
IMPERIAL = re.compile(r"(?<![ა-ჿ])(ფუნტ|უნცი|მილ|ფუტ|იარდ|გალონ|აკრ|ფარენჰაიტ)(ი|ის|ს|ით|ზე|ამდე|ში|ი?ან[ა-ჿ]*)?"
                      r"(?![ა-ჿ])|°\s?F\b")
# K15: identifiers a voice shouldn't read (CVE-2026-97631, KB5034441)
IDS = re.compile(r"\b(?:[A-Z]{2,}-\d{4}-\d{3,}|KB\d{6,})\b")
_lint = None


def lint():
    """ge_ka_lint.check_text, or None when the linter isn't installed here."""
    global _lint
    if _lint is None:
        path = os.path.join(LINT_DIR, "ge_ka_lint.py")
        _lint = False
        if os.path.exists(path):
            try:
                spec = importlib.util.spec_from_file_location("ge_ka_lint", path)
                mod = importlib.util.module_from_spec(spec)
                sys.modules["ge_ka_lint"] = mod
                spec.loader.exec_module(mod)
                _lint = mod.check_text
            except Exception as e:  # a broken linter must not stop the videos
                print(f"ka_check: linter at {path} failed to load: {e}", file=sys.stderr)
    return _lint or None


def screen_texts(story):
    """(where, text) for every on-screen text of the story."""
    out = []
    for i, s in enumerate(story.get("scenes") or []):
        where = f"scene {i} ({s.get('type')})"
        for k in FIELDS:
            if isinstance(s.get(k), str) and s[k].strip():
                out.append((f"{where} {k}", s[k]))
        for k in ("lines", "terminal"):
            out += [(f"{where} {k}", t) for t in s.get(k) or [] if isinstance(t, str)]
        for it in s.get("items") or []:
            if isinstance(it, str):
                out.append((f"{where} items", it))
            elif isinstance(it, dict):
                out += [(f"{where} items", it[k]) for k in ITEM_FIELDS if isinstance(it.get(k), str)]
        for k in ("field", "before", "after"):
            if isinstance(s.get(k), dict):
                out += [(f"{where} {k}", v) for v in s[k].values() if isinstance(v, str)]
        out += [(f"{where} svg text", t) for t in re.findall(r">([^<>]+)</text>", s.get("svg") or "")]
    if isinstance(story.get("cta"), str) and story["cta"].strip():
        out.append(("cta", story["cta"]))
    return out


def _kaeasy_findings(story):
    """(where, mode, finding) for every kaeasy finding: narration as article, screen text as social, the spoken
    text as speech (numbers in words, brands in Georgian letters: what the voice will actually read).

    Learned findings are also RECORDED here, which is the missing half of the loop. `lessons.promote_due`
    needs one firing outside the lesson's own evidence that a human judged ok, and nothing called
    `record_firings()`, so no lesson could ever gather that evidence and every one of them sat in shadow
    forever (found 2026-11-20). Recording happens at the one place every story passes through, so the
    evidence is collected whatever produced the text.

    A failure here must never stop a story: the record is bookkeeping, the findings are the product.
    """
    narration = story.get("narration", "")
    say = story.get("say") if isinstance(story.get("say"), dict) else {}
    jobs = [("narration", narration, "article")] + [(w, t, "social") for w, t in screen_texts(story)]
    try:
        jobs.append(("spoken text", normalize_ka.speech(narration, say), "speech"))
    except Exception:  # noqa: BLE001 - a normalisation problem is reported by the K rules, not here
        pass
    out = []
    for where, text, mode in jobs:
        found = kaeasy.check(text, mode)
        out += [(where, mode, f) for f in found]
    try:
        ref = str(story.get("id") or story.get("slug") or "") or None
        lessons_mod = kaeasy.lessons_module()
        if lessons_mod and ref:
            lessons_mod.record_firings([f for _, _, f in out], agent="veasy", ref=ref, mode="story")
    except Exception as e:  # noqa: BLE001 - evidence collection must never break a render
        print(f"kaeasy: record_firings failed: {type(e).__name__}: {e}", file=sys.stderr)
    return out


def _blocking(f):
    return f["check"] in LINT_RULES or f["check"] in kaeasy.strict_rules()


def warnings(story):
    """kaeasy findings that don't block (style, collocations, possible calques): shown to the agent, not enforced."""
    seen, out = set(), []
    for where, mode, f in _kaeasy_findings(story):
        key = (f["check"], f["snippet"])
        if not _blocking(f) and key not in seen:
            seen.add(key)
            out.append(f"kaeasy {f['check']} ({mode}): {where}: {f['message']} ({f['snippet'][:60]})")
    return out


def norm(s):
    return re.sub(r"[\W_]", "", s.lower())


def scene_words(story):
    """[(scene index, type, narration words until the next scene)] from the "at" anchors."""
    narration = story.get("narration", "")
    starts = normalize_ka.segments(narration, [s.get("at", "") for s in story.get("scenes") or []])
    if starts is None:
        return []  # check() already reports the bad anchor
    starts = starts + [len(normalize_ka.tokens(narration))]
    return [(i, s.get("type"), starts[i + 1] - starts[i]) for i, s in enumerate(story.get("scenes") or [])]


# K10: words that keep a claim a claim; an edit may move them, never lose them
QUALIFIERS = re.compile(r"თქმით|ცნობით|მიხედვით|განცხადებით|მონაცემ\w*|აცხადებ\w*|ამტკიცებ\w*|შესაძლოა|სავარაუდოდ|"
                        r"დაახლოებით|ზოგადად|ვარაუდ\w*|\d[\d.,%]*[-\s]?\w*მდე\b")  # "up to" only after a number


def qualifiers_lost(before, after):
    """K10 problems for qualifiers the edited narration has fewer of than the original."""
    count = lambda t: {q: len(re.findall(re.escape(q), t)) for q in set(QUALIFIERS.findall(t))}
    was, now = count(before), count(after)
    lost = [q for q, n in was.items() if now.get(q, 0) < n]
    return [f'K10: the edit dropped the qualifier "{q}": keep every qualifier of the original next to its claim'
            for q in lost]


def problems(story, art):
    p = []
    narration = story.get("narration", "")
    say = story.get("say") if isinstance(story.get("say"), dict) else {}
    texts = [("narration", narration)] + screen_texts(story)
    known = normalize_ka.names(say)
    known = set(known) | {w for k in known for w in k.split()}  # "1Password for Agents" covers "for"

    for where, t in texts:
        if re.search(r"(?<![ა-ჿ])თქვენ|გამოიწერეთ", t):
            p.append(f'K1: {where}: talk to the viewer as შენ, not თქვენ ("{t[:50]}")')
        if re.search(r"(?<![ა-ჿ])იფიქრებ(?![ა-ჿ])", t):
            p.append(f'K1: {where}: ask in the present tense, "შენ რას ფიქრობ?", not the future "რას იფიქრებ"')
        for m in IMPERIAL.finditer(t):
            p.append(f'K22: {where}: "{m.group(0)}" is not a unit Georgians use: say it in metric '
                     f'(კილოგრამი, გრამი, კილომეტრი, მეტრი, სანტიმეტრი, ლიტრი, °C)')
        if re.search(r"[—–]|!|\.\.\.|…", t):
            p.append(f'K12: {where}: no "!", "...", "…" or dashes (— –); use a comma, a colon or a hyphen ("{t[:50]}")')
        if re.search(r"[ა-ჿ]/[ა-ჿ]", t):
            p.append(f'K12: {where}: no slashes between words ("{t[:50]}")')
        for w in re.findall(r"(?<![A-Za-z0-9.@/_-])[a-z]{3,}(?![A-Za-z0-9.@/_])", t):
            if w not in known:
                p.append(f'K19: {where}: plain English word "{w}" in Georgian text: say it in Georgian or drop it '
                         f'(a real product name goes in "say")')

    article = norm(f'{art.get("title", "")} {art.get("description", "")} {art.get("text", "")}')
    quoted = [q for _, t in texts for q in re.findall(r"„([^“”\"]{3,})[“”\"]", t)]
    quoted += re.findall(r"(?:დაწერა|თქვა|წერს|განაცხადა):\s*„?([^.?„“]{6,})", narration)
    for q in dict.fromkeys(quoted):
        if norm(q) not in article:
            p.append(f'K14: "{q[:60]}" is quoted but not in the article word for word: use the article\'s exact words or drop it')

    for m in re.finditer(r"[^.!?]*[:;,]\s*[.!?](?=\s|$)", narration):  # „რევაზ ნადარიამ თქვა:.“ went out on 2026-12-18
        p.append(f'K14: "{m.group(0).strip()[-60:]}" stops before what was said: finish it with the article\'s words or drop it')

    for i, typ, n in scene_words(story):
        need = MIN_WORDS.get(typ, MIN_WORDS_DEFAULT)
        if n < need:
            p.append(f"K9: scene {i} ({typ}) gets only {n} narration words before the next scene, needs {need}: "
                     f"start it earlier or merge it with a neighbour, so it doesn't flash by")

    missing = normalize_ka.unspoken(narration, say)
    if missing:
        p.append(f'K20: add the Georgian spoken form of {", ".join(missing)} to "say" '
                 f'(e.g. {{"{missing[0]}": "<as a Georgian speaker says it>"}})')
    bad_say = [k for k, v in say.items() if not isinstance(v, str) or normalize_ka.LATIN.search(v)]
    if bad_say:
        p.append(f'K20: "say" values are Georgian letters only: {", ".join(map(str, bad_say))}')
    russian = [k for k, v in say.items() if isinstance(v, str) and RUSSIAN_LETTERS & set(re.split(r"[\s-]+", v))]
    if russian:
        ex = ", ".join(f"{ch} {normalize_ka.LETTERS.get(ch, '')}" for ch in ("E", "K", "O", "P", "T"))
        tpm = normalize_ka.spell("TPM")
        p.append(f'K20: "say" spells letters the Russian way for {", ".join(russian)}: use the English letter names '
                 f'({ex}: "TPM" = "{tpm}")')
    for cve in dict.fromkeys(IDS.findall(narration)):
        p.append(f'K15: the narration reads the identifier {cve} aloud: say "ხარვეზი" or "განახლება", keep the ID on screen')

    if kaeasy.available():
        seen = set()
        for where, mode, f in _kaeasy_findings(story):
            # Deduplicate on the FINDING, not on the sentence. The snippet is the whole sentence, so two
            # different defects in one sentence („ედავებდა ... ღობი“) shared a key and the second one was
            # silently dropped, which is how a story could ship with one of its two learned mistakes
            # unreported (found 2026-11-20). The word is what makes a finding distinct.
            key = (f["check"], f.get("word") or f["message"], f["snippet"])
            if _blocking(f) and key not in seen:
                seen.add(key)
                rule = LINT_RULES.get(f["check"], "KE")  # KE: a kaeasy strict rule with no K number of its own
                p.append(f"{rule}: {where}: {f['message']} ({f['snippet'][:60]})")
        return p
    check_text = lint()  # legacy: the Hub's ge_ka_lint.py, only when kaeasy is missing
    if check_text:
        seen = set()
        for where, t in texts:
            for f in check_text(t):
                rule = LINT_RULES.get(f.check)
                key = (f.check, f.snippet)
                if rule and key not in seen:
                    seen.add(key)
                    p.append(f"{rule}: {where}: {f.message} ({f.snippet[:60]})")
    return p
