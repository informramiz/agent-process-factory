"""Turn the model into the full output tree (dict of relative path -> text)."""
import json
from xml.sax.saxutils import escape

from . import blocks as B
from . import config, graphics, roleload, sheets
from .common import sha256_bytes
from .model import CLOSED_STATUSES, basis_tag, by_id, enforcement_text, open_conflicts_by_rule, outcomes, parse_cites
from .graphics import outcome_text, _names

CLOSED = CLOSED_STATUSES

CSS = ("body{font:16px/1.45 sans-serif;margin:0 auto;max-width:720px;padding:12px;"
       "color:#1f2328;background:#fff}h1{font-size:1.4em}h2{font-size:1.15em;margin-top:1.6em}"
       ".tw{overflow-x:auto}table{border-collapse:collapse;font-size:.85em}"
       "td,th{border:1px solid #8c959f;padding:4px 6px;text-align:left;vertical-align:top}"
       ".pic svg{width:100%;height:auto}"
       "@media (prefers-color-scheme:dark){body{color:#e6edf3;background:#0d1117}"
       "td,th{border-color:#6e7681}}")


def _cites(c):
    return c or ""


def stamp(text, rev, kind):
    if kind == "txt":
        return "factory-revision: %s\n%s" % (rev, text)
    return text


def undecided_banner(c):
    return ("UNDECIDED (%s): %s A: %s [%s] B: %s [%s]"
            % (c["id"], c["question"], c["a_text"], c["a_cite"], c["b_text"], c["b_cite"]))


def _undecided_text(m, rid):
    return "".join(undecided_banner(c) + " " for c in open_conflicts_by_rule(m).get(rid, []))


def _rule_items(m, rules):
    return B.ul("%s: %s%s%s (%s) %s" % (r["id"], _undecided_text(m, r["id"]), basis_tag(r), r["text"], _cites(r.get("cite", r.get("ref", ""))),
                                      enforcement_text(r["enforcement"]))
                for r in rules)


def _rules_block(m, key, ident, title):
    """The rules that name this lane or role; one list line each so a 390 px page stays readable."""
    mine = [r for r in m["rule"] if ident in r.get(key, [])]
    return [B.h2(title), _rule_items(m, mine)] if mine else []


def lane_blocks(m, lane):
    names = _names(m)
    gates = by_id(m["gate"])
    stages = sorted((s for s in m["stage"] if s["lane"] == lane["id"]), key=lambda s: s["order"])
    b = [B.h2(lane["name"] + " lane")]
    if not lane["modelled"]:
        return b + [B.p("Not modelled yet."), B.svg("lane-" + lane["id"])] + \
            _rules_block(m, "lanes", lane["id"], "Rules that apply: " + lane["name"])
    b += [B.p("Main line only, then the detail."), B.svg("main-" + lane["id"]),
          B.h2("Detail: " + lane["name"]), B.svg("lane-" + lane["id"]),
          B.table(["Stage", "Owner", "Gate", "Source"],
                  [[basis_tag(s) + s["name"], names[s["owner"]],
                    basis_tag(gates[s["gate"]]) + gates[s["gate"]]["name"] if s.get("gate") else "-",
                    _cites(s.get("cite")) + (" (inventory only, unverified)" if s.get("inventory_only") else "")]
                   for s in stages]),
          B.h2("Failure loops: " + lane["name"]), B.svg("failure-loops-" + lane["id"])]
    b += _rules_block(m, "lanes", lane["id"], "Rules that apply: " + lane["name"])
    for g in m["gate"]:
        st = next((s for s in m["stage"] if s["id"] == g.get("stage")), None)
        if not st or st["lane"] != lane["id"]:
            continue
        script = (" Script: %s%s. Exit codes: %s." % (g["script_ref"],
                  " (called as %s)" % g["caller"] if g.get("caller") else "", g.get("exit_codes"))
                  if g.get("script_ref") else "")
        b.append(B.p("%s%s (%s).%s Source: %s" % (basis_tag(g), g["name"], g["kind"], script, _cites(g.get("cite")))))
        b.append(B.ul(outcome_text(o, names) for o in g.get("outcome", [])))
    return b


LIMIT = ("These files were known on the baseline date and were NOT read. They never count as covered. "
         "A new file still flags. A change inside a baselined file is not tracked.")


