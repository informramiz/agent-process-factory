"""The generated pictures. Fixed layouts, so boxes never overlap."""
from .model import by_id, outcomes
from . import svg

M = 12                 # outer margin
CARD_W = svg.W - 2 * M


BYPASS_LEGEND = ("BYPASS: a path that skips a check. Nothing passes or rejects here; "
                 "the line says what it skips.")


def _names(m):
    n = {}
    for key in ("stage", "terminal", "role"):
        for i in m[key]:
            n[i["id"]] = i["name"]
    return n


def outcome_text(o, names):
    k = o["kind"]
    head = k + (" (%s)" % o["cause"] if k == "BLOCKED" else "")
    if k == "BYPASS":
        # Not a gate result: worded as what this path skips, then where the work goes.
        tail = " -> " + names.get(o["to"], o["to"])
        extra = " [unverified]" if o.get("status") == "unverified" else ""
        return "BYPASS, skips %s: %s%s%s" % (o["skips"], o["label"], tail, extra)
    if k == "RETRY":
        tail = " -> %s; max %d, then %s" % (names[o["to"]], o["limit"], names[o["on_limit"]])
    else:
        tail = " -> " + names.get(o["to"], o["to"])
    extra = ""
    if k == "WAIVE":
        extra += " by %s" % names[o["waiver_by"]]
    if k == "ESCALATE":
        extra += " to %s" % names[o["escalate_to"]]
    if o.get("status") == "unverified":
        extra += " [unverified]"
    if o.get("conflict"):
        extra += " [conflict %s]" % o["conflict"]
    return "%s: %s%s%s" % (head, o["label"], tail, extra)


def _marks(m, s, gates):
    """Conflict and gap markers for a stage: matches on stage, gate or outcome ids."""
    ids = {s["id"]}
    if s.get("gate") in gates:
        ids.add(s["gate"])
        ids |= {o["id"] for o in gates[s["gate"]].get("outcome", [])}
    out = ["conflict " + c["id"] for c in m["conflict"] if ids & set(c.get("affects", []))]
    out += ["gap " + g["id"] for g in m["gap"] if ids & set(g.get("affects", []))]
    return out


def lane_stages(m, lane_id):
    st = sorted([s for s in m["stage"] if s["lane"] == lane_id], key=lambda s: s["order"])
    return [s for s in st if not s.get("side")], [s for s in st if s.get("side")]


def routes_for(main, gates):
    """Non-PASS outcomes that return to an earlier main-line stage, merged by (kind, from, to)."""
    idx = {s["id"]: i for i, s in enumerate(main)}
    groups = {}
    for s in main:
        if s.get("gate") not in gates:
            continue
        for o in gates[s["gate"]].get("outcome", []):
            if o["kind"] != "PASS" and o.get("to") in idx and idx[o["to"]] < idx[s["id"]]:
                groups.setdefault((o["kind"], s["id"], o["to"]), []).append(o["id"])
    out = [{"kind": k, "src": a, "dst": b, "outs": v} for (k, a, b), v in groups.items()]
    # greedy interval colouring on stage index; shared end cards get different lanes
    order = sorted(range(len(out)), key=lambda i: (idx[out[i]["dst"]], -idx[out[i]["src"]], i))
    ends = []
    for i in order:
        lo, hi = idx[out[i]["dst"]], idx[out[i]["src"]]
        for n, e in enumerate(ends):
            if e < lo:
                ends[n] = hi
                out[i]["lane"] = n
                break
        else:
            ends.append(hi)
            out[i]["lane"] = len(ends) - 1
    return out, len(ends)


