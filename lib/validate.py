"""Validation. Each issue is 'code: message'; a clean model returns []."""
import re

from . import config
from .model import (BASIS, CLOSED_STATUSES, BARE_TAILS, CAUSES, DANGLING, ENFORCEMENT, GENERIC_TITLES, GATE_KINDS, SEARCHED_FILE, KINDS, OWNERSHIP, TITLE_MAX, by_id,
                    outcomes, parse_cites)


def _norm(text):
    return re.sub(r"\s+", " ", text.strip().lower())


SECTION_DISPS = ("bound", "reference", "background")
WEAK_REASONS = {"n/a", "na", "misc", "other", "todo", "none", "tbd", "reference", "background", "craft", "history", "details"}
PLAYBOOK_REASONS = ("changelog", "historical-record", "non-process-reference", "duplicate")
CONFLICT_STATUSES = ("undecided", "changed", "wrong", "owner-decided", "settled")

# Ids end up in file names, HTML attributes and CSS selectors: letters, digits, dot, dash, underscore.
SAFE_ID = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,63}\Z")


# A pinned-source cite written inside free text: an id, a colon, a line number or range.
SOURCE_TOKEN = re.compile(r"(?<![\w.-])[A-Za-z~][\w.~/-]*:\d+(?:-\d+)?(?![\w])")


def _bad_regex(rx):
    try:
        re.compile(rx)
    except (re.error, TypeError):
        return True
    return False


