"""Load the hand-edited TOML model into plain dicts and build lookups."""
import re
import tomllib
from pathlib import Path

from .common import MODEL_DIR

KINDS = ("PASS", "FAIL-defect", "FAIL-nodefect", "BLOCKED", "VOID", "RETRY",
         "ESCALATE", "WAIVE", "REJECT", "CARRY", "BYPASS", "ERROR")
CAUSES = ("tool", "device", "quota", "unstated")
GATE_KINDS = ("scripted", "rule-only", "habit", "bypass")
OWNERSHIP = ("model-owned", "referenced")
# Closed list: kind -> (required fields, optional fields). A rule always carries one.
ENFORCEMENT = {"script": (("cite",), ("note",)), "header-only": (("cite",), ("note",)), "workflow": (("cite",), ("note",)),
               "none-found": (("searched",), ("note",)), "none-in-model": ((), ("note",)), "not-read": (("script",), ("note",)),
               "none-named": ((), ("note",)), "human": (("by",), ("note",))}
# What kind of content a rule or step is. Optional in a model unless factory.toml says [schema] require_basis.
#   observed: a source of the team says it (the cite is that source)
#   default: a setting the factory ships that a team may change (the cite is the document that states the default)
#   proposed: an improvement nobody does yet (the cite is the document that proposes it)
#   policy: a document says it; enforced: a script or tool refuses; practice: what the team does, with evidence
BASIS = {"policy": "policy", "enforced": "enforced",
         "practice": "practice", "observed": "observed practice", "default": "configurable default", "proposed": "proposed improvement"}


def basis_tag(x):
    """'[observed practice] ' for an item that carries a basis, '' for one that does not (its output stays the same)."""
    return "[%s] " % BASIS[x["basis"]] if x.get("basis") in BASIS else ""


TITLE_MAX = 70
# A title that ends on one of these words (or on , : ; - /) stops mid-phrase. Articles, prepositions and
# conjunctions need a following noun; auxiliaries and modals need a following verb; "unless", "every",
# "each", "any", "all", "no" and "not" need a following clause; "supports", "requires", "needs", "fail"
# and "fails" are verbs that read as cut-off when nothing follows them.
DANGLING = frozenset("""a an the of to in on at by for from with without within and or but nor if unless until
    when while whether that which who whose is are was were be been being has have had do does did must should
    may can could would will shall might not never every each any all no than as per via vs into onto over
    under after before between about against supports support requires needs fail fails""".split())
# A title that is only one of these says nothing about what the rule requires.
GENERIC_TITLES = frozenset(t.lower() for t in (
    "Gate", "Gates", "Rule", "Rules", "Checks", "Check", "Process", "Policy", "Release",
    "Release gate", "Review", "Testing", "Test", "Tests", "Overview", "Notes", "Script", "Workflow", "Hook"))


BARE_TAILS = frozenset("gate check cut script rule workflow".split())


# A none-found claim must name a file it looked in; this is the shape of one.
SEARCHED_FILE = re.compile(r"[\w./-]+\.(?:py|sh|mjs|js|ts|yml|yaml|kt|rb)\b")


def enforcement_text(e):
    """One plain line for a rule's enforcement field; used by every page and by the loader."""
    k = e.get("kind")
    if k == "script":
        line = "Enforced by script %s." % e["cite"]
    elif k == "header-only":
        line = "Script header read, body not read: %s." % e["cite"]
    elif k == "workflow":
        line = "Enforced by workflow %s." % e["cite"]
    elif k == "none-found":
        line = "No enforcing script or workflow found."
    elif k == "none-in-model":
        line = "No enforcing script in this model."
    elif k == "not-read":
        line = "Enforcing script not read: %s." % e["script"]
    elif k == "none-named":
        line = "The source names no enforcing script; none was read."
    else:
        line = "Done by a person: %s." % e["by"]
    return line + (" " + e["note"] if e.get("note") else "")