def lane_picture(m, lane_id, revision):
    lane = by_id(m["lane"])[lane_id]
    names = _names(m)
    gates = by_id(m["gate"])
    main, side = lane_stages(m, lane_id)
    routes, nlanes = routes_for(main, gates)
    gut = (4 + 7 * nlanes + 8) if nlanes else 0
    x0, cw = M + gut, CARD_W - gut
    body, y, tops = [], M, {}
    kinds = []
    for r in routes:
        if r["kind"] not in kinds:
            kinds.append(r["kind"])
    has_bypass = any(o["kind"] == "BYPASS" for s in side if s.get("gate") in gates
                     for o in gates[s["gate"]].get("outcome", []))
    if routes:
        rows = [{"text": "Return routes: the lines at the left, arrow at the stage it returns to",
                 "bold": True}]
        rows += [{"text": k, "kind": k} for k in kinds]
        if has_bypass:
            rows.append({"text": BYPASS_LEGEND, "kind": "BYPASS"})
        out, h = svg.card(M, y, CARD_W, rows, box_id="legend")
        body.append(out)
        y += h + 16
    elif has_bypass:
        out, h = svg.card(M, y, CARD_W, [{"text": "Legend", "bold": True},
                                         {"text": BYPASS_LEGEND, "kind": "BYPASS"}], box_id="legend")
        body.append(out)
        y += h + 16

    def rows_for(s):
        g = gates.get(s.get("gate"))
        if g and g["kind"] == "bypass":
            gate_txt = "no gate on this path (%s)" % g["name"]
        else:
            gate_txt = "gate: %s" % (g["name"] if g else "none")
        rows = [{"text": s["name"], "bold": True},
                {"text": "owner: %s. %s" % (names[s["owner"]], gate_txt), "muted": True}]
        if s["name"].startswith("BYPASS, not enforced:"):
            rows.append({"text": "source: " + s["cite"], "muted": True})
        mk = _marks(m, s, gates)
        if mk:
            rows.append({"text": "touched by: " + ", ".join(mk), "muted": True})
        if s.get("next"):
            rows.append({"text": "next -> " + names[s["next"]]})
        if s.get("gate"):
            for o in gates[s["gate"]].get("outcome", []):
                rows.append({"text": outcome_text(o, names), "kind": o["kind"]})
        return rows

    prev = None
    heights = {}
    for s in main:
        if prev is not None:
            edge = None
            if prev.get("next") == s["id"]:
                edge = "next"
            elif prev.get("gate") in gates:
                for o in gates[prev["gate"]].get("outcome", []):
                    if o["kind"] == "PASS" and o["to"] == s["id"]:
                        edge = "PASS"
            if edge:
                body.append(svg.vline(x0 + 20, y, y + 28))
                lab, _ = svg.label(x0 + 30, y + 6, 100, edge)
                body.append(lab)
            y += 28
        out, h = svg.card(x0, y, cw, rows_for(s), box_id=s["id"])
        body.append(out)
        tops[s["id"]], heights[s["id"]] = y, h
        y += h
        prev = s
    # route lines
    used = {}

    def attach(sid):
        k = used.get(sid, 0)
        used[sid] = k + 1
        return tops[sid] + min(14 + 6 * k, heights[sid] - 6)
    for r in routes:
        gx = M + 4 + 7 * r["lane"]
        ys, yt = attach(r["src"]), attach(r["dst"])
        pts = [(x0, ys), (gx, ys), (gx, yt), (x0, yt)]
        d = "M%d %dL%d %dL%d %dL%d %d" % (x0, ys, gx, ys, gx, yt, x0 - 6, yt)
        k = r["kind"]
        body.append('<g class="f-rt"><path class="f-r f-r-%s" d="%s" data-route="%s" '
                    'data-from="%s" data-to="%s"/><path class="f-rh-%s" d="M%d %dL%d %dL%d %dZ"/></g>'
                    % (svg.attr(k), d, " ".join("%d,%d" % p for p in pts), svg.attr(r["src"]),
                          svg.attr(r["dst"]), svg.attr(k),
                       x0, yt, x0 - 7, yt - 4, x0 - 7, yt + 4))
    if side:
        y += 20
        lab, h = svg.label(M, y, CARD_W, "Other ways in (not on the main line)", muted=False)
        body.append(lab)
        y += h + 6
        for s in side:
            out, h = svg.card(M, y, CARD_W, rows_for(s), box_id=s["id"])
            body.append(out)
            y += h + 12
        y -= 12
    return svg.document(y + M, "\n".join(body), lane["name"] + " lane",
                        "Stages in order with every outcome and where it goes.", revision)