def validate(m):
    issues = []
    add = lambda code, msg: issues.append("%s: %s" % (code, msg))

    roles = by_id(m["role"])
    sources = by_id(m["source"])
    stages = by_id(m["stage"])
    gates = by_id(m["gate"])
    terms = by_id(m["terminal"])
    conflicts = by_id(m["conflict"])
    lanes = by_id(m["lane"])
    outs = outcomes(m)

    # duplicate ids across everything that has an id
    seen = {}
    for key in ("role", "lane", "source", "stage", "gate", "terminal", "handoff", "rule", "conflict", "gap", "root"):
        for item in m[key]:
            if not isinstance(item.get("id"), str) or not SAFE_ID.match(item["id"]):
                add("bad-id", "%s id %r is not letters, digits, '.', '-', '_' (1-64, no leading symbol)"
                    % (key, item.get("id")))
                continue
            if item["id"] in seen:
                add("dup-id", "%s already used by %s" % (item["id"], seen[item["id"]]))
            seen[item["id"]] = key
    for o in outs:
        if not isinstance(o.get("id"), str) or not SAFE_ID.match(o["id"]):
            add("bad-id", "outcome id %r is not letters, digits, '.', '-', '_' (1-64, no leading symbol)"
                % (o.get("id"),))
            continue
        if o["id"] in seen:
            add("dup-id", "%s already used by %s" % (o["id"], seen[o["id"]]))
        seen[o["id"]] = "outcome"
    if any(i.startswith("bad-id:") for i in issues):
        return issues  # every later check indexes by id; fix the ids first


    def check_cite(owner, text, required=True):
        if not text:
            if required:
                add("no-source", "%s has no citation" % owner)
            return
        try:
            cites = parse_cites(text)
        except ValueError as e:
            add("bad-cite", "%s: %s" % (owner, e))
            return
        for src, _, _ in cites:
            if src not in sources:
                add("dangling-id", "%s cites unknown source %s" % (owner, src))

    for s in m["source"]:
        if s.get("root") not in by_id(m["root"]):
            add("dangling-id", "source %s has unknown root %s" % (s["id"], s.get("root")))
        for f in ("path", "sha256"):
            if f not in s:
                add("source-field", "source %s lacks %s" % (s["id"], f))
        if isinstance(s.get("path"), str) and (s["path"].startswith("/") or "\\" in s["path"]
                                               or any(x in ("", ".", "..") for x in s["path"].split("/"))):
            add("source-path", "source %s path %r must be relative and stay inside its root (no leading '/', no '..')"
                % (s["id"], s["path"]))
        if s.get("root") in by_id(m["root"]) and by_id(m["root"])[s["root"]]["kind"] == "git" \
                and not s.get("read_ref"):
            add("source-field", "git source %s lacks read_ref" % s["id"])

    for r in m["role"]:
        check_cite("role " + r["id"], r.get("cite"))
    for t in m["terminal"]:
        check_cite("terminal " + t["id"], t.get("cite"), False)

    # stages
    for s in m["stage"]:
        sid = s["id"]
        if not s.get("owner"):
            add("stage-no-owner", sid)
        elif s["owner"] not in roles:
            add("dangling-id", "stage %s owner %s" % (sid, s["owner"]))
        if not s.get("cite"):
            add("stage-no-source", sid)
        else:
            check_cite("stage " + sid, s["cite"])
        if s.get("lane") not in lanes:
            add("dangling-id", "stage %s lane %s" % (sid, s.get("lane")))
        if s.get("gate") and s["gate"] not in gates:
            add("dangling-id", "stage %s gate %s" % (sid, s["gate"]))
        if s.get("next") and s["next"] not in stages and s["next"] not in terms:
            add("dangling-id", "stage %s next %s" % (sid, s["next"]))
        if not s.get("next") and not s.get("gate"):
            add("stage-no-exit", "%s has neither next nor gate" % sid)

    # gates
    for g in m["gate"]:
        gid = g["id"]
        if g.get("stage") not in stages:
            add("dangling-id", "gate %s stage %s" % (gid, g.get("stage")))
        if g.get("kind") not in GATE_KINDS:
            add("unknown-kind", "gate %s kind %s" % (gid, g.get("kind")))
        go = g.get("outcome", [])
        if g.get("kind") == "bypass":
            # A bypass path is not a gate: it has no pass or reject, only what it skips.
            if not go:
                add("gate-no-outcome", "%s is a bypass path with no BYPASS outcome" % gid)
            for o in go:
                if o.get("kind") != "BYPASS":
                    add("bypass-outcome-kind", "bypass path %s outcome %s is %s, must be BYPASS"
                        % (gid, o.get("id"), o.get("kind")))
        else:
            if not any(o.get("kind") == "PASS" for o in go):
                add("gate-no-pass", gid)
            if not any(o.get("kind") != "PASS" for o in go):
                add("gate-no-outcome", "%s has no non-PASS outcome" % gid)
            for o in go:
                if o.get("kind") == "BYPASS":
                    add("bypass-outcome-kind", "gate %s outcome %s is BYPASS; only a bypass path may use it"
                        % (gid, o.get("id")))
        if any(k.startswith("waiver_") for k in g):
            ok = (isinstance(g.get("waiver_entry_points"), list) and g["waiver_entry_points"]
                  and all(isinstance(x, str) for x in g["waiver_entry_points"])
                  and isinstance(g.get("waiver_not_eligible"), list)
                  and all(isinstance(x, str) for x in g["waiver_not_eligible"])
                  and isinstance(g.get("waiver_env_var"), bool)
                  and g.get("waiver_flags") in ("all", "any")
                  and isinstance(g.get("waiver_flag_count"), int) and not isinstance(g.get("waiver_flag_count"), bool)
                  and not set(g["waiver_entry_points"]) & set(g["waiver_not_eligible"]))
            if not ok:
                add("waiver-field", "gate %s: waiver_* fields are incomplete or inconsistent" % gid)
        if g.get("kind") == "scripted":
            if not g.get("script_ref"):
                add("scripted-no-script", gid)
            elif g["script_ref"] not in sources:
                add("dangling-id", "gate %s script_ref %s" % (gid, g["script_ref"]))
            if "exit_codes" not in g and not g.get("exit_codes_unverified"):
                add("exit-unknown", "%s lists no exit codes and is not marked unverified" % gid)
            covered = {c for o in go for c in o.get("exit", [])}
            for c in g.get("exit_codes", []):
                if c not in covered:
                    add("exit-uncovered", "gate %s exit code %s has no outcome" % (gid, c))
        check_cite("gate " + gid, g.get("cite"))

    # outcomes
    for o in outs:
        oid = o["id"]
        k = o.get("kind")
        if k not in KINDS:
            add("unknown-kind", "outcome %s kind %s" % (oid, k))
        dest = o.get("to")
        if not dest:
            add("outcome-no-destination", oid)
        elif dest not in stages and dest not in terms:
            add("dangling-id", "outcome %s to %s" % (oid, dest))
        if k == "RETRY":
            if not isinstance(o.get("limit"), int) or o["limit"] < 1:
                add("retry-no-limit", oid)
            if not o.get("on_limit"):
                add("retry-no-limit", "%s has no on_limit destination" % oid)
            elif o["on_limit"] not in stages and o["on_limit"] not in terms:
                add("dangling-id", "outcome %s on_limit %s" % (oid, o["on_limit"]))
        if k == "BYPASS" and not o.get("skips"):
            add("bypass-no-skips", "%s says BYPASS but not what it skips" % oid)
        if k == "BLOCKED" and o.get("cause") not in CAUSES:
            add("blocked-no-cause", oid)
        if k == "ERROR" and o.get("cause"):
            add("error-has-cause", "%s is a command failure with no QA verdict; a cause belongs to BLOCKED only" % oid)
        if k == "BLOCKED" and o.get("exit"):
            add("blocked-is-command-exit", "%s is BLOCKED but carries script exit codes %s; a command, usage or "
                "environment failure before any QA verdict exists is ERROR (BLOCKED is a QA verdict)"
                % (oid, o["exit"]))
        if o.get("status") == "unverified" and dest in stages and o.get("stage") in stages:
            a, b = stages[o["stage"]].get("order"), stages[dest].get("order")
            if a is not None and b is not None and b <= a:  # a loop back to the same or an earlier stage
                try:
                    stated = bool(parse_cites(o.get("next_step_cite", "")))
                except ValueError:
                    stated = False
                if not stated:
                    add("undocumented-retry", "%s is an unverified edge back to %s with no next_step_cite; an "
                        "undocumented next step goes to t.undocumented unless a source states it" % (oid, dest))
        if o.get("next_step_cite"):
            check_cite("outcome %s next step" % oid, o["next_step_cite"])
        if k == "WAIVE":
            if not o.get("waiver_by"):
                add("waive-no-role", oid)
            elif o["waiver_by"] not in roles:
                add("dangling-id", "outcome %s waiver_by %s" % (oid, o["waiver_by"]))
        if k == "ESCALATE":
            if not o.get("escalate_to"):
                add("escalate-no-target", oid)
            elif o["escalate_to"] not in roles:
                add("dangling-id", "outcome %s escalate_to %s" % (oid, o["escalate_to"]))
        if o.get("conflict") and o["conflict"] not in conflicts:
            add("dangling-id", "outcome %s conflict %s" % (oid, o["conflict"]))
        if o.get("status", "stated") not in ("stated", "unverified"):
            add("unknown-kind", "outcome %s status %s" % (oid, o["status"]))
        check_cite("outcome " + oid, o.get("cite"))

    # hand-offs
    for h in m["handoff"]:
        for f in ("from", "to"):
            if h.get(f) not in roles:
                add("dangling-id", "handoff %s %s %s" % (h["id"], f, h.get(f)))
        if h.get("stage") not in stages:
            add("dangling-id", "handoff %s stage %s" % (h["id"], h.get("stage")))
        check_cite("handoff " + h["id"], h.get("cite"))

    # rules
    texts = {}
    for r in m["rule"]:
        if r.get("owner") not in OWNERSHIP:
            add("unknown-ownership", "%s: %s" % (r["id"], r.get("owner")))
        if r.get("owner") == "referenced" and r.get("ref") not in sources:
            add("dangling-id", "rule %s ref %s" % (r["id"], r.get("ref")))
        check_cite("rule " + r["id"], r.get("cite"), required=r.get("owner") == "referenced")  # any cite of any rule, whoever owns it, is strict
        key = _norm(r.get("text", ""))
        if key in texts:
            add("duplicate-rule", "%s repeats %s" % (r["id"], texts[key]))
        texts[key] = r["id"]

    for r in m["rule"]:  # a rule shows on the cards of the lanes and roles it names
        for key, table in (("lanes", lanes), ("roles", roles)):
            val = r.get(key, [])
            if not isinstance(val, list):
                add("rule-card", "rule %s %s must be a list" % (r["id"], key))
                continue
            for x in val:
                if x not in table:
                    add("dangling-id", "rule %s %s %s" % (r["id"], key, x))
    _rule_fields(m, add, sources)
    _basis(m, add)
    _playbook(m, add, sources, stages, gates, {r["id"]: r for r in m["rule"]})

    # conflicts
    known = set(seen) | {o["id"] for o in outs}
    for c in m["conflict"]:
        for side in ("a", "b"):
            if not c.get(side + "_cite") or not c.get(side + "_text"):
                add("conflict-no-citation", "%s side %s" % (c["id"], side))
            else:
                check_cite("conflict %s side %s" % (c["id"], side), c[side + "_cite"])
        st = c.get("status")
        if st not in CONFLICT_STATUSES:
            add("conflict-status", "%s has status %r; allowed: %s" % (c["id"], st, ", ".join(CONFLICT_STATUSES)))
        if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", str(c.get("checked", ""))) or not c.get("check_note"):
            add("conflict-note", "%s lacks a checked date or a check_note" % c["id"])
        if st == "owner-decided" and not c.get("owner_ruling"):
            add("conflict-ruling", "%s is owner-decided without owner_ruling (the model never decides)" % c["id"])
        if st == "settled":
            if not c.get("settled_by"):
                add("conflict-settled", "%s is settled without settled_by (the source line that settles it)" % c["id"])
            else:
                check_cite("conflict %s settled_by" % c["id"], c["settled_by"])
        if not isinstance(c.get("changes_reader_action"), bool):
            add("conflict-field", "%s lacks changes_reader_action yes/no" % c["id"])
        for a in c.get("affects", []):
            if a not in known:
                add("dangling-id", "conflict %s affects %s" % (c["id"], a))

    _conflict_rules(m, add)

    for t in m["terminal"]:
        if t.get("continues") and t["continues"] not in stages:
            add("dangling-id", "terminal %s continues at %s" % (t["id"], t["continues"]))

    for g in m["gap"]:
        gid = g.get("id")
        if not g.get("text"):
            add("gap-field", "%s needs text" % gid)
        if "evidence" in g:
            add("gap-field", "%s uses evidence; give cite (pinned lines) and/or unpinned (what was read, where, when)" % gid)
        if not g.get("cite") and not g.get("unpinned"):
            add("gap-evidence", "%s needs cite and/or unpinned" % gid)
        for f in ("cite", "unpinned"):
            if f in g and not isinstance(g[f], str):
                add("gap-evidence", "%s %s must be text" % (gid, f))
        check_cite("gap %s" % gid, g["cite"] if isinstance(g.get("cite"), str) else "", required=False)
        if isinstance(g.get("unpinned"), str) and SOURCE_TOKEN.search(g["unpinned"]):
            add("gap-unpinned", "%s unpinned holds a source-line token %r; put pinned lines in cite"
                % (gid, SOURCE_TOKEN.search(g["unpinned"]).group(0)))
        _gap_proof(g, check_cite, add)
        for a in g.get("affects", []):
            if a not in known:
                add("dangling-id", "gap %s affects %s" % (g["id"], a))

    for b in m["bypass"]:
        if b.get("stage") not in stages:
            add("dangling-id", "bypass %s stage %s" % (b.get("name"), b.get("stage")))
        elif not stages[b["stage"]].get("name", "").startswith("BYPASS, not enforced:"):
            add("bypass-not-shown", "bypass %s stage %s is not drawn as a BYPASS stage" % (b.get("name"), b["stage"]))
        for f in ("name", "skips", "text"):
            if not b.get(f):
                add("bypass-field", "%s lacks %s" % (b.get("name"), f))
        if b.get("from_lane") not in lanes:
            add("dangling-id", "bypass %s from_lane %s" % (b.get("name"), b.get("from_lane")))
        st = stages.get(b.get("stage"))
        if st is not None:
            gate = by_id(m["gate"]).get(st.get("gate"))
            if gate is None or gate.get("kind") != "bypass":
                add("bypass-stage-gate", "bypass %s stage %s has no bypass-kind gate" % (b.get("name"), b["stage"]))
        check_cite("bypass %s" % b.get("name"), b.get("cite"))

    for d in m["discover"]:
        named = ([d["root"]] if d.get("root") else []) + list(d.get("roots", []))
        if not named and not d.get("git_roots"):
            add("discover-field", "a discover entry names no root, roots or git_roots")
        for r in named:
            if r not in by_id(m["root"]):
                add("dangling-id", "discover root %s" % r)
        if not d.get("globs"):
            add("discover-field", "discover %s has no globs" % (named or "entry"))
        for key in ("globs", "exclude_globs"):
            if not isinstance(d.get(key, []), list) or not all(isinstance(g, str) and g for g in d.get(key, [])):
                add("discover-field", "discover %s %s must be a list of non-empty strings" % (named or "entry", key))
        for key in ("name_words", "content_patterns"):
            for rx in d.get(key, []):
                if _bad_regex(rx):
                    add("discover-field", "discover %s %s %r is not a valid regex" % (named or "entry", key, rx))
        if d.get("ignore") and not d.get("ignore_reason"):
            add("ignore-no-reason", "discover %s ignores files with no reason" % d.get("root"))

    roots = by_id(m["root"])
    declared = {(x.get("root"), x.get("path")) for x in m["source"]}
    seen_ign = set()
    for x in m["ignored"]:
        key = (x.get("root"), x.get("path"))
        if x.get("root") not in roots or not isinstance(x.get("path"), str) or not x.get("path"):
            add("ignored-field", "ignored entry %r has a bad root or path" % (key,))
        if not re.fullmatch(r"[0-9a-f]{64}", str(x.get("sha256", ""))):
            add("ignored-sha", "ignored %s:%s needs a sha256 pin of the bytes the reason was judged on" % key)
        if len(str(x.get("reason", "")).split()) < 4:
            add("ignored-reason", "ignored %s:%s needs a reason of at least 4 words" % key)
        if key in declared:
            add("ignored-declared", "%s:%s is a declared source and also ignored" % key)
        if key in seen_ign:
            add("ignored-dup", "%s:%s is ignored twice" % key)
        seen_ign.add(key)
    seen_known = set()
    for x in m["known"]:
        key = (x.get("root"), x.get("path"))
        p = x.get("path") if isinstance(x.get("path"), str) else ""
        if x.get("root") not in roots or x.get("root") in config.guard()["no_baseline_roots"]:
            add("baseline-root", "baseline root %r is not a known root, or is a root that is always read, never baselined"
                % (x.get("root"),))
        if not (p.startswith("scripts/") or p.startswith("tools/")):
            add("baseline-path", "baseline %s:%s is not under scripts/ or tools/ (files outside these folders are always read)" % key)
        if key in declared:
            add("baseline-declared", "%s:%s is a declared source and also in the baseline" % key)
        if key in seen_ign:
            add("baseline-ignored", "%s:%s is in the baseline and in the ignored list" % key)
        if key in seen_known:
            add("baseline-dup", "%s:%s is in the baseline twice" % key)
        seen_known.add(key)

    # every declared source must be cited somewhere in the model (not only declared)
    ids = set(sources)
    cited = set()

    def walk(v):
        if isinstance(v, str):
            for mm in re.finditer(r"(?<![A-Za-z0-9-])([a-z][a-z0-9-]*):\d", v):
                cited.add(mm.group(1))
        elif isinstance(v, dict):
            for x in v.values():
                walk(x)
        elif isinstance(v, list):
            for x in v:
                walk(x)

    for key, val in m.items():
        if key not in ("source", "root", "ignored", "known"):
            walk(val)
    for sid in sorted(ids - cited):
        add("uncited-source", "source %s is declared but no claim cites it" % sid)
    return issues