def _baseline_only(data):
    """baseline.toml is generated: only [[known]] with string root and path is accepted."""
    extra = sorted(set(data) - {"known"})
    if extra:
        raise ValueError("baseline.toml: only the 'known' key is allowed, found %s" % ", ".join(extra))
    known = data.get("known", [])
    if not isinstance(known, list):
        raise ValueError("baseline.toml: 'known' must be a list of tables")
    for x in known:
        if not isinstance(x, dict) or set(x) != {"root", "path"} or not all(isinstance(v, str) for v in x.values()):
            raise ValueError("baseline.toml: every known entry must have exactly string root and path: %r" % (x,))
    return data


def load(model_dir=MODEL_DIR):
    model_dir = Path(model_dir)
    m = {}
    known = ("roles", "lanes", "sources", "qa", "release",
             "rules", "conflicts", "gaps", "baseline", "playbook", "sheets")
    # Any other model/<name>.toml (a lane file of your own) is read after the known ones, in name order.
    extra = sorted(p.stem for p in model_dir.glob("*.toml") if p.stem not in known)
    for name in known + tuple(extra):
        path = model_dir / (name + ".toml")
        if not path.exists() and (name in ("release", "baseline", "playbook", "sheets")):
            continue
        with open(path, "rb") as f:
            data = tomllib.load(f)
        if name == "baseline":
            data = _baseline_only(data)
        for key, val in data.items():
            if isinstance(val, list) and isinstance(m.get(key), list):
                m[key] = m[key] + val
            else:
                m[key] = val
    for key in ("role", "lane", "root", "source", "discover", "stage", "gate",
                "terminal", "handoff", "rule", "conflict", "gap", "bypass", "ignored", "known",
                "playbook_file", "playbook_doc", "sheet", "sheet_actor", "sheet_step", "sheet_overlap_row"):
        m.setdefault(key, [])
    m["ignored"] = m["ignored"] + inventory_ignored(m)
    return m


def inventory_ignored(m):
    """An excluded playbook file is pinned and kept out of discovery exactly like an ignored file; it also carries
    the line that shows its reason, which the check re-reads."""
    root = (m.get("playbook_scope") or {}).get("root", "playbook")
    return [{"root": root, "path": f.get("path"), "sha256": f.get("sha256"), "inventory": True,
             "reason": "playbook inventory, excluded as %s: %s" % (f.get("reason"), f.get("evidence_text")),
             "evidence_line": f.get("evidence_line"), "evidence_text": f.get("evidence_text")}
            for f in m.get("playbook_file", []) if f.get("disposition") == "excluded"]


_CITE = re.compile(r"([A-Za-z0-9][A-Za-z0-9._-]*):([0-9]+)(?:-([0-9]+))?")


def parse_cites(text):
    """'a:1-3, b:5' -> [(source, first, last)]. The one strict parser of every citation: each part is exactly
    `<source id>:<line>` or `<source id>:<first>-<last>` (lines count from 1, a range runs forward). Anything
    else (no colon, no number, a dangling `-`, a doubled range, stray spaces, an empty part) raises ValueError
    naming the part. An absent or blank text is no citation: [] (cite_problem refuses it where one is required)."""
    if text is None or (isinstance(text, str) and not text.strip()):
        return []
    if not isinstance(text, str):
        raise ValueError("not a citation: %r" % (text,))
    out = []
    for part in [p.strip() for p in text.split(",")]:
        got = _CITE.fullmatch(part)
        if not got:
            raise ValueError("not a citation: %r" % part)
        src, a, b = got.group(1), int(got.group(2)), got.group(3)
        if a < 1 or (b is not None and int(b) < a):
            raise ValueError("bad line range: %r" % part)
        out.append((src, a, int(b) if b is not None else a))
    return out


def cite_problem(text, source_ids):
    """Why `text` is not a usable citation of a declared source, or '' when it is. Used by build validation and
    by the check, for every citation field of every item whoever owns it."""
    try:
        cites = parse_cites(text)
    except ValueError as e:
        return str(e)
    if not cites:
        return "empty citation"
    unknown = sorted({src for src, _, _ in cites if src not in source_ids})
    return "cites unknown source %s" % ", ".join(unknown) if unknown else ""