def main_picture(m, lane_id, revision):
    """Short overview: stage names and owners on the main line only."""
    names = _names(m)
    lane = by_id(m["lane"])[lane_id]
    main, _ = lane_stages(m, lane_id)
    body, y = [], M
    for i, s in enumerate(main):
        if i:
            body.append(svg.vline(M + 20, y, y + 14))
            y += 14
        out, h = svg.card(M, y, CARD_W, [{"text": "%d. %s" % (i + 1, s["name"]), "bold": True},
                                         {"text": names[s["owner"]], "muted": True}],
                          box_id="main." + s["id"])
        body.append(out)
        y += h
    return svg.document(y + M, "\n".join(body), lane["name"] + " main line",
                        "Main line only: stage names and owners.", revision)


def lane_outcomes(m, lane_id):
    st = by_id(m["stage"])
    return [o for o in outcomes(m) if st[o["stage"]]["lane"] == lane_id]


def loops_picture(m, revision, lane_id):
    names = _names(m)
    gates = by_id(m["gate"])
    outs = [o for o in lane_outcomes(m, lane_id) if o["kind"] != "PASS"]
    kinds = []
    for o in outs:
        if o["kind"] not in kinds:
            kinds.append(o["kind"])
    body, y = [], M
    for k in kinds:
        lab, h = svg.label(M + 14, y, CARD_W - 14, k, muted=False)
        body.append('<circle class="f-k-%s" cx="%d" cy="%d" r="5"/>' % (svg.attr(k), M + 5, y + 8))
        body.append(lab)
        y += h + 6
        for o in [o for o in outs if o["kind"] == k]:
            rows = [{"text": outcome_text(o, names), "kind": k},
                    {"text": "at: %s (%s)" % (names[o["stage"]], gates[o["gate"]]["name"]),
                     "muted": True}]
            out, ch = svg.card(M, y, CARD_W, rows, box_id=o["id"])
            body.append(out)
            y += ch + 8
        y += 6
    return svg.document(y + M - 6, "\n".join(body), "Failure loops: " + lane_id,
                        "Every non-PASS outcome: from where, to where.", revision)


def roles_picture(m, revision):
    roles = by_id(m["role"])
    body, y = [], M
    bw, mid = 100, 134
    for h in m["handoff"]:
        a, _ = svg.card(M, y, bw, [{"text": roles[h["from"]]["name"], "bold": True}])
        _ah = svg.card(M, y, bw, [{"text": roles[h["from"]]["name"], "bold": True}])[1]
        bh = svg.card(svg.W - M - bw, y, bw, [{"text": roles[h["to"]]["name"], "bold": True}])[1]
        lab, lh = svg.label(M + bw + 8, y, mid, h["what"], muted=False)
        height = max(_ah, bh, lh + 16)
        a, _ = svg.card(M, y, bw, [{"text": roles[h["from"]]["name"], "bold": True}])
        b, _ = svg.card(svg.W - M - bw, y, bw, [{"text": roles[h["to"]]["name"], "bold": True}])
        body += [a, b, lab, svg.hline(M + bw + 8, svg.W - M - bw - 8, y + height - 6, "handoff:" + h["id"])]
        y += height + 12
    return svg.document(y + M - 12, "\n".join(body), "Roles and hand-offs",
                        "Who hands what to whom.", revision)