def baseline_blocks(m):
    counts = {}
    for x in m.get("known", []):
        counts[x["root"]] = counts.get(x["root"], 0) + 1
    if not counts:
        return []
    return [B.h2("Known but not read (baseline)"),
            B.p("%d script files. %s" % (sum(counts.values()), LIMIT)),
            B.table(["Root", "Files not read"], [[r, str(n)] for r, n in sorted(counts.items())])]


def guide_blocks(m):
    proj = config.project()
    b = [B.h1("%s guide" % proj["name"]),
         B.p("%s, as the model "
             "records it today. Where sources disagree the page says so and does not choose. " % proj["about"] +
             "Anything not confirmed at source is listed on the not-confirmed page."),
         B.h2("Overview"), B.svg("overview"),
         B.h2("Lanes"),
         B.table(["Lane", "Layer", "State"],
                 [[l["name"], l["order"], "modelled" if l["modelled"] else "not modelled yet"]
                  for l in m["lane"]])]
    for l in sorted(m["lane"], key=lambda l: l["order"]):
        b += lane_blocks(m, l)
    if m["bypass"]:
        b += [B.h2("Bypass, not enforced"),
              B.p("Paths that skip a gate today. Listed, not endorsed."),
              B.table(["Path", "Skips", "What the source says", "Source"],
                      [[x["name"], x["skips"], x["text"], x["cite"]] for x in m["bypass"]])]
    b += baseline_blocks(m)
    b += [B.h2("Roles and hand-offs"), B.svg("roles"),
          B.h2("Open conflicts"),
          B.p("%d conflicts between sources are recorded, %d of them still open (not settled by a source, no recorded decision). See conflicts page."
              % (len(m["conflict"]), len([c for c in m["conflict"] if c["status"] not in CLOSED]))),
          B.p("%d gaps are recorded. See gaps page." % len(m["gap"])),
          B.p("Every section of every traced playbook file, with its disposition, is on the playbook page (docs/playbook.md)."),
          B.h2("Rules"),
          B.table(["Id", "Rule", "Owned by", "Source"],
                  [[r["id"], _undecided_text(m, r["id"]) + basis_tag(r) + r["text"] + " " + enforcement_text(r["enforcement"]), r["owner"],
                    _cites(r.get("cite", r.get("ref", "")))]
                   for r in m["rule"]])]
    return b


def gaps_blocks(m):
    b = [B.h1("Gaps"), B.p("Things the sources leave open. Each cites the lines it rests on, or says what was read and searched.")]
    for g in m["gap"]:
        items = []
        if g.get("cite"):
            items.append("Cites: " + g["cite"])
        for p in g.get("proof", []):
            items.append("Proof, %s: \"%s\"" % (p["cite"], p["quote"]))
        if g.get("unpinned"):
            items.append("Read or searched, not pinned: " + g["unpinned"])
        items.append("Touches: " + (", ".join(g["affects"]) or "not linked to a stage yet"))
        b += [B.h2(g["id"]), B.p(g["text"]), B.ul(items)]
    return b


def playbook_blocks(m):
    """Every section of every traced playbook file with its one disposition."""
    docs = m.get("playbook_doc", [])
    cnt = {}
    for d in docs:
        for x in d["sections"]:
            cnt[x["disp"]] = cnt.get(x["disp"], 0) + 1
    b = [B.h1("Playbook sections"),
         B.p("Every section of the %d playbook files the model traces, each with one disposition. "
             "Bound: stages, gates or rules cite lines inside it. Reference: craft or product detail. "
             "Background: history, purpose or index. The sections are checked against the pinned text; "
             "a bound section is not proof that a script enforces it, the rule says what was read."
             % len(docs)),
         B.table(["Disposition", "Sections"], [[k, str(cnt.get(k, 0))] for k in ("bound", "reference", "background")])]
    for d in docs:
        b.append(B.h2(d["path"]))
        rows = []
        for x in d["sections"]:
            rows.append([x["heading"] or "(text before the first heading)", x["disp"],
                         ", ".join(x["ids"]) if x["disp"] == "bound" else x["reason"]])
        b.append(B.table(["Section", "Disposition", "Ids or reason"], rows))
    return b


