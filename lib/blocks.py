"""Tiny document IR: one list of blocks renders to Markdown and to HTML."""
from xml.sax.saxutils import escape


def h1(t): return ("h1", t)
def h2(t): return ("h2", t)
def p(t): return ("p", t)
def ul(items): return ("ul", list(items))
def table(head, rows): return ("table", list(head), [list(r) for r in rows])
def svg(s): return ("svg", s)
def links(items): return ("links", [(str(h), str(t)) for h, t in items])


def _cell(c):
    return str(c).replace("|", "/").replace("\n", " ")


def to_md(blocks, revision):
    out = ["<!-- factory-revision: %s -->" % revision, ""]
    for b in blocks:
        k = b[0]
        if k == "h1": out += ["# " + b[1], ""]
        elif k == "h2": out += ["## " + b[1], ""]
        elif k == "p": out += [b[1], ""]
        elif k == "ul": out += ["- " + i for i in b[1]] + [""]
        elif k == "table":
            out.append("| " + " | ".join(_cell(c) for c in b[1]) + " |")
            out.append("|" + "---|" * len(b[1]))
            out += ["| " + " | ".join(_cell(c) for c in r) + " |" for r in b[2]]
            out.append("")
        elif k == "links": out += ["- %s (%s)" % (t, h) for h, t in b[1]] + [""]
        elif k == "svg": out += ["Picture: %s (see the matching file under svg/)." % b[1], ""]
    return "\n".join(out).rstrip("\n") + "\n"


def to_html(blocks, svgs):
    out = []
    for b in blocks:
        k = b[0]
        if k in ("h1", "h2"): out.append("<%s>%s</%s>" % (k, escape(b[1]), k))
        elif k == "p": out.append("<p>%s</p>" % escape(b[1]))
        elif k == "ul": out.append("<ul>%s</ul>" % "".join("<li>%s</li>" % escape(i) for i in b[1]))
        elif k == "links": out.append("<ul>%s</ul>" % "".join("<li><a href=\"%s\">%s</a></li>" % (escape(h, {'"': "&quot;"}), escape(t)) for h, t in b[1]))
        elif k == "table":
            out.append("<div class=\"tw\"><table><tr>%s</tr>%s</table></div>" % (
                "".join("<th>%s</th>" % escape(c) for c in b[1]),
                "".join("<tr>%s</tr>" % "".join("<td>%s</td>" % escape(str(c)) for c in r)
                        for r in b[2])))
        elif k == "svg":
            body = svgs[b[1]]
            body = body[body.index("<svg"):]
            out.append("<div class=\"pic\">%s</div>" % body)
    return "\n".join(out)
