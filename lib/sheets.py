"""Readable sheets (optional): checked and drawn from model/sheets.toml when a model has one. No sheet text lives outside the model.

Layout is fixed (860 px wide, one card per step). The sheets keep their own width: they are
standalone pictures linked from factory.html, not the 390 px inline pictures."""
import html
import textwrap

from .model import by_id
from .svg import attr

W = 860
FONT = "Helvetica,Arial,sans-serif"
OVERLAP_CHARS = "xp2-"
# Overlap sheet: the mark columns share the width right of the name area, inside the row boxes (x 20..840).
OVERLAP_LEFT, OVERLAP_RIGHT = 365, W - 20


def overlap_centres(n):
    """Centre x of each of n mark columns, equal slices of the available width, all inside the canvas."""
    step = (OVERLAP_RIGHT - OVERLAP_LEFT) / n
    return [round(OVERLAP_LEFT + step * (i + 0.5)) for i in range(n)]


# ---- validation (errors come back as 'code: message'; build prints them as 'invalid: ...') ------------------

def errors(m):
    errs = []
    add = lambda code, msg: errs.append("%s: %s" % (code, msg))
    roles, stages = by_id(m["role"]), by_id(m["stage"])
    sheets = m.get("sheet", [])
    actors = m.get("sheet_actor", [])
    sheet_ids = {s.get("id") for s in sheets}
    actor_ids = set()
    for a in actors:
        aid = a.get("id")
        if aid in actor_ids:
            add("sheet-actor-dup", "actor %s is defined twice" % aid)
        actor_ids.add(aid)
        if a.get("role") not in roles:
            add("sheet-unknown-id", "actor %s names unknown role %s" % (aid, a.get("role")))
        if not _text(a.get("label")):
            add("sheet-actor-label", "actor %s has no label" % aid)
    seen = set()
    for s in sheets:
        sid = s.get("id")
        if sid in seen:
            add("sheet-dup", "sheet %s is defined twice" % sid)
        seen.add(sid)
        if s.get("kind") not in ("steps", "overlap"):
            add("sheet-kind", "sheet %s kind must be steps or overlap" % sid)
        for f in ("title", "subtitle") + (("start", "end") if s.get("kind") == "steps" else ()):
            if not _text(s.get(f)):
                add("sheet-field", "sheet %s lacks %s" % (sid, f))
        if "footnotes" in s and not (isinstance(s["footnotes"], list) and all(_text(x) for x in s["footnotes"])):
            add("sheet-field", "sheet %s footnotes must be a list of text" % sid)
    steps = m.get("sheet_step", [])
    per_sheet = {}
    for st in steps:
        sh, num = st.get("sheet"), st.get("num")
        where = "step %s of sheet %s" % (num, sh)
        if sh not in sheet_ids:
            add("sheet-unknown-id", "%s names unknown sheet" % where)
        elif by_id(sheets)[sh].get("kind") != "steps":
            add("sheet-kind", "%s sits on a sheet that is not a steps sheet" % where)
        per_sheet[sh] = per_sheet.get(sh, 0) + 1
        if not _text(num):
            add("sheet-step-num", "a step of sheet %s has no number" % sh)
        if not _text(st.get("title")):
            add("sheet-step-title", "%s has no title" % where)
        if not _text(st.get("actor")):
            add("sheet-step-actor", "%s has no actor" % where)
        elif st["actor"] not in actor_ids:
            add("sheet-unknown-id", "%s names unknown actor %s" % (where, st["actor"]))
        b = st.get("bullets")
        if not (isinstance(b, list) and b and all(_text(x) for x in b)):
            add("sheet-step-bullets", "%s has no bullets" % where)
        for f in ("if_fails", "also_checked"):
            if f in st and not _text(st[f]):
                add("sheet-field", "%s has an empty %s" % (where, f))
        for x in st.get("stages", []):
            if x not in stages:
                add("sheet-unknown-id", "%s names unknown stage %s" % (where, x))
        if not st.get("stages") and not st.get("unbacked"):
            add("sheet-step-backing", "%s names no stage and is not marked unbacked" % where)
    for s in sheets:
        if s.get("kind") == "steps" and not per_sheet.get(s.get("id")):
            add("sheet-no-steps", "sheet %s has no steps" % s.get("id"))
        if s.get("kind") == "overlap":
            cols = s.get("columns")
            if not (isinstance(cols, list) and cols and all(_text(c) for c in cols)):
                add("sheet-field", "sheet %s lacks columns" % s.get("id"))
                continue
            cr = s.get("column_roles", [])
            if len(cr) != len(cols):
                add("sheet-field", "sheet %s needs one column role per column" % s.get("id"))
            for r in cr:
                if r not in roles:
                    add("sheet-unknown-id", "sheet %s column role %s is unknown" % (s.get("id"), r))
            rows = m.get("sheet_overlap_row", [])
            if not rows:
                add("sheet-no-steps", "sheet %s has no rows" % s.get("id"))
            for r in rows:
                mk = r.get("marks")
                if not _text(r.get("num")) or not _text(r.get("name")):
                    add("sheet-field", "an overlap row lacks num or name")
                if not (isinstance(mk, str) and len(mk) == len(cols) and set(mk) <= set(OVERLAP_CHARS)):
                    add("sheet-field", "overlap row %s marks must be %d characters of %s" % (r.get("num"), len(cols), OVERLAP_CHARS))
    return errs


def _text(v):
    return isinstance(v, str) and bool(v.strip())


# ---- drawing --------------------------------------------------------------------------------------------

def _t(x, y, s, sz=19, c="#222", b=False, a="start"):
    return ('<text x="%d" y="%d" font-family="%s" font-size="%d" fill="%s" text-anchor="%s"%s>%s</text>'
            % (x, y, FONT, sz, c, a, ' font-weight="bold"' if b else "", html.escape(s)))