def overview_edges(m):
    """Return and bypass edges between lanes, derived from the model.

    Return edge Y -> X: a non-PASS, non-BYPASS outcome of a gate in lane Y that goes to the stage
    a terminal continues at, where lane X hands its work to that terminal.
    Forward edge X -> Y: lane X has a stage or gate outcome that ends at a terminal whose
    continues stage is in lane Y.
    Bypass edge: a [[bypass]] entry, from its from_lane to the lane of its stage. When both are
    the same lane there is nothing to draw between lanes; it is listed in that lane's card.
    """
    stage_lane = {s["id"]: s["lane"] for s in m["stage"]}
    gate_lane = {g["id"]: stage_lane.get(g.get("stage")) for g in m["gate"]}
    returns = {}
    for t in m["terminal"]:
        target = t.get("continues")
        if not target:
            continue
        feeders = {s["lane"] for s in m["stage"] if s.get("next") == t["id"]}
        for g in m["gate"]:
            if any(o.get("to") == t["id"] for o in g.get("outcome", [])):
                feeders.add(gate_lane[g["id"]])
        for g in m["gate"]:
            y = gate_lane[g["id"]]
            for o in g.get("outcome", []):
                if o.get("to") == target and o["kind"] not in ("PASS", "BYPASS"):
                    for x in feeders - {y}:
                        returns.setdefault((y, x), set()).add(o["kind"])
    forwards = set()
    for t in m["terminal"]:
        target = t.get("continues")
        if not target:
            continue
        for s in m["stage"]:
            if s.get("next") == t["id"] and s["lane"] != stage_lane.get(target):
                forwards.add((s["lane"], stage_lane.get(target)))
        for g in m["gate"]:
            if any(o.get("to") == t["id"] for o in g.get("outcome", [])) \
                    and gate_lane[g["id"]] != stage_lane.get(target):
                forwards.add((gate_lane[g["id"]], stage_lane.get(target)))
    bypasses = []
    for b in m["bypass"]:
        dest = stage_lane.get(b["stage"])
        bypasses.append({"name": b["name"], "skips": b["skips"], "src": b["from_lane"],
                         "dst": dest, "drawn": b["from_lane"] != dest})
    return {"returns": {k: sorted(v) for k, v in sorted(returns.items())}, "bypasses": bypasses,
            "forwards": sorted(forwards)}


def _return_kind(kinds):
    return "FAIL-defect" if "FAIL-defect" in kinds else kinds[0]


def _arrow(x, y1, y2, kind, edge):
    """Vertical arrow from y1 to y2 (up when y2 < y1), in the kind's colour, tagged data-edge."""
    d = -1 if y2 < y1 else 1
    return ('<path class="f-r f-r-%s" data-edge="%s" d="M%d %dL%d %d"/>'
            '<path class="f-rh-%s" d="M%d %dL%d %dL%d %dZ"/>'
            % (svg.attr(kind), svg.attr(edge), x, y1, x, y2 - 5 * d, svg.attr(kind), x, y2, x - 4, y2 - 6 * d, x + 4, y2 - 6 * d))


GUTTER = 16     # left strip for bypass lines; all boxes start to its right
RET_DX = 8      # a return arrow sits this far right of the forward arrow


