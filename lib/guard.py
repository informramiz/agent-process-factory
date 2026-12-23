"""Root guard. A model may use only the root ids listed in [guard] shared_roots of factory.toml, and name only the
repositories in shared_repos."""
import re
import unicodedata

from . import config

_CFG = config.guard()
SHARED_ROOTS = tuple(_CFG["shared_roots"])  # factory.toml [guard] shared_roots


def shared_root_errors(m):
    """Errors for every root, source, discover, ignored or baseline entry whose root is not shared."""
    bad = []

    def check(where, root):
        if root is not None and root not in SHARED_ROOTS:
            bad.append("non-shared-root: %s uses root %r, which is not one of %s"
                       % (where, root, ", ".join(SHARED_ROOTS)))

    for r in m.get("root", []):
        check("root %s" % r.get("id"), r.get("id"))
    for s in m.get("source", []):
        check("source %s" % s.get("id"), s.get("root"))
    for d in m.get("discover", []):
        for r in ([d["root"]] if d.get("root") else []) + list(d.get("roots", [])):
            check("a discover entry", r)
    for key, label in (("ignored", "ignored entry"), ("known", "baseline entry")):
        for x in m.get(key, []):
            check("%s %s" % (label, x.get("path")), x.get("root"))
    return bad


ROOT_FIRST = re.compile(r"(?<![\w./:-])([A-Za-z][\w-]*):(?!//)([\w.-]+/[\w./-]*)")


STYLE = re.compile(r"<style\b.*?</style>", re.S | re.I)


def tree_errors(m, tree):
    """Output pages must not cite a root-first path (<name>:<dir>/<file>) under any root that is not shared.

    Style sheets (font:13px/..) are not paths, so <style> blocks and svg pages are skipped."""
    errs = []
    for rel, data in sorted(tree.items()):
        if not isinstance(data, str) or rel.endswith(".svg"):
            continue
        data = STYLE.sub("", data)
        for name in sorted({x.group(1) for x in ROOT_FIRST.finditer(data)} - set(SHARED_ROOTS)):
            errs.append("non-shared-root: output %s cites a path under root %s, which is not one of %s"
                        % (rel, name, ", ".join(SHARED_ROOTS)))
    for rel, data in sorted(tree.items()):
        if isinstance(data, str):
            errs += repo_errors("output " + rel, data) + origin_tag_errors("output " + rel, data)
    return errs


# ---- identity checks: repositories and origin tags -------------------

# Repositories a model may name: factory.toml [guard] shared_repos.
SHARED_REPOS = frozenset(_CFG["shared_repos"])
# Role and format words that may stand in front of a platform word; anything else of the shape is an origin tag.
ROLE_WORDS = frozenset(_CFG["role_words"])  # factory.toml [guard] role_words

# Repo-shaped strings: an owner from [guard] repo_owners, or a name matching one of repo_name_patterns,
# then "/name". With neither configured nothing matches (only github.com paths are checked).
_ALTS = [re.escape(o) for o in _CFG["repo_owners"]] + list(_CFG["repo_name_patterns"])
REPO = re.compile(r"(?<![\w./-])(?:https?://github\.com/|git@github\.com:)?(" + ("|".join(_ALTS) if _ALTS else r"(?!)") + r")"
                  r"/([A-Za-z0-9._-]+)")
_OWNERS = {o.casefold() for o in _CFG["repo_owners"]}
GITHUB = re.compile(r"(?:github\.com[/:])([A-Za-z0-9_.-]+)/([A-Za-z0-9_.-]+)", re.I)
ORIGIN_TAG = re.compile("|".join(_CFG["origin_tag_patterns"]) or r"(?!)")  # none configured: nothing matches


def repo_errors(where, text):
    """Every owner/repo string (an owner/name path or a GitHub URL) not on the shared allow list."""
    bad = []
    seen = set()
    for m in list(GITHUB.finditer(text)) + list(REPO.finditer(text)):
        full = (m.group(1) + "/" + m.group(2)).rstrip(".")
        if full.casefold() in {r.casefold() for r in SHARED_REPOS}:
            continue
        if m.re is REPO and m.group(1).casefold() not in _OWNERS:
            continue
        if full not in seen:
            seen.add(full)
            bad.append("app-repo: %s names the repo %s, which is not a shared repo" % (where, full))
    return bad


def origin_tag_errors(where, text):
    """Text matching one of [guard] origin_tag_patterns (e.g. ticket or build labels that must not leak into a model)."""
    bad = []
    for m in ORIGIN_TAG.finditer(text):
        if m.re.groups and m.group(1) in ROLE_WORDS:
            continue
        bad.append("origin-tag: %s holds the origin tag %r" % (where, m.group(0)))
    return bad


def strings(node, label=""):
    """Every string in a loaded model, with its path; dict keys are yielded too (ids, field names)."""
    if isinstance(node, str):
        yield label, node
    elif isinstance(node, dict):
        for k, v in node.items():
            yield label + "/key", str(k)
            yield from strings(v, "%s/%s" % (label, k))
    elif isinstance(node, (list, tuple)):
        for i, v in enumerate(node):
            yield from strings(v, "%s[%d]" % (label, i))


def identity_errors(m):
    """repo and origin-tag errors over every string of the model: ids, cites, paths, titles and texts."""
    errs = []
    for label, text in strings(m):
        errs += repo_errors(label, text) + origin_tag_errors(label, text)
    return errs


# ---- ids named in prose must exist ------------------------------------------------------------------

BASE_PREFIXES = ("r", "g", "t", "h", "o")


def model_ids(m):
    ids = set()

    def walk(n):
        if isinstance(n, dict):
            if isinstance(n.get("id"), str):
                ids.add(n["id"])
            for v in n.values():
                walk(v)
        elif isinstance(n, list):
            for v in n:
                walk(v)

    walk(m)
    return ids


def id_mention_regex(ids):
    """Rule, gate, stage, handoff, terminal and outcome ids (a known prefix, a dot, a slug), conflict ids
    (c1) and gap ids (G1). Zero-padded numbers such as G01 are not gap ids."""
    prefixes = set(BASE_PREFIXES) | {i.split(".")[0] for i in ids if re.match(r"[a-z]+\.[a-z0-9]", i)}
    alt = "|".join(sorted(prefixes, key=len, reverse=True))
    return re.compile(r"(?<![\w./:-])((?:%s)\.[a-z0-9]{2}[a-z0-9]*(?:-[a-z0-9]+)*|c[1-9]\d{0,2}|G[1-9]\d{0,2})(?!\w)" % alt)


def unknown_id_errors(m):
    """A note, text, label, enforcement note or check_note that names a rule, gate, stage, outcome, handoff,
    terminal, conflict or gap id that does not exist. The `id` field itself is not scanned."""
    ids = model_ids(m)
    rx = id_mention_regex(ids)
    errs = []

    def walk(n, label, key=""):
        if isinstance(n, str):
            if key != "id":
                for x in rx.finditer(n):
                    # a rule text may quote a source's own numbering
                    if key == "text" and label.startswith("model/rule[") and re.fullmatch(r"G\d+", x.group(1)):
                        continue
                    if x.group(1) not in ids:
                        errs.append("unknown-id-mention: %s names %s, which does not exist" % (label, x.group(1)))
        elif isinstance(n, dict):
            for k, v in n.items():
                walk(v, "%s/%s" % (label, k), k)
        elif isinstance(n, list):
            for i, v in enumerate(n):
                walk(v, "%s[%d]" % (label, i), key)

    walk(m, "model")
    return errs