def declared_cites(m):
    """[(owner, text, required)] for every citation field the model declares: roles, stages, gates, outcomes
    (cite and next_step_cite), hand-offs, rules (cite and the cite of a script, header-only or workflow
    enforcement), conflicts (both sides and settled_by), gaps (cite and each proof), bypasses."""
    out = []

    def add(owner, text, required=True):
        if text or required:
            out.append((owner, text, required))

    for r in m.get("role", []):
        add("role %s" % r.get("id"), r.get("cite"))
    for s in m.get("stage", []):
        add("stage %s" % s.get("id"), s.get("cite"))
    for g in m.get("gate", []):
        add("gate %s" % g.get("id"), g.get("cite"))
    for t in m.get("terminal", []):
        add("terminal %s" % t.get("id"), t.get("cite"), False)  # optional, but never malformed
    for o in (outcomes(m) if "gate" in m else []):
        add("outcome %s" % o.get("id"), o.get("cite"))
        add("outcome %s next step" % o.get("id"), o.get("next_step_cite"), False)
    for h in m.get("handoff", []):
        add("handoff %s" % h.get("id"), h.get("cite"))
    for r in m.get("rule", []):
        add("rule %s" % r.get("id"), r.get("cite"), r.get("owner") == "referenced")
        e = r.get("enforcement")
        if isinstance(e, dict) and e.get("kind") in ("script", "header-only", "workflow"):
            add("rule %s enforcement" % r.get("id"), e.get("cite"))
    for c in m.get("conflict", []):
        add("conflict %s side a" % c.get("id"), c.get("a_cite"))
        add("conflict %s side b" % c.get("id"), c.get("b_cite"))
        add("conflict %s settled_by" % c.get("id"), c.get("settled_by"), False)
    for g in m.get("gap", []):
        add("gap %s" % g.get("id"), g.get("cite"), False)
        for i, p in enumerate(g.get("proof") or []):
            if isinstance(p, dict):
                add("gap %s proof %d" % (g.get("id"), i + 1), p.get("cite"))
    for b in m.get("bypass", []):
        add("bypass %s" % b.get("name"), b.get("cite"))
    return out


def cite_findings(m):
    """[(kind, subject, detail)] for every declared citation that is not a usable citation of a declared
    source. Fail closed: a citation of an unknown source, without citation syntax, or with a dangling range is a
    finding of kind `bad-cite`."""
    ids = {s["id"] for s in m.get("source", []) if isinstance(s, dict) and "id" in s}
    out = set()
    for owner, text, _ in declared_cites(m):
        why = cite_problem(text, ids)
        if why:
            out.add(("bad-cite", owner, why))
    return sorted(out)


def outcomes(m):
    """Flat list of outcomes, each with gate and stage ids attached (copies)."""
    res = []
    for g in m["gate"]:
        for o in g.get("outcome", []):
            d = dict(o)
            d["gate"] = g["id"]
            d["stage"] = g.get("stage")
            res.append(d)
    return res


CLOSED_STATUSES = ("owner-decided", "settled")


def open_conflicts_by_rule(m):
    """{rule id: [open conflict, ...]} for every rule named in `affects` of an open conflict."""
    res = {}
    for c in m["conflict"]:
        if c["status"] not in CLOSED_STATUSES:
            for a in c.get("affects", []):
                res.setdefault(a, []).append(c)
    return res


def by_id(items):
    return {i["id"]: i for i in items if isinstance(i, dict) and "id" in i}


def stage_edges(m):
    """(from_stage, outcome_or_None, to) for every way forward, in file order."""
    edges = []
    gates = by_id(m["gate"])
    for s in m["stage"]:
        if s.get("next"):
            edges.append((s["id"], None, s["next"]))
        if s.get("gate") in gates:
            for o in gates[s["gate"]].get("outcome", []):
                edges.append((s["id"], o, o.get("to")))
    return edges
