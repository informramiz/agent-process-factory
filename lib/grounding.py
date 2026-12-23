"""Rule grounding check: does the text of a rule say what the lines it cites say?

Independent of the model's own checks. It reads the pinned source lines a text cites and tests:
1. every token (a number with its unit, a backticked or code-like token, a status word in capitals, an
   id) in the text occurs in those lines;
2. every sentence shares enough content words with those lines (THRESHOLD);
3. every modal or negation word of a sentence (must, never, only, every, may, no, not, ...) is
   supported by the source sentences that sentence leans on.

Pure functions: the caller supplies the cited lines. No file or network access here."""
import re
import unicodedata

THRESHOLD = 0.50     # minimum share of a sentence's content words found in the cited lines
MIN_WORDS = 3        # a sentence with fewer content words is judged by tokens and modals only

_SPELLED = {"zero": 0, "one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6, "seven": 7, "eight": 8,
            "nine": 9, "ten": 10, "eleven": 11, "twelve": 12, "fifteen": 15, "twenty": 20, "thirty": 30,
            "sixty": 60, "hundred": 100}
_SYNONYMS = {1: ("once", "single", "a ", "an ", "one"), 2: ("twice", "both", "pair", "double", "second", "two"),
             3: ("thrice", "third", "three")}
_UNITS = {"min": "min", "mins": "min", "minute": "min", "minutes": "min", "s": "s", "sec": "s", "secs": "s",
          "second": "s", "seconds": "s", "h": "h", "hr": "h", "hrs": "h", "hour": "h", "hours": "h", "day": "d",
          "days": "d", "week": "w", "weeks": "w", "month": "mo", "months": "mo", "byte": "b", "bytes": "b",
          "kb": "kb", "mb": "mb", "gb": "gb", "px": "px", "%": "%", "percent": "%", "line": "line",
          "lines": "line", "round": "round", "rounds": "round", "time": "time", "times": "time",
          "attempt": "time", "attempts": "time", "run": "run", "runs": "run", "retry": "time", "retries": "time",
          "file": "file", "files": "file", "locale": "locale", "locales": "locale", "screenshot": "shot",
          "screenshots": "shot", "char": "char", "chars": "char", "characters": "char", "character": "char",
          "word": "word", "words": "word", "item": "item", "items": "item", "step": "step", "steps": "step",
          "gate": "gate", "gates": "gate", "rows": "row", "row": "row", "case": "case", "cases": "case",
          "device": "dev", "devices": "dev", "dp": "dp", "sp": "sp", "x": "x", "k": "k"}

# word -> class; a class in the text must be supported by a word of a compatible class in the source.
_MODAL_CLASS = {}
for _cls, _words in {
        "must": "must mustn't shall required requires require needs need needed mandatory always",
        "never": "never not no cannot can't don't doesn't isn't won't without refuse refuses refused forbid "
                 "forbidden banned stop stops none nor neither nothing prohibited block blocks blocked reject rejects "
                 "rejected fail fails failed unless missing instead exempt exempts omit omitted skip skipped "
                 "n't",
        "only": "only alone solely exclusively sole just",
        "every": "every each all any whole both",
        "may": "may can optional allowed permitted might could",
        "should": "should recommended prefer preferably default"}.items():
    for _w in _words.split():
        _MODAL_CLASS.setdefault(_w, _cls)
# "may not" / "must not" are negations as well
_COMPAT = {"must": {"must", "only", "every", "should"}, "never": {"never"}, "only": {"only", "must", "never"},
           "every": {"every", "must", "only", "may"}, "may": {"may", "should"}, "should": {"should", "must", "may"}}

STOP = frozenset("""a an the of to in on at by for from with and or but if that this these those it its is are was were
be been being has have had do does did will would shall can could may might must should not no nor as than then
so such into onto over under after before between about against via per also only each every any all both more
most other another one two there their they them we our you your he she his her which who whom whose what when
where while whether until unless without within""".split())

_QUOTES = str.maketrans({"‘": "'", "’": "'", "“": '"', "”": '"', "–": "-", "—": "-",
                         "−": "-", "‑": "-", " ": " ", "→": "->", "…": "..."})


def norm(s):
    """Lower case, NFKC, straight quotes and dashes, no carriage returns, no markdown emphasis, one space."""
    s = unicodedata.normalize("NFKC", s).translate(_QUOTES).replace("\r", "")
    s = s.replace("**", "").replace("__", "_")
    return re.sub(r"\s+", " ", s.lower()).strip()


def _sep(s):
    """Comparison form: separators (- _ space .) unified, so 'my-doc', 'my doc' and 'my_doc' agree."""
    return re.sub(r"[\s_./-]+", " ", s.replace("`", "")).strip()


