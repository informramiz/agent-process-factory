"""Tiny SVG writer. Integer coordinates only, text measured by a conservative estimate."""
import math
from xml.sax.saxutils import escape

W = 390
# The picture is drawn on a 390-unit canvas but shown in the page body (390 px less 2 x 12 px padding
# = 366 px at a 390 px viewport), so one unit is 0.94 px. 13 units is 12.2 CSS px, which keeps the
# smallest text at or above 12 px.
FS = 13
CW = FS * 0.6     # estimated width of one character (0.6 em, conservative)
LH = 17
PAD = 8
KIND_COLORS = {
    "PASS": ("#1a7f37", "#3fb950"), "FAIL-defect": ("#cf222e", "#ff7b72"),
    "FAIL-nodefect": ("#1b2a6b", "#a5b4fc"), "BLOCKED": ("#8250df", "#d2a8ff"),
    "VOID": ("#636c76", "#8b949e"), "RETRY": ("#0969da", "#79c0ff"),
    "ESCALATE": ("#bf3989", "#ff9bce"), "WAIVE": ("#9a6700", "#e3b341"),
    "REJECT": ("#7d1d3f", "#f49ac1"), "CARRY": ("#116329", "#56d364"),
    "BYPASS": ("#007580", "#4dd0e1"), "ERROR": ("#57606a", "#9198a1"),
}

STYLE = (
    ".f-bg{fill:#ffffff}.f-card{fill:#f6f8fa;stroke:#8c959f;stroke-width:1}"
    ".f-stub{fill:none;stroke:#8c959f;stroke-width:1;stroke-dasharray:5 4}"
    ".f-t{fill:#1f2328;font:%dpx sans-serif}" % FS + ".f-h{font-weight:700}.f-m{fill:#57606a}"
    ".f-a{stroke:#57606a;stroke-width:1.5;fill:none}.f-ah{fill:#57606a}"
    + "".join(".f-k-%s{fill:%s}" % (k, c[0]) for k, c in KIND_COLORS.items())
    + ".f-r{fill:none;stroke-width:1.5}"
    + "".join(".f-r-%s{stroke:%s}.f-rh-%s{fill:%s}" % (k, c[0], k, c[0])
              for k, c in KIND_COLORS.items())
    + "@media (prefers-color-scheme:dark){"
    ".f-bg{fill:#0d1117}.f-card{fill:#161b22;stroke:#6e7681}.f-stub{stroke:#6e7681}"
    ".f-t{fill:#e6edf3}.f-m{fill:#8b949e}.f-a{stroke:#8b949e}.f-ah{fill:#8b949e}"
    + "".join(".f-k-%s{fill:%s}" % (k, c[1]) for k, c in KIND_COLORS.items())
    + "".join(".f-r-%s{stroke:%s}.f-rh-%s{fill:%s}" % (k, c[1], k, c[1])
              for k, c in KIND_COLORS.items())
    + "}"
)


def est(s):
    return int(math.ceil(len(s) * CW))


def wrap(text, width):
    """Greedy word wrap so every line's estimated width fits in `width` px."""
    maxc = max(4, int(width // CW))
    lines, cur = [], ""
    for word in str(text).split():
        while len(word) > maxc:
            if cur:
                lines.append(cur)
                cur = ""
            lines.append(word[:maxc])
            word = word[maxc:]
        if not cur:
            cur = word
        elif len(cur) + 1 + len(word) <= maxc:
            cur += " " + word
        else:
            lines.append(cur)
            cur = word
    if cur or not lines:
        lines.append(cur)
    return lines


def attr(v):
    """Escape a value for use inside a double-quoted XML/HTML attribute."""
    return escape(str(v), {'"': "&quot;", "'": "&#x27;"})


def text(x, y, s, bold=False, muted=False):
    cls = "f-t" + (" f-h" if bold else "") + (" f-m" if muted else "")
    return '<text class="%s" x="%d" y="%d">%s</text>' % (attr(cls), x, y, escape(s))


def card(x, y, w, rows, cls="f-card", pad=PAD, box_id=""):
    """rows: list of dict(text, kind=None, bold=False, muted=False). Returns (svg, height)."""
    cur = y + pad
    parts = []
    for r in rows:
        indent = 14 if r.get("kind") else 0
        lines = wrap(r["text"], w - 2 * pad - indent)
        if r.get("kind"):
            parts.append('<circle class="f-k-%s" cx="%d" cy="%d" r="4"/>'
                         % (attr(r["kind"]), x + pad + 5, cur + 8))
        for ln in lines:
            parts.append(text(x + pad + indent, cur + FS, ln, r.get("bold"), r.get("muted")))
            cur += LH
        cur += 4
    h = cur - y - 4 + pad
    head = ('<g class="f-b" data-box="%d,%d,%d,%d"%s><rect class="%s" x="%d" y="%d" width="%d" '
            'height="%d" rx="6"/>' % (x, y, w, h, (' id="%s"' % attr(box_id)) if box_id else "",
                                      attr(cls), x, y, w, h))
    return head + "".join(parts) + "</g>", h


def label(x, y, w, s, muted=True):
    """Free text block (no border) that is still measured as a box. Returns (svg, height)."""
    lines = wrap(s, w)
    parts = [text(x, y + FS + i * LH, ln, muted=muted) for i, ln in enumerate(lines)]
    h = len(lines) * LH
    return ('<g class="f-b" data-box="%d,%d,%d,%d">%s</g>' % (x, y, w, h, "".join(parts))), h


def vline(x, y1, y2, edge=None):
    tag = ' data-edge="%s"' % attr(edge) if edge else ""
    return ('<path class="f-a"%s d="M%d %dL%d %d"/><path class="f-ah" d="M%d %dL%d %dL%d %dZ"/>'
            % (tag, x, y1, x, y2 - 5, x, y2, x - 4, y2 - 6, x + 4, y2 - 6))


def hline(x1, x2, y, edge=None):
    tag = ' data-edge="%s"' % attr(edge) if edge else ""
    return ('<path class="f-a"%s d="M%d %dL%d %d"/><path class="f-ah" d="M%d %dL%d %dL%d %dZ"/>'
            % (tag, x1, y, x2 - 5, y, x2, y, x2 - 6, y - 4, x2 - 6, y + 4))


def document(h, body, title, desc, revision):
    return (
        '<!-- factory-revision: %s -->\n'
        '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 %d %d" width="100%%" '
        'data-factory-revision="%s" role="img">\n<title>%s</title>\n<desc>%s</desc>\n'
        '<style>%s</style>\n<rect class="f-bg" x="0" y="0" width="%d" height="%d"/>\n%s\n</svg>\n'
        % (attr(revision).replace("--", "- -"), W, h, attr(revision), escape(title), escape(desc), STYLE, W, h, body))
