"""Return a role's text from the current release, falling back to the last good one.
Only bytes captured while verifying are ever served (no second read after the check)."""
import html
import json
import os
import re
import sys
from pathlib import Path, PurePosixPath

from . import attempt
from .common import FACTORY, sha256_bytes
from .model import BASIS, enforcement_text
from .publish import binding, read_current_info, release_root_problem, scan
from .treescan import scan_tree

HEX64 = re.compile(r"[0-9a-f]{64}")


def _tree_problem(d):
    """Why the release folder is not a plain tree ('' when it is): a symlinked folder, a symlink or special file
    inside, or anything that could not be listed or stat-ed (the shared fail-closed scanner)."""
    if d.is_symlink():
        return "release folder is a symlink"
    _, problems = scan_tree(d, read=False)
    return problems[0] if problems else ""


def _safe_rel(p):
    if not isinstance(p, str) or not p or "\\" in p or "\0" in p:
        return False
    pp = PurePosixPath(p)
    return not pp.is_absolute() and ".." not in pp.parts and "." not in pp.parts \
        and pp.as_posix() == p


def certificate_problem(inputs):
    """Why `inputs` (RELEASE.json) is not a usable certificate, or "" when it is. A certificate lists
    per git root the commit the check read and per file root the sha256 of every file it read; an
    empty or missing one certifies nothing."""
    if inputs is None:
        return "no certificate (not serveable)"
    if not isinstance(inputs, dict) or not inputs:
        return "certificate is empty or not an object"
    for rid, e in inputs.items():
        if not isinstance(rid, str) or not isinstance(e, dict):
            return "certificate entry %r is not an object" % (rid,)
        keys = {"git": {"kind", "ref", "commit", "remote_observed_at"},
                "file": {"kind", "files", "listing_sha256"}}.get(str(e.get("kind")))
        if keys is not None and set(e) - keys:
            return "certificate entry %r has unknown fields" % rid
        if any(e.get(k) is not None and not isinstance(e[k], str) for k in ("ref", "remote_observed_at")):
            return "certificate entry %r has a malformed ref or observation time" % rid
        digest = e.get("listing_sha256")
        if digest is not None and not (isinstance(digest, str) and HEX64.fullmatch(digest)):
            return "certificate entry %r has a malformed listing digest" % rid
        if e.get("kind") == "git":
            c = e.get("commit")
            if not isinstance(c, str) or not re.fullmatch(r"[0-9a-f]{40,64}", c):
                return "certificate entry %r has no commit" % rid
        elif e.get("kind") == "file":
            fl = e.get("files")
            if not isinstance(fl, dict) or not all(_safe_rel(k) and isinstance(v, str)
                                                   and (v == "absent" or HEX64.fullmatch(v))
                                                   for k, v in fl.items()):
                return "certificate entry %r has no valid file list" % rid
        else:
            return "certificate entry %r has an unknown kind" % rid
    return ""