def sentences(text):
    parts = re.split(r"(?<=[.!?;])\s+(?=[A-Z0-9`(\"'<])|\n+", text.replace("\r", ""))
    return [p.strip() for p in parts if p and p.strip()]


def source_sentences(lines):
    """Sentences of the cited lines. A line that starts a bullet or heading starts a sentence."""
    out, cur = [], ""
    for ln in lines:
        s = ln.rstrip()
        if not s.strip():
            if cur:
                out.append(cur)
            cur = ""
            continue
        if re.match(r"\s*([-*+]|\d+[.)]|#+)\s", s) or s.lstrip().startswith("|"):
            if cur:
                out.append(cur)
            cur = ""
        cur = (cur + " " + s.strip()).strip()
    if cur:
        out.append(cur)
    res = []
    for p in out:
        res += [x.strip() for x in re.split(r"(?<=[.!?;:])\s+", p) if x.strip()]
    return res


def stem(w):
    for suf in ("ing", "ed", "es", "s"):
        if len(w) > len(suf) + 3 and w.endswith(suf):
            return w[:-len(suf)]
    return w


def content(s):
    ws = re.findall(r"[a-z][a-z'-]{2,}", norm(s))
    return {stem(w) for w in ws if w not in STOP}


# --- tokens ---------------------------------------------------------------------------------------------

_BACKTICK = re.compile(r"`([^`\n]+)`")
_NUMBER = re.compile(r"(?<![\w.:/-])(\d+(?:\.\d+)?)(?:\s*(%|[a-zA-Z]+))?(?![\w/])")
_SPELLED_RX = re.compile(r"\b(" + "|".join(_SPELLED) + r")\b(?:\s+(?:(?:[a-z]+)\s+){0,1}([a-z]+))?", re.I)
_CAPS = re.compile(r"(?<![\w-])([A-Z][A-Z0-9]{2,}(?:[-_/][A-Z0-9]+)*)(?![\w-]|\.[a-z])")
_PATHROOT = r"(?:docs|scripts|lib|tools|config|reports|qa|skills|\.githooks|\.github|folder|app|src|ios|android|fastlane|data|templates)"
_CODEY = re.compile(r"(?<![\w`./-])(--?[a-z][\w-]*|(?:" + _PATHROOT + r"/[\w.<>-]+(?:/[\w.<>-]*)*|[\w.-]+(?:/[\w.<>-]+)+/)|"
                    r"[\w-]+\.(?:py|sh|md|json|toml|tsv|csv|yml|yaml|txt|js|mjs|ts|kt|rb|html|log)\b|"
                    r"[a-z]+(?:_[a-z0-9]+)+|[A-Za-z]{1,6}-\d+(?::\d+)?(?![\w:]))")
_ID_WORDS = re.compile(r"[a-z][a-z0-9]*(?:[-_.][a-z0-9]+)*\Z")


def unit_of(w):
    return _UNITS.get((w or "").lower())


_LIST_MARK = re.compile(r"(?:(?<=\s)|^)\(\d{1,2}\)")
_GROUPED = re.compile(r"(?<![\w.,])(\d{1,3}(?:,\d{3})+)(?![\w,]|\.\d)")


def _ungroup(text):
    """300,000 and 300000 are one number: drop the thousands separators before numbers are read."""
    return _GROUPED.sub(lambda m: m.group(1).replace(",", ""), text)


def number_tokens(text):
    """[(value, unit class or None, shown)] for digits and spelled numbers of a text. Line numbers
    (see line_refs) are not counted here."""
    text = _LIST_MARK.sub(" ", strip_line_refs(_ungroup(text)))
    out = []
    for m in _NUMBER.finditer(text):
        u = unit_of(m.group(2))
        out.append((float(m.group(1)), u, (m.group(1) + " " + m.group(2)) if u else m.group(1)))
    for m in _SPELLED_RX.finditer(text):
        w = m.group(1).lower()
        if w == "one":
            continue  # "one" is mostly a pronoun or a determiner; digits and the other words carry the numbers
        nxt = m.group(2)
        u = unit_of(nxt)
        out.append((float(_SPELLED[w]), u, (w + " " + nxt) if u else w))
    return out


# A line number written in a text: "line 32", "lines 1-6, 120-175 and 332", "header line 18", or a cite
# written as source:line. These are checked against the lines the rule itself cites, not against the text.
_LINE_LIST = re.compile(r"\blines?\s+(\d+(?:-\d+)?(?:(?:\s*,\s*|\s+and\s+|\s*;\s*)\d+(?:-\d+)?)*)", re.I)
_CITE_IN_TEXT = re.compile(r"(?<![\w.-])([A-Za-z~][\w.~/-]*):(\d+(?:-\d+)?)(?![\w])")