NOT_CODE = (".md", ".toml", ".json", ".txt", ".tsv")
STALE = re.compile(r"only the header was read|header was read|read only in part|"
                   r"body[^.]{0,40}not read|script (was|were) not read", re.I)


def _is_workflow(path):
    return ".github/workflows/" in path or path.endswith((".yml", ".yaml"))


def _cite_sources(text):
    try:
        return [c[0] for c in parse_cites(text)]
    except ValueError:
        return None


def _title_shape(r, add):
    """A title is a written phrase: not a prefix of the text cut mid-sentence, not ending on a dangling word,
    not a bare generic word. (Uniqueness is checked across rules in _rule_fields.)"""
    rid, t, text = r["id"], r["title"].strip(), r.get("text", "")
    if len(text) > len(t) and text.startswith(t) and t[-1] not in ".!?" and text[len(t)] not in ".!?":
        add("rule-title-cut", "rule %s title is the start of its text cut mid-sentence" % rid)
    last = re.split(r"\s+", t.rstrip(",:;-/ "))[-1]
    # Case matters: lower-case "fail" is a verb left hanging, upper-case FAIL is the verdict token.
    if t[-1] in ",:;-/" or last in DANGLING:
        add("rule-title-dangling", "rule %s title ends on %r" % (rid, last if last in DANGLING else t[-1]))
    if t.lower() in GENERIC_TITLES:
        add("rule-title-generic", "rule %s title %r is a generic word alone" % (rid, t))
    # Simple rule: 2 or 3 whitespace-separated words whose last word is gate/check/cut/script/rule/workflow
    # name a kind of thing but not what it checks ("Build check"); a longer title must say what.
    words = t.split()
    if 2 <= len(words) <= 3 and words[-1].lower() in BARE_TAILS:
        add("rule-title-bare-noun", "rule %s title %r names a kind of check, not what it checks" % (rid, t))