def not_confirmed_blocks(m):
    b = [B.h1("Not confirmed"),
         B.p("Every outcome or stage the model carries without a source line, and every "
             "place the next step is not documented.")]
    rows = []
    for o in outcomes(m):
        if o.get("status") == "unverified" or o.get("to") == "t.undocumented":
            rows.append(["outcome", o["id"], o.get("note", o.get("to", ""))])
    for s in m["stage"]:
        if s.get("inventory_only") or s.get("next") == "t.undocumented":
            rows.append(["stage", s["id"], s.get("note", "inventory only or next step undocumented")])
    for t in m["terminal"]:
        if t.get("unverified"):
            rows.append(["terminal", t["id"], t.get("note", "")])
    return b + [B.table(["Kind", "Id", "Note"], rows)] + baseline_blocks(m)


def role_blocks(m, r):
    names = _names(m)
    gates = by_id(m["gate"])
    mine = [s for s in m["stage"] if s["owner"] == r["id"]]
    b = [B.h1(r["name"]), B.p(r["does"]), B.p("Source: " + _cites(r.get("cite")))]
    b.append(B.h2("Stages owned"))
    b.append(B.ul("%s%s (%s)" % (basis_tag(s), s["name"], s["lane"]) for s in mine) if mine
             else B.p("None in the modelled lanes."))
    b.append(B.h2("Hand-offs"))
    hs = [h for h in m["handoff"] if r["id"] in (h["from"], h["to"])]
    b.append(B.ul("%s%s -> %s: %s (%s)" % (basis_tag(h), names[h["from"]], names[h["to"]], h["what"],
                                           _cites(h.get("cite"))) for h in hs)
             if hs else B.p("None recorded."))
    b.append(B.h2("Outcomes at the stages it owns"))
    lines = []
    for s in mine:
        if s.get("gate"):
            for o in gates[s["gate"]].get("outcome", []):
                lines.append("%s: %s" % (s["name"], outcome_text(o, names)))
    b.append(B.ul(lines) if lines else B.p("None."))
    return b + _rules_block(m, "roles", r["id"], "Rules that apply to this role")


def ownership_blocks(m):
    return [B.h1("Who owns what"),
            B.p("Model-owned rules live in model/rules.toml. Referenced rules point at the "
                "file that owns them; the model never copies them."),
            B.table(["Id", "Owned by", "Where it lives", "Applies to"],
                    [[r["id"], r["owner"],
                      "model/rules.toml" if r["owner"] == "model-owned"
                      else "%s (%s)" % (r.get("ref", ""), _cites(r.get("cite"))),
                      r.get("applies", "")] for r in m["rule"]]),
            B.h2("Sources"),
            B.table(["Id", "Root", "Path"],
                    [[s["id"], s["root"],
                      s["path"] + (" (PROPOSED, not operative)" if s.get("status") == "proposed" else "")]
                     for s in m["source"]])]


def conflicts_blocks(m):
    b = [B.h1("Conflicts between sources"),
         B.p("Each is recorded, not decided. A decision belongs to the owner or the "
             "owning role. Status words: undecided (both sides re-read, still disagree); "
             "changed (the re-read found the claim moved or was worded wrongly); "
             "wrong (a side could not be found); owner-decided (whoever owns the process decided; quote the decision); "
             "settled (a source line itself says which side wins, cited; closed, not open).")]
    for c in m["conflict"]:
        b += [B.h2("%s: %s" % (c["id"], c["title"])),
              B.p("Status: %s (re-read %s). Question: %s" % (c["status"], c["checked"], c["question"])),
              B.p("What the re-read found: " + c["check_note"]),
              B.ul(["Source A (%s): %s" % (c["a_cite"], c["a_text"]),
                    "Source B (%s): %s" % (c["b_cite"], c["b_text"]),
                    "Affects: %s" % ", ".join(c["affects"])]
                   + (["Settled by %s" % c["settled_by"]] if c.get("settled_by") else []))]
    return b


def edit_index_blocks(m):
    rows = [["A role or what it does", "model/roles.toml"],
            ["Which lanes exist, and whether modelled", "model/lanes.toml"],
            ["Stages, gates, outcomes, hand-offs", "the lane's file in model/"],
            ["A rule, and who owns it", "model/rules.toml"],
            ["A disagreement between sources", "model/conflicts.toml"],
            ["Which files are watched, how fresh", "model/sources.toml"],
            ["The minimum load list of a role (derived, edit its cites)", "model/rules.toml"]]
    rows += [["Outcome " + o["id"], "the lane's file in model/ (gate %s)" % o["gate"]] for o in outcomes(m)]
    return [B.h1("Where do I edit this"),
            B.p("Edit the model files only. Never edit anything under out/ or releases/."),
            B.table(["I want to change", "Edit"], rows)]