def overview_picture(m, revision):
    edges = overview_edges(m)
    layers = {}
    for l in m["lane"]:
        layers.setdefault(l["order"], []).append(l)
    stage_n = {}
    for s in m["stage"]:
        stage_n[s["lane"]] = stage_n.get(s["lane"], 0) + 1
    st_lane = {x["id"]: x["lane"] for x in m["stage"]}
    gate_n, out_n = {}, {}
    for g in m["gate"]:
        ln = st_lane.get(g.get("stage"))
        gate_n[ln] = gate_n.get(ln, 0) + 1
        out_n[ln] = out_n.get(ln, 0) + len(g.get("outcome", []))
    name = {l["id"]: l["name"] for l in m["lane"]}
    left = M + GUTTER
    inner_w = svg.W - M - left

    def extra_rows(lane_id):
        rows = []
        back = {}
        for (src, dst), kinds in edges["returns"].items():
            if src == lane_id:
                back.setdefault(tuple(kinds), []).append(name[dst])
        for kinds, dsts in back.items():
            rows.append({"text": "Failures return to %s: %s" % (" and ".join(dsts), ", ".join(kinds)),
                         "kind": _return_kind(list(kinds))})
        for b in edges["bypasses"]:
            if b["dst"] == lane_id and b["drawn"]:
                rows.append({"text": "BYPASS from %s, skips %s" % (name[b["src"]], b["skips"]),
                             "kind": "BYPASS"})
            if b["src"] == lane_id and not b["drawn"]:
                rows.append({"text": "BYPASS, skips %s (no line: same lane)" % b["skips"],
                             "kind": "BYPASS"})
        return rows

    body, y = [], M
    pos = {}                                    # lane id -> (x, top, w, h)
    prev = []                                   # lane ids of the layer above
    for order in sorted(layers):
        lanes = layers[order]
        n = len(lanes)
        w = (inner_w - (n - 1) * 8) // n
        rets = [(k, v) for k, v in edges["returns"].items()
                if k[1] in {p for p in prev} and k[0] in {l["id"] for l in lanes}]
        top = y
        outs, hs = [], []
        for i, l in enumerate(lanes):
            x = left + i * (w + 8)
            if l["modelled"]:
                rows = [{"text": l["name"], "bold": True},
                        {"text": "%d stages, %d gates, %d outcomes" % (
                            stage_n.get(l["id"], 0), gate_n.get(l["id"], 0), out_n.get(l["id"], 0)),
                         "muted": True}] + extra_rows(l["id"])
                out, h = svg.card(x, top, w, rows, box_id="lane." + l["id"])
            else:
                rows = [{"text": l["name"], "bold": True},
                        {"text": "not modelled yet", "muted": True}]
                out, h = svg.card(x, top, w, rows, cls="f-stub", box_id="lane." + l["id"])
            pos[l["id"]] = (x, top, w, h)
            outs.append(out)
            hs.append(h)
        if prev:
            here = {l["id"] for l in lanes}
            for pid in prev:
                px, ptop, pw, ph = pos[pid]
                has_ret = any(k[1] == pid for k, _ in rets)
                fx = px + pw // 2 - (RET_DX // 2 if has_ret else 0)
                for dst in sorted(here):
                    if (pid, dst) in edges["forwards"]:
                        body.append(svg.vline(fx, ptop + ph, top, "forward:%s>%s" % (pid, dst)))
            for (src, dst), kinds in rets:
                px, ptop, pw, ph = pos[dst]
                rx = px + pw // 2 + RET_DX // 2 + 2
                body.append(_arrow(rx, top, ptop + ph, _return_kind(kinds),
                                   "return:%s>%s" % (src, dst)))
        body += outs
        prev = [l["id"] for l in lanes]
        y = top + max(hs) + 24
    # bypass lines run in the left strip, from the source lane to the destination lane
    drawn = []
    for b in edges["bypasses"]:
        if b["drawn"] and (b["src"], b["dst"]) not in drawn:
            drawn.append((b["src"], b["dst"]))
    for n_, (src, dst) in enumerate(drawn):
        gx = 3 + n_ * 4
        sx, st_, sw, sh = pos[src]
        dx, dt, dw, dh = pos[dst]
        y1, y2 = st_ + sh // 2, dt + dh // 2
        body.append('<path class="f-r f-r-BYPASS" data-edge="bypass:%s>%s" stroke-dasharray="4 3" '
                    'd="M%d %dL%d %dL%d %dL%d %d"/>'
                    % (svg.attr(src), svg.attr(dst), sx, y1, gx, y1, gx, y2, dx - 5, y2))
        body.append('<path class="f-rh-BYPASS" d="M%d %dL%d %dL%d %dZ"/>'
                    % (dx, y2, dx - 6, y2 - 4, dx - 6, y2 + 4))
    return svg.document(y - 24 + M, "\n".join(body), "Factory overview",
                        "Lanes from build to release, with failure returns and bypass paths. "
                        "Dashed lanes are not modelled yet.", revision)


def lane_stub_picture(lane, revision):
    rows = [{"text": lane["name"], "bold": True},
            {"text": "Not modelled yet. No stages are recorded for this lane. "
                     "Do not read this as done.", "muted": False}]
    out, h = svg.card(M, M, CARD_W, rows, cls="f-stub")
    return svg.document(h + 2 * M, out, lane["name"] + " (not modelled yet)",
                        "Placeholder for a lane that has no model.", revision)