def verify(d, require_certificate=True):
    """Returns (ok, reason, blobs). blobs maps path -> verified bytes (empty when not ok).
    A release without a valid certificate is never ok unless the caller (a same-revision republish
    that is about to write one) passes require_certificate=False."""
    d = Path(d)
    bad = _tree_problem(d)
    if bad:
        return False, bad, {}
    try:
        man_bytes = (d / "manifest.json").read_bytes()
        man = json.loads(man_bytes.decode("utf-8"))
        rel = json.loads((d / "RELEASE.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return False, "manifest or RELEASE.json unreadable", {}
    if not isinstance(man, dict) or not isinstance(rel, dict):
        return False, "manifest or RELEASE.json is not an object", {}
    rev = man.get("revision")
    if not isinstance(rev, str) or not rev:
        return False, "manifest revision is not a string", {}
    if rev != d.name:
        return False, "revision differs from folder name", {}
    if rel.get("revision") != rev:
        return False, "RELEASE.json revision differs from manifest", {}
    seq = rel.get("seq")
    if type(seq) is not int or seq < 1:
        return False, "seq is not a positive integer", {}
    # Every field is type-checked before it is hashed: a malformed value is a refusal, never an exception.
    if not isinstance(rel.get("binding"), str):
        return False, "RELEASE.json binding is not a string", {}
    if rel.get("inputs") is not None and not isinstance(rel["inputs"], dict):
        return False, "RELEASE.json inputs is not an object", {}
    if "suite" in rel and not (isinstance(rel["suite"], str) and HEX64.fullmatch(rel["suite"])):
        return False, "RELEASE.json suite is not a sha256", {}
    if require_certificate:
        why = certificate_problem(rel.get("inputs"))
        if why:
            return False, why, {}
    if require_certificate and "suite" not in rel:
        return False, "RELEASE.json has no suite digest (the current release format records the test suite)", {}
    if rel.get("binding") != binding(rev, seq, man_bytes, rel.get("inputs"), rel.get("suite")):
        return False, "RELEASE.json binding does not match", {}
    if require_certificate:
        why = certificate_problem(rel.get("inputs"))
        if why:
            return False, why, {}
    files = man.get("files")
    if not isinstance(files, dict) or not files:
        return False, "manifest files is empty or not a dict", {}
    root = d.resolve()
    blobs = {}
    for rel_path, sha in files.items():
        if not _safe_rel(rel_path) or not isinstance(sha, str) or not HEX64.fullmatch(sha):
            return False, "bad manifest entry %r" % (rel_path,), {}
        f = d / rel_path
        try:
            f.resolve().relative_to(root)
        except ValueError:
            return False, "path leaves the release " + rel_path, {}
        if not f.is_file():
            return False, "missing " + rel_path, {}
        try:
            data = f.read_bytes()
        except OSError:
            return False, "unreadable " + rel_path, {}
        if sha256_bytes(data) != sha:
            return False, "changed " + rel_path, {}
        text = data.decode("utf-8", "replace")
        if ("factory-revision: " + rev) not in text and 'factory-revision="%s"' % rev not in text:
            return False, "stamp mismatch " + rel_path, {}
        blobs[rel_path] = data
    on_disk = set(scan_tree(d, read=False)[0])
    extra = on_disk - set(files) - {"manifest.json", "RELEASE.json"}
    if extra:
        return False, "extra " + sorted(extra)[0], {}
    return True, "", blobs


def fetch(path, rdir=None, err=sys.stderr, what="file", rev=None):
    """Returns (code, bytes, revision). 0 ok, 2 file not in the release, 3 no valid release.
    Order: the CURRENT release, then the others from newest to oldest. Bytes are the verified ones.
    With `rev` (the job revision an earlier load printed) only that release is served: it must be
    one that was once made current and must verify. Otherwise 3 with the reason: there is no
    fallback to another release, so the parts of one job are never mixed."""
    rdir = Path(rdir) if rdir else FACTORY / "releases"
    why = release_root_problem(rdir)
    if why:
        print("factory-load: %s; not serving from it" % why, file=err)
        return 3, b"", ""
    valid, failed = scan(rdir)
    for name, why in failed:
        print("factory-load: release %s failed (%s)" % (name, why), file=err)
    try:
        cur, history = read_current_info(rdir)
    except (OSError, ValueError) as e:
        print("factory-load: CURRENT unusable (%s); not serving a release nobody made current" % e,
              file=err)
        return 3, b"", ""
    if cur is None:
        print("factory-load: no CURRENT; not serving a release nobody made current", file=err)
        return 3, b"", ""
    # Only releases that were once made current may be served: CURRENT first, then older ones
    # from the history. A folder that was never current (a crashed publish) is never a candidate.
    by_name = {n: (s_, d) for s_, n, d in valid}
    if rev is not None:
        return _fetch_pinned(path, rev, by_name, history, err, what)
    rels = [(by_name[n][0], n, by_name[n][1]) for n in history if n in by_name]
    if cur not in by_name:
        print("factory-load: CURRENT names %r which is not a release" % cur, file=err)
    if not rels:
        print("factory-load: no valid release", file=err)
        return 3, b"", ""
    first = cur
    for _, name, d in rels:
        ok, why, blobs = verify(d)
        if not ok:
            print("factory-load: release %s failed (%s)" % (name, why), file=err)
            continue
        data = blobs.get(path)
        if data is None:
            print("factory-load: unknown %s %s" % (what, path), file=err)
            return 2, b"", ""
        if name != first:
            print("factory-load: falling back to %s" % name, file=err)
        return 0, data, name
    print("factory-load: no valid release", file=err)
    return 3, b"", ""


def _fetch_pinned(path, rev, by_name, history, err, what):
    if rev not in history or rev not in by_name:
        print("factory-load: release %s is missing; this job is fixed to it and will not switch to "
              "another release. Start the job again with a fresh load." % rev, file=err)
        return 3, b"", ""
    ok, why, blobs = verify(by_name[rev][1])
    if not ok:
        print("factory-load: release %s is corrupt (%s); this job is fixed to it and will not switch "
              "to another release. Start the job again with a fresh load." % (rev, why), file=err)
        return 3, b"", ""
    data = blobs.get(path)
    if data is None:
        print("factory-load: unknown %s %s" % (what, path), file=err)
        return 2, b"", ""
    return 0, data, rev


def load(role, rdir=None, err=sys.stderr):
    """Returns (code, text). 0 ok, 2 unknown role, 3 no valid release."""
    code, data, _ = fetch("agent/%s.txt" % role, rdir, err, "role")
    return code, data.decode("utf-8") if code == 0 else ""


REVIEW_KINDS = {"ignored-gate-wording"}


def drift_line(factory=FACTORY, served=None):
    """One line about the last source check, built from reports/latest-check.json.
    Added only when text is served; never part of a build or a release. It names the revision
    the check was for. When the revision being served (served) is another one, or the report names
    none, it says so and gives no drift count. Anything other than a clean last check reads as
    not clean, and a missing or damaged report says so."""
    rdir = Path(factory) / "reports"
    if attempt.unrecorded(factory):
        return "Source check: an attempt could not be recorded and the earlier report could not be replaced (not clean)"
    try:
        # One consistent view of marker and report, the way the writer orders them: an attempt that
        # started and has not recorded its result is never answered with whatever report is there.
        state, raw = attempt.read_state(rdir) if rdir.is_dir() else ("missing", None)
    except OSError:
        return "Source check: the reports folder cannot be read (not clean)"
    if state == "marker":
        return "Source check: an attempt is in progress or did not finish (not clean)"
    if state == "unstable":
        return "Source check: the report kept changing while it was read (not clean)"
    if state == "missing":
        return "Source check: never checked"
    try:
        info = json.loads(raw.decode("utf-8"))
        when, code, findings = info["checked"], info["exit"], info["findings"]
        if type(code) is not int or not isinstance(findings, list) or not isinstance(when, str):
            raise ValueError("bad shape")
        kinds = [x[0] for x in findings]
        rev = info.get("revision")
        if rev is not None and not isinstance(rev, str):
            raise ValueError("bad revision")
        remote = info.get("fresh_read", {})
        if not isinstance(remote, dict) or not all(isinstance(v, str) for v in remote.values()):
            raise ValueError("bad fresh_read")
    except (OSError, ValueError, KeyError, TypeError, IndexError):
        return "Source check: last check report is unreadable (not clean)"
    if served is not None and rev != served:
        return ("Source check: the last check (%s) was for revision %s, not the revision served (%s); "
                "no result for this revision (not clean)" % (when, rev or "unknown", served))
    drifted = sum(1 for k in kinds if k not in REVIEW_KINDS and k != "unreadable")
    unread = sum(1 for k in kinds if k == "unreadable")
    review = sum(1 for k in kinds if k in REVIEW_KINDS)
    line = "Source check: checked %s for revision %s: %d drifted" % (when, rev or "unknown", drifted)
    if code == 2 or unread:
        line += ", could not check %d source(s) (not clean)" % unread
    if review:
        line += ", %d for human review" % review
    if remote:
        line += "; remote tips observed at %s" % min(remote.values())
    if code == 0 and not drifted and not unread and not review:
        return line
    if code not in (0, 1, 2):
        line += " (unknown check result, not clean)"
    elif code != 0 and not (code == 2 or unread):
        line += " (not clean)"
    return line


def job_line(rev):
    return "Job revision: %s (pass --rev %s on every later load in this job)" % (rev, rev)


def serve(role, rdir=None, err=sys.stderr, factory=FACTORY):
    """load() plus the job revision and the drift line on top. This initial load fixes the job's
    revision: it is the release actually served (the fallback one when CURRENT was unusable). The
    release bytes themselves are untouched."""
    code, data, rev = fetch("agent/%s.txt" % role, rdir, err, "role")
    if code != 0:
        return code, ""
    return code, drift_line(factory, rev) + "\n" + job_line(rev) + "\n\n" + data.decode("utf-8")


def _rule_block(r):
    lanes = "+".join(r["lanes"]) or "general"
    marks = ("" if not r.get("undecided") else " [undecided %s]" % " ".join(u["id"] for u in r["undecided"])) \
        + (" [hdr]" if r["enforcement"].get("kind") == "header-only" else "")
    out = ["%s%s  %s" % (r["id"], marks, r["title"]),
           "  Applies: %s. Roles: %s." % (lanes, ", ".join(r["roles"]) or "none (%s)" % r["no_role"]),
           ] + ["  UNDECIDED (%s): %s A: %s [%s] B: %s [%s]"
                % (u["id"], u["question"], u["a_text"], u["a_cite"], u["b_text"], u["b_cite"])
                for u in r.get("undecided", [])] + [
           "  " + r["text"]] + (["  Basis: " + BASIS[r["basis"]]] if r.get("basis") in BASIS else []) + [
           "  Enforcement: " + enforcement_text(r["enforcement"]),
           "  Source: %s" % (r["cite"] or "none")]
    out += ["  %s = %s" % (k, v) for k, v in sorted(r["sources"].items())]
    return "\n".join(out)


def serve_rules(ids=None, lane=None, role=None, rdir=None, err=sys.stderr, factory=FACTORY, rev=None):
    """Full text, enforcement and sources of the rules named by id (with or without the leading "r.")
    or by lane and/or role, from the same verified release as the role text, with the same fallback and
    the same drift line on top. With `rev` (the job revision) only that release is read, never another.
    Returns (code, text): 0 ok, 2 unknown id, lane or role (nothing served), 3 no valid release or
    the pinned release is missing or corrupt."""
    code, data, rev = fetch("agent/rules.json", rdir, err, "file", rev)
    if code != 0:
        return code, ""
    try:
        doc = json.loads(data.decode("utf-8"))
    except ValueError:
        print("factory-load: rules.json is not valid JSON", file=err)
        return 3, ""
    rules = doc["rules"]
    if lane is not None and lane not in doc["lanes"]:
        print("factory-load: unknown lane %s" % lane, file=err)
        return 2, ""
    if role is not None and role not in doc["roles"]:
        print("factory-load: unknown role %s" % role, file=err)
        return 2, ""
    if ids is not None:
        by = {r["id"]: r for r in rules}
        bad = [i for i in ids if i not in by and "r." + i not in by]
        if bad or not ids:
            print("factory-load: unknown rule id %s" % ", ".join(bad or ["(none given)"]), file=err)
            return 2, ""
        rules = [by[i] if i in by else by["r." + i] for i in ids]
    if lane is not None:
        rules = [r for r in rules if lane in r["lanes"]]
    if role is not None:
        rules = [r for r in rules if role in r["roles"]]
    head = drift_line(factory, rev) + "\nJob revision: %s\n\n%d rule(s)\n\n" % (rev, len(rules))
    return 0, head + "\n\n".join(_rule_block(r) for r in rules) + "\n"


def page(rdir=None, err=sys.stderr, factory=FACTORY):
    """The current release's factory.html with a banner (drift line and revision) as the first
    thing in the body. Returns (code, text): 0 ok, 3 no release. It only returns text: there is
    no caller-chosen destination, so there is nothing to race. The release files are never changed."""
    code, data, rev = fetch("factory.html", rdir, err, "page")
    if code != 0:
        return code, ""
    banner = ('<div style="padding:8px 12px;margin:0 0 12px;background:#fff3cd;color:#1f2328;border:1px solid #d9b44a;'
              'font:14px sans-serif">%s<br>Factory revision: %s</div>\n'
              % (html.escape(drift_line(factory, rev)), html.escape(rev)))
    text = data.decode("utf-8")
    m = re.search(r"<body[^>]*>", text)
    return 0, text[:m.end()] + "\n" + banner + text[m.end():] if m else banner + text


USAGE = ("usage: load <role-id> | load --page | load --rev <rev> --rules <id>[,<id>...] | "
         "load --rev <rev> [--role <role-id>] [--lane <lane-id>]  (<rev> is the Job revision the first load printed)")


def main(argv):
    if argv == ["--page"]:
        code, text = page()
        sys.stdout.write(text)
        return code
    if argv and argv[0] in ("--rules", "--role", "--lane", "--rev"):
        opts, i = {}, 0
        while i < len(argv):
            if argv[i] not in ("--rules", "--role", "--lane", "--rev") or i + 1 >= len(argv) or argv[i][2:] in opts \
                    or argv[i + 1].startswith("-"):
                print(USAGE, file=sys.stderr)
                return 2
            opts[argv[i][2:]] = argv[i + 1]
            i += 2
        if "rev" not in opts or len(opts) < 2:
            print("factory-load: --rev <rev> is required on every load after the first one in a job "
                  "(the first load printed it as 'Job revision').\n" + USAGE, file=sys.stderr)
            return 2
        if "rules" in opts and len(opts) > 2:
            print(USAGE, file=sys.stderr)
            return 2
        ids = opts["rules"].split(",") if "rules" in opts else None
        code, text = serve_rules(ids, opts.get("lane"), opts.get("role"), rev=opts["rev"])
        sys.stdout.write(text)
        return code
    if len(argv) != 1 or argv[0].startswith("-"):
        print(USAGE, file=sys.stderr)
        return 2
    code, text = serve(argv[0])
    sys.stdout.write(text)
    return code