def _rule_fields(m, add, sources):
    """Every rule has a short title, a closed enforcement field and either roles or a stated reason."""
    seen = {}
    for r in m["rule"]:
        rid = r["id"]
        if isinstance(r.get("title"), str) and r["title"].strip():
            key = r["title"].strip().lower()
            if key in seen:
                add("rule-title-dup", "rule %s has the same title as %s" % (rid, seen[key]))
            seen.setdefault(key, rid)
        if not rid.startswith("r."):
            add("rule-id-form", "rule id %s must start with r." % rid)
        t = r.get("title")
        if not isinstance(t, str) or not t.strip():
            add("rule-title", "rule %s has no title" % rid)
        elif len(t) > TITLE_MAX:
            add("rule-title-long", "rule %s title is %d characters (max %d)" % (rid, len(t), TITLE_MAX))
        elif t.strip() in (rid, rid.removeprefix("r.")):
            add("rule-title-id", "rule %s title repeats the id" % rid)
        else:
            _title_shape(r, add)
        roles_ = r.get("roles")
        reason = r.get("no_role")
        if roles_ and reason:
            add("rule-roles", "rule %s has roles and a no_role reason" % rid)
        elif not roles_ and not (isinstance(reason, str) and len(reason.strip()) >= 20):
            add("rule-roles", "rule %s has no roles and no no_role reason (20+ characters)" % rid)
        _enforcement(r, add, sources)