def _wrap(s, n):
    return textwrap.wrap(s, n) or [""]


def who(m, actor_id):
    a = by_id(m["sheet_actor"])[actor_id]
    return a["label"] + (" · " + a["model"] if a.get("model") else "")


def _fails(s):
    low = s.lower().startswith("if you")
    return (s[0].upper() + s[1:]) if low else "If it fails: " + s


def _document(h, body, title, rev):
    return ('<!-- factory-revision: %s -->\n<svg xmlns="http://www.w3.org/2000/svg" width="%d" height="%d" '
            'data-factory-revision="%s" role="img">\n<title>%s</title>\n<rect width="100%%" height="100%%" fill="#fff"/>%s</svg>\n'
            % (attr(rev).replace("--", "- -"), W, h, attr(rev), html.escape(title), body))


def _steps_sheet(m, s, rev):
    roles = by_id(m["sheet_actor"])
    o = []
    y = 52
    o.append(_t(30, y, s["title"], 32, "#111", True))
    y += 12
    for l in _wrap(s["subtitle"], 88):
        y += 24
        o.append(_t(30, y, l, 19, "#555"))
    y += 26

    def pill(y, text):
        o.append('<rect x="30" y="%d" width="800" height="46" rx="23" fill="#1b7f4b"/>' % y)
        o.append(_t(430, y + 30, text, 20, "#fff", True, "middle"))
        return y + 46

    def arrow(y):
        o.append('<path d="M430 %d V%d" stroke="#555" stroke-width="3"/><path d="M421 %d L430 %d L439 %d Z" fill="#555"/>'
                 % (y, y + 26, y + 20, y + 34, y + 20))
        return y + 36

    y = pill(y, "START: " + s["start"])
    for st in (x for x in m["sheet_step"] if x["sheet"] == s["id"]):
        y = arrow(y)
        who_text = who(m, st["actor"])
        y0, b, yy = y, [], y + 36
        b.append(_t(48, yy, "%s  %s" % (st["num"], st["title"]), 24, "#111", True))
        for l in _wrap(who_text, 80):
            yy += 26
            b.append(_t(48, yy, l, 19, "#0b57b0", True))
        for bullet in st["bullets"]:
            for i, l in enumerate(_wrap(bullet, 84)):
                yy += 25
                b.append(_t(48 if i == 0 else 66, yy, ("• " if i == 0 else "") + l, 19))
        yy += 4
        if st.get("if_fails"):
            for l in _wrap(_fails(st["if_fails"]), 80):
                yy += 26
                b.append(_t(48, yy, l, 19, "#b3261e", True))
        if st.get("also_checked"):
            ls = _wrap("ALSO CHECKED: " + st["also_checked"], 76)
            h = len(ls) * 25 + 14
            yy += 12
            b.append('<rect x="42" y="%d" width="776" height="%d" rx="8" fill="#ece6ff" stroke="#6f42c1"/>' % (yy, h))
            for i, l in enumerate(ls):
                b.append(_t(54, yy + 26 + i * 25 - 2, l, 19, "#4b2a91", True))
            yy += h
        yy += 18
        you = roles[st["actor"]]["role"] == "owner"
        o.append('<rect x="30" y="%d" width="800" height="%d" rx="12" fill="%s" stroke="#6b7f96" stroke-width="2"/>'
                 % (y0, yy - y0, "#fff3b0" if you else "#f7f9fc"))
        o += b
        y = yy
    y = arrow(y)
    y = pill(y, "END: " + s["end"]) + 14
    for f in s.get("footnotes", []):
        y += 8
        for l in _wrap(f, 88):
            y += 25
            o.append(_t(30, y, l, 19, "#444"))
    return _document(y + 34, "".join(o), s["title"], rev)


def _overlap_sheet(m, s, rev):
    o = [_t(30, 52, s["title"], 32, "#111", True), _t(30, 86, s["subtitle"], 19, "#555")]
    centres = overlap_centres(len(s["columns"]))
    for i, c in enumerate(s["columns"]):
        o.append(_t(centres[i], 128, c, 18, "#0b57b0", True, "middle"))
    y = 142
    for n, r in enumerate(m["sheet_overlap_row"]):
        o.append('<rect x="20" y="%d" width="820" height="74" fill="%s" stroke="#6e7781"/>' % (y, "#f7f9fc" if n % 2 else "#fff"))
        o.append(_t(32, y + 30, "%s. %s" % (r["num"], r["name"]), 19, "#111", True))
        o.append(_t(60, y + 58, r.get("note", ""), 18, "#4b2a91"))
        for i, ch in enumerate(r["marks"]):
            cx = centres[i]
            if ch in "x2":
                o.append('<circle cx="%d" cy="%d" r="13" fill="#6f42c1"/>' % (cx, y + 26))
            if ch == "2":
                o.append(_t(cx, y + 32, "2", 17, "#fff", True, "middle"))
            if ch == "p":
                o.append('<circle cx="%d" cy="%d" r="12" fill="#ece6ff" stroke="#6f42c1" stroke-width="2"/>' % (cx, y + 26))
        y += 74
    return _document(y + 24, "".join(o), s["title"], rev)


def sheet_picture(m, sheet_id, rev):
    s = by_id(m["sheet"])[sheet_id]
    return (_steps_sheet if s["kind"] == "steps" else _overlap_sheet)(m, s, rev)


def sheet_paths(m):
    """{tree path: sheet id}, in model order."""
    return {"svg/sheet-%s.svg" % s["id"]: s["id"] for s in m.get("sheet", [])}


def sheet_titles(m):
    return [("svg/sheet-%s.svg" % s["id"], s["title"]) for s in m.get("sheet", [])]