def _group(r):
    return "+".join(sorted(r.get("lanes", []))) or "general"


def _undecided_mark(openc, rid):
    cs = openc.get(rid)
    return " [undecided %s]" % " ".join(c["id"] for c in cs) if cs else ""


def _hdr_mark(r):
    return " [hdr]" if r["enforcement"].get("kind") == "header-only" else ""


def single_lane_summary(role_id, group, n):
    """The one line an agent file prints for a single-lane group instead of its titles."""
    return "[%s] %d rules: %s --rev <rev> --role %s --lane %s" % (group, n, config.load_command(), role_id, group)


def _rule_index(m, role):
    """One line per rule that names this role, grouped by lane set. Groups that span more than one lane,
    and rules with no lane, list every title. A single-lane group prints one line (name, count, the exact
    load command) because `load --rev <rev> --role <role> --lane <lane>` serves those ids, titles and marks.
    Ids are shown without the leading "r." (the loader takes both). Full text is fetched on demand."""
    mine = [r for r in m["rule"] if role["id"] in r.get("roles", [])]
    groups = {}
    for r in mine:
        groups.setdefault(_group(r), []).append(r)
    single = {g for g, rs in groups.items() if len(rs[0].get("lanes", [])) == 1}
    shown = [r for g, rs in groups.items() if g not in single for r in rs]
    lines = ["", "Rules for this role: %d. Cross-lane and lane-less rules are listed by title below; "
             "single-lane groups are one line each. Read a rule before you act on it:" % len(mine),
             "  %s --rev <rev> --rules <id>,<id>   (full text; <rev> = Job revision above, pass it always)" % config.load_command(),
             "  %s --rev <rev> --role %s --lane <lane-id>   (every rule of that lane, titles and marks as here)"
             % (config.load_command(), role["id"])]
    if any(_hdr_mark(r) for r in shown):
        lines.append("[hdr] = from the script's header; body not read")
    openc = open_conflicts_by_rule(m)
    for g in sorted(groups):
        if g in single:
            lines.append(single_lane_summary(role["id"], g, len(groups[g])))
            continue
        lines.append("[%s]" % g)
        lines += ["%s%s%s %s" % (r["id"].removeprefix("r."), _undecided_mark(openc, r["id"]), _hdr_mark(r), r["title"])
                  for r in groups[g]]
    return lines


def rules_json(m, rev):
    """The release file `load --rules` serves: full text, enforcement and cites of every rule."""
    src = by_id(m["source"])
    rules = []
    openc = open_conflicts_by_rule(m)
    for r in m["rule"]:
        cites = r.get("cite") or r.get("ref") or ""
        ids = {c[0] for c in parse_cites(cites)} if r.get("cite") else set()
        ids |= {c[0] for c in parse_cites(r["enforcement"].get("cite", ""))}
        rules.append({"id": r["id"], "title": r["title"], "text": r["text"], "owner": r["owner"],
                      "applies": r.get("applies", ""), "lanes": r.get("lanes", []),
                      "roles": r.get("roles", []), "no_role": r.get("no_role", ""),
                      "undecided": [{"id": c["id"], "title": c["title"], "question": c["question"],
                                     "a_text": c["a_text"], "a_cite": c["a_cite"],
                                     "b_text": c["b_text"], "b_cite": c["b_cite"]}
                                    for c in openc.get(r["id"], [])],
                      "cite": cites, "enforcement": r["enforcement"],
                      "sources": {i: "%s/%s" % (src[i]["root"], src[i]["path"]) for i in sorted(ids) if i in src},
                      **({"basis": r["basis"]} if r.get("basis") else {})})
    return json.dumps({"stamp": "factory-revision: %s" % rev, "lanes": [l["id"] for l in m["lane"]],
                       "roles": [x["id"] for x in m["role"]], "rules": rules},
                      indent=1, sort_keys=True, ensure_ascii=False) + "\n"