def _basis(m, add):
    """Every rule, stage, gate and hand-off may say what kind of content it is (observed, default or proposed);
    with factory.toml [schema] require_basis it must."""
    need = config.require_basis() or bool(m.get("require_basis"))  # the config switch, or the same switch set in the model
    for key in ("rule", "stage", "gate", "handoff"):
        for x in m[key]:
            b = x.get("basis")
            if b is None:
                if need:
                    add("basis-missing", "%s %s has no basis (one of %s)" % (key, x.get("id"), ", ".join(BASIS)))
            elif b not in BASIS:
                add("basis-unknown", "%s %s basis %r is not one of %s" % (key, x.get("id"), b, ", ".join(BASIS)))
            elif b == "default" and m.get("default_sources"):
                # an item labelled default states a setting the factory ships: it cites the document of the defaults
                # (model key default_sources, a list of source ids), never a source that describes observed practice
                try:
                    cited = [c[0] for c in parse_cites(x.get("cite", ""))]
                except ValueError:
                    cited = []
                for sid in cited:
                    if sid not in m["default_sources"]:
                        add("basis-default-source", "%s %s is labelled default but cites %s, which is not a defaults document (%s)"
                            % (key, x.get("id"), sid, ", ".join(m["default_sources"])))


def _gap_proof(g, check_cite, add):
    """A gap's proof is a list of {cite, quote}; each cite parses, names a known source and lies inside the
    gap's own cite. The quote text itself is not checked here."""
    if "proof" not in g:
        return
    gid, proof = g.get("id"), g["proof"]
    if not isinstance(proof, list) or not proof:
        add("gap-proof", "%s proof must be a non-empty list of {cite, quote}" % gid)
        return
    own = _cite_ranges(g["cite"]) if isinstance(g.get("cite"), str) else []
    for i, p in enumerate(proof):
        if not isinstance(p, dict) or set(p) != {"cite", "quote"} or not all(isinstance(p[k], str) for k in p):
            add("gap-proof", "%s proof %d must be {cite, quote} and nothing else" % (gid, i + 1))
            continue
        if len(p["quote"].strip()) < 8:
            add("gap-proof", "%s proof %d quote is too short to prove anything" % (gid, i + 1))
        check_cite("gap %s proof %d" % (gid, i + 1), p["cite"])
        one = _cite_ranges(p["cite"])
        if len(one) > 1:
            add("gap-proof", "%s proof %d cites %d ranges, one needed" % (gid, i + 1, len(one)))
        elif one and not any(o[0] == one[0][0] and o[1] <= one[0][1] and one[0][2] <= o[2] for o in own):
            add("gap-proof", "%s proof %d cite %s is not inside the gap's cite" % (gid, i + 1, p["cite"]))