def strip_line_refs(text):
    text = _CITE_IN_TEXT.sub(" ", text)
    return _LINE_LIST.sub(" ", text)


def line_refs(text):
    """[(source id or None, first, last)] for every line number a text names."""
    out = []
    for m in _CITE_IN_TEXT.finditer(text):
        a, _, b = m.group(2).partition("-")
        out.append((m.group(1), int(a), int(b or a)))
    for m in _LINE_LIST.finditer(text):
        for part in re.split(r"\s*,\s*|\s+and\s+|\s*;\s*", m.group(1)):
            a, _, b = part.partition("-")
            out.append((None, int(a), int(b or a)))
    return out


def line_ref_problems(text, ranges):
    bad = []
    for src, a, b in line_refs(text):
        ok = any((src is None or src == s) and a >= x and b <= y for s, x, y in (ranges or []))
        if not ok:
            bad.append("line %s%d%s not in the cited lines" % ((src + ":") if src else "", a, ("-%d" % b) if b != a else ""))
    return bad


def _source_numbers(src):
    """{(value, unit class or None)} for every number or spelled number of the source, plus synonyms."""
    vals = set()
    for v, u, _ in number_tokens(src):
        vals.add((v, u))
        vals.add((v, None))
    s = norm(src)
    for w, n in _SPELLED.items():
        for m in re.finditer(r"\b%s\b(?:\s+(?:[a-z]+\s+)?([a-z]+))?" % w, s):
            u = unit_of(m.group(1))
            vals.add((float(n), u))
            vals.add((float(n), None))
    for n, words in _SYNONYMS.items():
        for w in words:
            if re.search(r"\b%s\b" % w.strip(), s):
                vals.add((float(n), None))
                m = re.search(r"\b%s\b\s+(?:[a-z]+\s+)?([a-z]+)" % w.strip(), s)
                if m:
                    vals.add((float(n), unit_of(m.group(1))))
    return vals


def number_problems(text, src):
    have = _source_numbers(src)
    bad = []
    for v, u, shown in number_tokens(text):
        if (v, u) in have:
            continue
        if u is None or (v, None) not in have:
            bad.append("number %s" % shown)
        else:
            # same number in the source but with another unit: only a problem when the source gives units
            # to that number at all and none matches
            units = {x for x in have if x[0] == v and x[1] is not None}
            if units:
                bad.append("number %s (unit)" % shown)
    return bad


def code_tokens(text):
    """Backticked tokens, code-like tokens and status words in capitals, as (shown, comparison form)."""
    out, seen = [], set()
    for m in _BACKTICK.finditer(text):
        out.append(m.group(1).strip())
    rest = strip_line_refs(_BACKTICK.sub(" ", text))
    for rx in (_CODEY, _CAPS):
        for m in rx.finditer(rest):
            out.append(m.group(1).strip().rstrip(".,;:)"))
    res = []
    for t in out:
        if not t or t in seen:
            continue
        seen.add(t)
        res.append(t)
    return res


def token_supported(tok, src_norm, src_sep, allowed):
    n = norm(tok.replace("`", ""))
    if not n:
        return True
    if n in allowed or _sep(n) in allowed:
        return True
    if n in src_norm:
        return True
    k = _sep(n)
    if k and re.search(r"(?<![a-z0-9])%s(?![a-z0-9])" % re.escape(k), src_sep):
        return True
    # a backticked token with several words: every word must occur
    words = [w for w in re.split(r"[\s,]+", n) if len(w) > 1]
    if len(words) > 1 and all(w in src_norm for w in words):
        return True
    return False


def token_problems(text, src, allowed):
    sn = norm(src)
    ss = _sep(sn)
    bad = ["token %s" % t for t in code_tokens(text) if not token_supported(t, sn, ss, allowed)]
    bad += number_problems(text, src)
    return bad


# --- modal words ----------------------------------------------------------------------------------------

def modal_classes(sentence):
    n = norm(sentence)
    cls = set()
    for w in re.findall(r"[a-z']+", n):
        c = _MODAL_CLASS.get(w)
        if c:
            cls.add(c)
    if "n't" in n:
        cls.add("never")
    if re.search(r"\b(may|must|should|can|could) not\b", n):
        cls.add("never")
    return cls


def supporting(sentence, src_sents):
    """Source sentences a text sentence leans on: those sharing at least two content words with it."""
    cw = content(sentence)
    need = 2 if len(cw) >= 2 else 1
    return [s for s in src_sents if len(cw & content(s)) >= need]