def agent_text(m, role):
    names = _names(m)
    gates = by_id(m["gate"])
    lines = ["Role: %s" % role["name"], role["does"], "Source: %s" % _cites(role.get("cite")), ""]
    mine = [s for s in m["stage"] if s["owner"] == role["id"]]
    for s in mine:
        lines.append("Stage: %s%s (lane %s)" % (basis_tag(s), s["name"], s["lane"]))
        if s.get("next"):
            lines.append("  next: " + names[s["next"]])
        if s.get("gate"):
            if gates[s["gate"]].get("basis"):
                lines.append("  gate: %s%s" % (basis_tag(gates[s["gate"]]), gates[s["gate"]]["name"]))
            for o in gates[s["gate"]].get("outcome", []):
                lines.append("  " + outcome_text(o, names))
    for h in m["handoff"]:
        if role["id"] in (h["from"], h["to"]):
            lines.append("Hand-off: %s%s -> %s: %s" % (basis_tag(h), names[h["from"]], names[h["to"]], h["what"]))
    lines += _rule_index(m, role)
    open_c = [c for c in m["conflict"] if c["status"] not in CLOSED]
    lines += ["", "Open conflicts (not decided): " + ", ".join(c["id"] for c in open_c)]
    return "\n".join(lines) + "\n"


def _arev(rev):
    return escape(str(rev), {'"': "&quot;", "'": "&#x27;"}).replace("--", "- -")


def html_page(rev, title, blocks, svgs):
    return ("<!DOCTYPE html>\n<!-- factory-revision: %s -->\n<html lang=\"en\"><head>"
            "<meta charset=\"utf-8\"><meta name=\"viewport\" content=\"width=device-width,"
            "initial-scale=1\"><title>%s</title><style>%s</style></head>"
            "<body data-factory-revision=\"%s\">\n%s\n<p>Revision %s</p></body></html>\n"
            % (_arev(rev), escape(title), CSS, _arev(rev), B.to_html(blocks, svgs), escape(str(rev))))


def build_tree(m, rev):
    tree = {}
    svgs = {"overview": graphics.overview_picture(m, rev), "roles": graphics.roles_picture(m, rev)}
    for l in m["lane"]:
        if l["modelled"]:
            svgs["lane-" + l["id"]] = graphics.lane_picture(m, l["id"], rev)
            svgs["main-" + l["id"]] = graphics.main_picture(m, l["id"], rev)
            svgs["failure-loops-" + l["id"]] = graphics.loops_picture(m, rev, l["id"])
        else:
            svgs["lane-" + l["id"]] = graphics.lane_stub_picture(l, rev)
    for k, v in svgs.items():
        tree["svg/%s.svg" % k] = v

    for path, sid in sheets.sheet_paths(m).items():
        tree[path] = sheets.sheet_picture(m, sid, rev)

    def md(path, bl):
        tree[path] = B.to_md(bl, rev)
    gb = guide_blocks(m)
    md("docs/guide.md", gb)
    for r in m["role"]:
        md("docs/roles/%s.md" % r["id"], role_blocks(m, r))
        tree["agent/%s.txt" % r["id"]] = stamp(agent_text(m, r), rev, "txt")
    tree["agent/rules.json"] = rules_json(m, rev)
    md("docs/ownership.md", ownership_blocks(m))
    md("docs/conflicts.md", conflicts_blocks(m))
    md("docs/gaps.md", gaps_blocks(m))
    md("docs/not-confirmed.md", not_confirmed_blocks(m))
    md("docs/edit-index.md", edit_index_blocks(m))
    md("docs/playbook.md", playbook_blocks(m))
    md("docs/role-load.md", roleload.role_load_blocks(m))
    tree["agent/role-load.json"] = roleload.role_load_json(m, rev)
    tree["factory.html"] = html_page(rev, config.project()["name"], gb + [
        *([B.h1("Readable sheets"), B.p("Step by step, in plain words. Drawn from model/sheets.toml on every build."),
           B.links(sheets.sheet_titles(m))] if m.get("sheet") else [])] + [
        B.h1("Minimum load per role"),
        B.p("The skills, rule files, scripts and documents each role must read, derived from the model on every build.")] + [
        B.links([("docs/role-load.md", "Minimum load per role (readable)"), ("agent/role-load.json", "Minimum load per role (for agents)")])] + [
        B.h1("Conflicts")] + conflicts_blocks(m)[1:] + gaps_blocks(m) + not_confirmed_blocks(m) + edit_index_blocks(m) + playbook_blocks(m), svgs)
    return tree


def manifest(tree, rev):
    files = {p: sha256_bytes(t.encode("utf-8")) for p, t in sorted(tree.items())}
    return json.dumps({"revision": rev, "files": files}, indent=2, sort_keys=True) + "\n"