def _cite_ranges(text):
    try:
        return parse_cites(text)
    except ValueError:
        return []


def _conflict_rules(m, add):
    """An open conflict must list every rule that states its disputed point: (a) a rule whose title, text or
    enforcement note names `conflict cNN`; (b) a rule whose own cite overlaps a side's cite lines, unless
    the conflict says in not_affected, with a reason, why the rule is not about the disputed point."""
    rules = by_id(m["rule"])
    for c in m["conflict"]:
        cid = c["id"]
        affects = set(c.get("affects", []))
        waived = {}
        for n in c.get("not_affected", []):
            if not isinstance(n, dict) or not str(n.get("why", "")).strip():
                add("conflict-not-affected", "%s not_affected entry %r needs id and a non-empty why" % (cid, n))
                continue
            if n.get("id") not in rules:
                add("dangling-id", "conflict %s not_affected %s is not a rule" % (cid, n.get("id")))
            if n.get("id") in affects:
                add("conflict-not-affected", "%s lists %s in both affects and not_affected" % (cid, n.get("id")))
            waived[n.get("id")] = n["why"]
        if c.get("status") in CLOSED_STATUSES or c.get("status") not in CONFLICT_STATUSES:
            continue  # closed, or an unknown status that conflict-status already reports
        sides = _cite_ranges(c.get("a_cite", "")) + _cite_ranges(c.get("b_cite", ""))
        named = re.compile(r"\bconflict %s\b" % re.escape(cid))
        for r in m["rule"]:
            rid = r["id"]
            if rid in affects:
                continue
            blob = " ".join([r.get("title", ""), r.get("text", ""), str(r.get("enforcement", {}).get("note", ""))])
            if named.search(blob):
                add("conflict-affects", "rule %s names conflict %s but is not in its affects" % (rid, cid))
            if rid in waived:
                continue
            for src, a, b in _cite_ranges(r.get("cite", "")):
                if any(s2 == src and a <= b2 and a2 <= b for s2, a2, b2 in sides):
                    add("conflict-affects", "rule %s cite %s:%d-%d overlaps open conflict %s; add it to affects "
                        "or to not_affected with a reason" % (rid, src, a, b, cid))
                    break


