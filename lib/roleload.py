"""Per-role minimum load list: which skills, rule files, scripts and documents a role must read, derived only from
the model. A role needs a source when one of its stages cites it, when a gate on one of its stages cites it (the gate,
its outcomes, or its script_ref), or when one of the rules that name the role cites it or cites the line that enforces it.
Pure and deterministic: same model, same bytes."""
import json
import re

from .model import by_id, parse_cites

SKILL = re.compile(r"(?:^|/)skills/([^/]+)/SKILL\.md$")
KINDS = (("skill", "Skills"), ("rule-file", "Rule files"), ("script", "Scripts"), ("document", "Documents"))


def _kind(path):
    if SKILL.search(path):
        return "skill", SKILL.search(path).group(1)
    if path.startswith("rules/"):
        return "rule-file", path
    if path.startswith("scripts/"):
        return "script", path
    return "document", path


def _ids(cite):
    try:
        return {c[0] for c in parse_cites(cite or "")}
    except ValueError:
        return set()


def stage_sources(m, stage_id):
    """Source ids a stage depends on: its own cite, plus its gates' cites, their outcomes' cites and script_ref."""
    ids = _ids(next((s.get("cite") for s in m["stage"] if s["id"] == stage_id), ""))
    for g in m["gate"]:
        if g.get("stage") != stage_id:
            continue
        ids |= _ids(g.get("cite"))
        if g.get("script_ref"):
            ids.add(g["script_ref"])
        for o in g.get("outcome", []):
            ids |= _ids(o.get("cite"))
    return ids


def rule_sources(r):
    """Source ids a rule depends on: its own cite, its ref, and the lines that enforce it (a script,
    workflow or header-only enforcement carries a cite). The enforcing script is part of what every
    role the rule names must read."""
    return _ids(r.get("cite")) | _ids((r.get("enforcement") or {}).get("cite")) \
        | ({r["ref"]} if r.get("ref") else set())


def role_load(m):
    """[{role, name, items: {kind: [{name, source, path, stages, rules}]}, stage_count, rule_count}], model order."""
    src = by_id(m["source"])
    out = []
    for role in m["role"]:
        hit = {}  # source id -> {"stages": set, "rules": set}

        def add(sid, key, ident):
            if sid in src:
                hit.setdefault(sid, {"stages": set(), "rules": set()})[key].add(ident)

        stages = [s for s in m["stage"] if s.get("owner") == role["id"]]
        rules = [r for r in m["rule"] if role["id"] in r.get("roles", [])]
        for s in stages:
            for sid in stage_sources(m, s["id"]):
                add(sid, "stages", s["id"])
        for r in rules:
            for sid in rule_sources(r):
                add(sid, "rules", r["id"])
        items = {k: [] for k, _ in KINDS}
        for sid in sorted(hit):
            kind, name = _kind(src[sid]["path"])
            items[kind].append({"name": name, "source": sid, "path": "%s/%s" % (src[sid]["root"], src[sid]["path"]),
                                "stages": sorted(hit[sid]["stages"]), "rules": sorted(hit[sid]["rules"])})
        for k in items:
            items[k].sort(key=lambda x: (x["name"], x["source"]))
        out.append({"role": role["id"], "name": role["name"], "items": items,
                    "stage_count": len(stages), "rule_count": len(rules)})
    return out


def role_load_json(m, rev):
    return json.dumps({"stamp": "factory-revision: %s" % rev, "roles": role_load(m)},
                      indent=1, sort_keys=True, ensure_ascii=False) + "\n"


def role_load_blocks(m):
    from . import blocks as B
    b = [B.h1("Minimum load per role"),
         B.p("For each role: the skills, rule files, scripts and documents that its stages and its rules cite. "
             "A role reads these and nothing else to do its part. Derived from the model on every build; "
             "agent/role-load.json holds the same list. A source with no rule or stage naming the role is not on its list.")]
    for r in role_load(m):
        b.append(B.h2("%s (%s)" % (r["name"], r["role"])))
        total = sum(len(v) for v in r["items"].values())
        if not total:
            b.append(B.p("Nothing is cited for this role: %d stages, %d rules." % (r["stage_count"], r["rule_count"])))
            continue
        b.append(B.p("%d stages and %d rules name this role; %d sources are cited." % (r["stage_count"], r["rule_count"], total)))
        for kind, label in KINDS:
            if r["items"][kind]:
                b.append(B.table([label, "Source", "Stages", "Rules"],
                                 [[i["name"], i["source"], len(i["stages"]), len(i["rules"])] for i in r["items"][kind]]))
    return b
