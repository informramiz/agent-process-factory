"""What the source check says about the cites themselves, from the pinned bytes of the sources:

1. cite ranges: every `<source-id>:<first>[-<last>]` written anywhere in the model must name lines that exist in
   the pinned bytes of that source (first >= 1, first <= last, last <= the number of lines). Finding `cite-range`.
2. grounding: every rule's text is compared with the lines it cites (lib/grounding.py: numbers, tokens, modal
   words, ordering words, overlap). A rule with a problem is a finding `grounding`, unless `grounding.toml` pins
   exactly that problem list for exactly that text and cite (the pin goes stale with the text). A pin that no
   longer matches is `grounding-pin`.

Grounding is a heuristic: it finds text that does not follow its lines, it does not prove that it does.
Pure functions of the model and the bytes; no file or network access here."""
import hashlib
import re

from . import grounding as G
from .model import parse_cites


def line_count(data):
    """Number of lines of the pinned bytes (a last line without a newline counts)."""
    return data.count(b"\n") + (0 if not data or data.endswith(b"\n") else 1)


def _strings(node):
    if isinstance(node, str):
        yield node
    elif isinstance(node, dict):
        for v in node.values():
            yield from _strings(v)
    elif isinstance(node, (list, tuple)):
        for v in node:
            yield from _strings(v)


def cite_range_findings(m, good):
    """[(kind, subject, detail)] for each cite of a known source whose lines are not in the pinned bytes.
    `good` maps source id -> the pinned bytes (a source whose bytes could not be pinned is judged elsewhere)."""
    out = set()
    for sid, data in good.items():
        n = line_count(data)
        rx = re.compile(r"(?<![\w.~/-])%s:(\d+)(?:-(\d+))?(?![\w])" % re.escape(sid))
        for text in _strings({k: v for k, v in m.items() if k not in ("source", "ignored", "known")}):
            for a, b in rx.findall(text):
                first, last = int(a), int(b or a)
                shown = "%s:%s%s" % (sid, a, ("-" + b) if b else "")
                if first < 1 or last < first:
                    out.add(("cite-range", shown, "malformed range"))
                elif last > n:
                    out.add(("cite-range", shown, "past the end: %s has %d lines" % (sid, n)))
    return sorted(out)


def allowed_ids(m):
    base = set()
    for k in ("role", "stage", "gate", "rule", "conflict", "gap", "terminal", "source", "lane", "root"):
        for i in m.get(k, []):
            base.add(G.norm(i["id"]))
    for g in m.get("gate", []):
        for o in g.get("outcome", []):
            base.add(G.norm(o["id"]))
    return base


def rule_fingerprint(rule):
    return hashlib.sha256((rule.get("text", "") + "\0" + rule.get("cite", "")).encode()).hexdigest()


def sentence_problems(m, rule, good, base=None):
    """[(opening words, [problems])] of the flagged sentences of one rule, or None when its cited bytes are not
    pinned (the source drifted or is unreadable: reported by the other findings)."""
    base = allowed_ids(m) if base is None else base
    srcs = {s["id"]: s for s in m["source"]}
    try:
        cs = parse_cites(rule["cite"])
    except ValueError:
        return None
    lines, allowed = [], set(base)
    for sid, a, b in cs:
        if sid not in good or sid not in srcs:
            return None
        lines += good[sid].decode("utf-8", "replace").split("\n")[a - 1:b]
        path = srcs[sid]["path"]
        allowed |= {G.norm(path), G.norm(path.split("/")[-1])}
    got = [(s[:50].replace("\n", " "), ps) for s, ps in G.ground(rule["text"], lines, allowed, ranges=cs)]
    wrong = G.title_problems(rule.get("title", ""), lines)
    return got + ([("title " + rule["title"][:44], wrong)] if wrong else [])


def grounding_findings(m, good, pins=None):
    """Findings for every rule with a cite. `pins` is the list of {rule, fingerprint, sentences} of grounding.toml,
    sentences being [opening, problem, ...] rows."""
    pins = {p.get("rule"): p for p in (pins or [])}
    base = allowed_ids(m)
    out, used = [], set()
    rules = {r["id"]: r for r in m.get("rule", [])}
    for rid, r in sorted(rules.items()):
        if not r.get("cite"):
            continue
        got = sentence_problems(m, r, good, base)
        if got is None:
            continue
        pin = pins.get(rid)
        if pin is not None:
            used.add(rid)
            want = [(row[0], list(row[1:])) for row in pin.get("sentences", [])]
            if pin.get("fingerprint") == rule_fingerprint(r) and got == want:
                continue
            if not got:
                out.append(("grounding-pin", rid, "the rule is grounded now: remove its pin"))
            elif pin.get("fingerprint") != rule_fingerprint(r):
                out.append(("grounding-pin", rid, "the text or cite changed since the pin was made"))
            else:
                out.append(("grounding-pin", rid, "the pinned problems differ from the current ones"))
            continue
        if got:
            out.append(("grounding", rid, "; ".join("%s: %s" % (o, ", ".join(ps)) for o, ps in got)[:300]))
    for rid in sorted(set(pins) - used):
        if rid not in rules:
            out.append(("grounding-pin", rid, "pin for a rule that does not exist"))
    return out


def findings(m, good, pins=None):
    return cite_range_findings(m, good) + grounding_findings(m, good, pins)