def _enforcement(r, add, sources):
    rid, e = r["id"], r.get("enforcement")
    if not isinstance(e, dict):
        add("enforcement-field", "rule %s has no enforcement table" % rid)
        return
    kind = e.get("kind")
    if kind not in ENFORCEMENT:
        add("enforcement-field", "rule %s enforcement kind %r is not one of %s"
            % (rid, kind, ", ".join(ENFORCEMENT)))
        return
    need, opt = ENFORCEMENT[kind]
    if kind == "header-only" and not str(r.get("text", "")).startswith("Header says:"):
        add("header-only-text", "rule %s is header-only: its text must begin 'Header says:'" % rid)
    for f in need:
        if not isinstance(e.get(f), str) or not e[f].strip():
            add("enforcement-field", "rule %s enforcement %s needs %s" % (rid, kind, f))
    for f in e:
        if f != "kind" and f not in need and f not in opt:
            add("enforcement-field", "rule %s enforcement %s has unknown field %s" % (rid, kind, f))
    if kind in ("script", "header-only", "workflow") and isinstance(e.get("cite"), str):
        ids = _cite_sources(e["cite"])
        if not ids:
            add("enforcement-cite", "rule %s enforcement cite %r is not a source cite" % (rid, e["cite"]))
        for sid in ids or []:
            src = sources.get(sid)
            if src is None:
                add("enforcement-cite", "rule %s enforcement cites unknown source %s" % (rid, sid))
            elif kind == "workflow" and not _is_workflow(src["path"]):
                add("enforcement-cite", "rule %s workflow cite %s is not a workflow file" % (rid, sid))
            elif kind in ("script", "header-only") and (src["path"].endswith(NOT_CODE) or _is_workflow(src["path"])):
                add("enforcement-cite", "rule %s script cite %s is not a script" % (rid, sid))
        if kind != "header-only" and STALE.search(r.get("text", "")):
            add("enforcement-stale-text", "rule %s says %s but its text still says a script was not read"
                % (rid, kind))
    if kind == "not-read":
        if str(e.get("script", "")).lower().startswith(("no script", "none")):
            add("enforcement-not-named", "rule %s not-read names no script; use kind none-named" % rid)
        if "not a declared source" not in str(e.get("note", "")):
            add("enforcement-not-declared", "rule %s not-read note must say 'not a declared source'" % rid)
    if kind == "none-found":
        if len(e.get("searched", "").strip()) < 20:
            add("enforcement-searched", "rule %s none-found must say what was searched (20+ characters)" % rid)
        elif not SEARCHED_FILE.search(e["searched"]):
            add("enforcement-boilerplate", "rule %s none-found names no file that was searched; use none-in-model" % rid)
        own = _cite_sources(r.get("cite", "")) or []
        if any(i.startswith(("sc-", "wf-", "sh-")) for i in own):
            add("enforcement-contradiction", "rule %s cites a script or workflow but says none was found" % rid)


def _playbook(m, add, sources, stages, gates, rules):
    """The playbook inventory is closed: every file one disposition, every traced file mapped, every exclusion reasoned."""
    scope = m.get("playbook_scope") or {}
    inv = m.get("playbook_file", [])
    if not inv and not scope:
        return
    if scope.get("globs") != ["**/*.md"] or not str(scope.get("excluded_why", "")).strip():
        add("playbook-scope", "playbook_scope needs globs ['**/*.md'] and an excluded_why")
    disc = [d for d in m["discover"] if d.get("root") == scope.get("root")]
    if not disc:
        add("playbook-discover-filtered", "no discover entry covers the playbook root")
    for d in disc:
        if d.get("globs") != scope.get("globs") or any(d.get(k) for k in
                                                      ("name_words", "content_patterns", "exclude_globs", "ignore")):
            add("playbook-discover-filtered", "the playbook discover entry must be the plain globs with no wording filter")
    if sorted(scope.get("excluded_directories", [])) != sorted(g for d in disc for g in d.get("exclude_globs", [])):
        add("playbook-scope", "excluded_directories must equal the discover exclude_globs")
    by_path, mapped = {}, {}
    for f in inv:
        path = f.get("path")
        if path in by_path:
            add("playbook-dup", "%s is listed twice" % path)
        by_path[path] = f
        disp = f.get("disposition")
        if disp == "traced":
            s = sources.get(f.get("source"))
            if not s or s.get("root") != scope.get("root") or s.get("path") != path:
                add("playbook-source", "%s: source %s is not this file as a declared source" % (path, f.get("source")))
            maps = f.get("maps")
            if not isinstance(maps, list) or not maps:
                add("playbook-maps", "%s is traced but maps to no stage, gate or rule" % path)
                continue
            for i in maps:
                item = stages.get(i) or gates.get(i) or rules.get(i)
                if item is None:
                    add("dangling-id", "playbook %s maps %s" % (path, i))
                elif not any(isinstance(v, str) and (f.get("source") + ":") in v for v in item.values()):
                    add("playbook-map-cite", "%s maps %s but %s never cites %s" % (path, i, i, f.get("source")))
                else:
                    mapped.setdefault(path, []).append(i)
        elif disp == "excluded":
            if f.get("reason") not in PLAYBOOK_REASONS:
                add("playbook-reason", "%s: reason %r is not one of %s" % (path, f.get("reason"), ", ".join(PLAYBOOK_REASONS)))
            if not isinstance(f.get("evidence_line"), int) or f["evidence_line"] < 1 or not str(f.get("evidence_text", "")).strip():
                add("playbook-evidence", "%s needs an evidence_line and evidence_text" % path)
            if not re.fullmatch(r"[0-9a-f]{64}", str(f.get("sha256", ""))):
                add("playbook-sha", "%s needs a sha256 pin" % path)
            if (scope.get("root"), path) in {(x.get("root"), x.get("path")) for x in m["source"]}:
                add("playbook-excluded-declared", "%s is excluded and also a declared source" % path)
        else:
            add("playbook-disposition", "%s has disposition %r; allowed: traced, excluded" % (path, disp))
    for f in inv:
        if f.get("reason") == "duplicate" and f.get("of") not in by_path:
            add("playbook-duplicate", "%s duplicates %r, which is not in the inventory" % (f.get("path"), f.get("of")))
    for s in m["source"]:
        if s.get("root") == scope.get("root") and str(s.get("path", "")).endswith(".md"):
            f = by_path.get(s["path"])
            if not f or f.get("disposition") != "traced":
                add("playbook-source-unlisted", "source %s (%s) is not a traced inventory entry" % (s["id"], s["path"]))
    _playbook_sections(m, add, by_path, stages, gates, rules)