def modal_problems(sentence, src_sents, src_all):
    cls = modal_classes(sentence)
    if not cls:
        return []
    near = " ".join(supporting(sentence, src_sents))
    have_near = modal_classes(near) if near else set()
    have_all = modal_classes(src_all)
    bad = []
    for c in sorted(cls):
        # the sentence's own supporting source sentences first; the whole cited range as the wider net
        ok = (_COMPAT[c] & have_near) or c in have_near
        if not ok and (not near or c == "never"):
            # no source sentence leaned on, or a negation (paraphrased freely: no, not, without, never):
            # the whole cited range is the net
            ok = (_COMPAT[c] & have_all) or c in have_all
        if not ok:
            bad.append("modal %s" % c)
    return bad


# --- ordering words -------------------------------------------------------------------------------------

# "A before B" and "A after B" say opposite things with the same words; a text that says "after" where the cited
# lines say only "before" (or the reverse) is flagged. Heuristic: a source that has both words supports both.
_ORDER_CLASS = {"before": "before", "prior to": "before", "ahead of": "before", "first": "before",
                "after": "after", "following": "after", "then": "after", "afterwards": "after"}
_ORDER_RX = re.compile(r"\b(prior to|ahead of|before|first|after|following|"
                       r"then|afterwards)\b")
_NOT_ORDER = re.compile(r"\b(the following|as follows|(?:the|a|an|this|that|its|their|each|every|of|at|in) first)\b")


def order_classes(sentence):
    n = _NOT_ORDER.sub(" ", norm(sentence))
    return {_ORDER_CLASS[w] for w in _ORDER_RX.findall(n)}


def order_problems(sentence, src_sents, src_all):
    """A reversed order: the text says before (or first) where the lines it leans on say only after (or then), or
    the reverse. Flagged only when the source sentences it leans on AND the whole cited range both lack the word
    and both have the opposite one, so a text that folds several source sentences into a sequence is not flagged."""
    cls = order_classes(sentence)
    if len(cls) != 1:  # no order word, or both: a sequence of steps, not one claim that could be reversed
        return []
    near = " ".join(supporting(sentence, src_sents))
    have_near, have_all = order_classes(near), order_classes(src_all)
    if not near or not have_near or not have_all:
        return []
    return ["order %s" % c for c in sorted(cls) if c not in have_near and c not in have_all]


# --- one text -------------------------------------------------------------------------------------------

def overlap(sentence, src_content):
    cw = content(sentence)
    if len(cw) < MIN_WORDS:
        return None, cw
    return len(cw & src_content) / len(cw), cw


# --- titles ---------------------------------------------------------------------------------------------

_AFFIRM = re.compile(r"\b(?:may|can|must|shall|should|might|could|always)\s+(?!not\b|never\b)([a-z]+)")
_DENY = re.compile(r"\b(?:(?:may|can|must|shall|should)\s+(?:not|never)|never|cannot|can't|mustn't|do not|don't)\s+([a-z]+)")


def _verbs(rx, text):
    return {stem(v) for v in rx.findall(norm(text))}


def title_problems(title, src_lines):
    """A title that reverses its cited lines: it permits or demands a verb they only forbid, or forbids one they
    only permit or demand. A heuristic on the verb after the modal, not a proof that a title is right."""
    src = "\n".join(src_lines)
    yes, no = _verbs(_AFFIRM, src), _verbs(_DENY, src)
    probs = ["reverses the prohibition of %s" % v for v in sorted(_verbs(_AFFIRM, title) & (no - yes))]
    probs += ["forbids %s, which the source allows" % v for v in sorted(_verbs(_DENY, title) & (yes - no))]
    return probs


def ground(text, src_lines, allowed=frozenset(), threshold=None, ranges=None):
    """[(sentence, [problem, ...])] for a text and its cited lines. [] means grounded. `ranges` are the
    cited (source, first, last) triples, against which line numbers named in the text are checked."""
    th = THRESHOLD if threshold is None else threshold
    src = "\n".join(src_lines)
    src_sents = source_sentences(src_lines)
    src_content = content(src)
    out = []
    for s in sentences(text):
        probs = token_problems(s, src, allowed)
        if ranges is not None:
            probs += line_ref_problems(s, ranges)
        ratio, _ = overlap(s, src_content)
        if ratio is not None and ratio < th:
            probs.append("overlap %.2f" % ratio)
        probs += modal_problems(s, src_sents, src)
        probs += order_problems(s, src_sents, src)
        if probs:
            out.append((s, probs))
    return out


def distribution(text, src_lines):
    """Per-sentence overlap ratios, for measuring a threshold."""
    sc = content("\n".join(src_lines))
    return [r for r in (overlap(s, sc)[0] for s in sentences(text)) if r is not None]