def _cites_of(item, sid):
    """Every (first, last) line cite for source sid found in any string value of a stage, gate or rule."""
    rx = re.compile(r"(?<![\w.-])%s:(\d+)(?:-(\d+))?" % re.escape(sid))
    out = []

    def walk(v):
        if isinstance(v, str):
            out.extend((int(a), int(b or a)) for a, b in rx.findall(v))
        elif isinstance(v, dict):
            for x in v.values():
                walk(x)
        elif isinstance(v, list):
            for x in v:
                walk(x)
    walk(item)
    return out


def reason_weak(reason, heading):
    """A reason must say something: at least four words and fifteen characters, not a stock word or the heading."""
    r = str(reason or "").strip()
    return (len(r) < 15 or len(r.split()) < 4 or r.lower().rstrip(".") in WEAK_REASONS
            or r.lower().rstrip(".") == str(heading or "").strip().lower())


def _playbook_sections(m, add, by_path, stages, gates, rules):
    """Every traced file has one section model: each section one disposition, bound ones cite inside their range."""
    docs, traced = {}, {p for p, f in by_path.items() if f.get("disposition") == "traced"}
    for d in m.get("playbook_doc", []):
        p = d.get("path")
        if p in docs:
            add("playbook-doc-dup", "%s has two section models" % p)
        docs[p] = d
    if not traced and not docs:
        return
    for p in sorted(traced - set(docs)):
        add("playbook-doc-missing", "%s is traced but has no section model" % p)
    for p in sorted(set(docs) - traced):
        add("playbook-doc-extra", "section model for %s, which is not a traced file" % p)
    for p, d in docs.items():
        if p not in traced:
            continue
        f = by_path[p]
        secs = d.get("sections")
        total = d.get("lines")
        if not isinstance(secs, list) or not secs or not isinstance(total, int) or total < 1:
            add("playbook-doc-shape", "%s needs sections and a line count" % p)
            continue
        starts = [x.get("line") for x in secs]
        if any(not isinstance(x, int) or x < 1 or x > total for x in starts) or starts != sorted(set(starts)):
            add("playbook-doc-lines", "%s: section lines must be integers in range, ascending and unique" % p)
            continue
        heads = [x.get("heading") for x in secs]
        if len(set(heads)) != len(heads):
            add("playbook-doc-heading", "%s: a heading is modelled twice" % p)
        for i, x in enumerate(secs):
            first = x["line"]
            last = (starts[i + 1] - 1) if i + 1 < len(starts) else total
            tag = "%s section %r (line %d)" % (p, x.get("heading"), first)
            disp = x.get("disp")
            if disp not in SECTION_DISPS:
                add("playbook-disp", "%s has disposition %r; allowed: %s" % (tag, disp, ", ".join(SECTION_DISPS)))
                continue
            if "remains" in x:
                add("playbook-remains", "%s carries remains; every line of a bound section is carried by a cite" % tag)
            if disp == "bound":
                ids = x.get("ids")
                if not isinstance(ids, list) or not ids or x.get("reason"):
                    add("playbook-bound", "%s is bound and needs ids and no reason" % tag)
                    continue
                for i_ in ids:
                    item = stages.get(i_) or gates.get(i_) or rules.get(i_)
                    if item is None:
                        add("dangling-id", "%s binds %s" % (tag, i_))
                    elif not any(first <= a and b <= last for a, b in _cites_of(item, f.get("source"))):
                        add("playbook-bound-cite", "%s binds %s, which cites no lines %d-%d of %s" % (tag, i_, first, last, f.get("source")))
            else:
                if x.get("ids"):
                    add("playbook-ids", "%s is %s and must not carry ids" % (tag, disp))
                if reason_weak(x.get("reason"), x.get("heading")):
                    add("playbook-reason-weak", "%s: the reason is missing or too weak" % tag)
