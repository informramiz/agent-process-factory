"""Drift check: compare declared sources with what is there now. Read-only, no fetch.
The only network use is a read-only ls-remote per git root, in check, never in build."""
import re
import json
import os
import subprocess
import sys
import time
from pathlib import Path

from . import config
from .common import FACTORY, sha256_bytes
from .model import cite_findings, load

CLEAN, DRIFT, COULD_NOT = 0, 1, 2
LS_REMOTE_TIMEOUT = 30


# Wording that marks a gate, a block or a refusal. An ignored file that says it is reported for a human to look at.
GATE_WORDING = re.compile(
    r"\b(gates?|gated|gating|blocks? (?:the )?(?:release|merge|upload|submission|ship)\w*"
    r"|must not (?:release|merge|upload|submit|ship)\w*|refus\w+|hard stop|exit 1)\b", re.I)


def gate_hits(text):
    """Sorted unique lower-case matches of gate-like wording in text."""
    return sorted({m.group(0).lower() for m in GATE_WORDING.finditer(text)})


def glob_match(name, pattern):
    """`*` matches within one folder level, `**` matches any depth (`a/**/b` also matches `a/b`)."""
    rx, i = "", 0
    while i < len(pattern):
        if pattern.startswith("**/", i):
            rx += "(?:.*/)?"
            i += 3
        elif pattern.startswith("**", i):
            rx += ".*"
            i += 2
        elif pattern[i] == "*":
            rx += "[^/]*"
            i += 1
        else:
            rx += re.escape(pattern[i])
            i += 1
    return re.fullmatch(rx, name) is not None


def unsafe_path(path):
    """Why a source path may not be read under a file root ('' when it may): absolute, '..', '.' or empty parts."""
    p = str(path)
    if not p or p.startswith("/") or "\\" in p or "\0" in p:
        return "not a relative path inside the root"
    if any(part in ("", ".", "..") for part in p.split("/")):
        return "has an empty, '.' or '..' part"
    return ""


class Unreadable(Exception):
    pass


class Absent(Exception):
    pass


class GitReader:
    """Read-only git: cat-file, rev-parse, ls-tree. Never fetch. Any git failure
    that is not a plain 'path is absent' raises Unreadable (could not check)."""

    def __init__(self, repo, ref):
        self.repo, self.ref = str(repo), ref
        # Always the full ref name. The shorthand `origin/main` is ambiguous: git prefers a tag or
        # a head of that name over refs/remotes/origin/main, so a same-named tag would be read.
        # A full 40-hex commit id names itself (a pinned read_ref); it cannot collide with a ref.
        # HEAD is the symbolic ref itself (git resolves it before any tag or branch), not refs/heads/HEAD.
        self.full = ref if ref == "HEAD" or ref.startswith("refs/") or re.fullmatch(r"[0-9a-f]{40}", ref) else (
            "refs/remotes/" + ref if "/" in ref else "refs/heads/" + ref)
        short = self.full[len("refs/remotes/"):] if self.full.startswith("refs/remotes/") else ref
        self.remote, self.branch = (short.split("/", 1) + [""])[:2] if "/" in short else ("", short)

    def _run(self, cmd, env=None, timeout=60):
        return subprocess.run(cmd, capture_output=True, timeout=timeout, env=env)

    def _git(self, *a):
        """Runs git. A timeout or a missing git is Unreadable, never an empty result."""
        try:
            return self._run(["git", "-C", self.repo] + list(a))
        except subprocess.TimeoutExpired:
            raise Unreadable("git timed out in %s" % Path(self.repo).name)
        except OSError as e:
            raise Unreadable("git could not run: %s" % e)

    def _pin(self):
        """Resolve the ref to one commit sha, once. Every later read, listing and the freshness
        proof use that sha, so a ref that moves part-way cannot mix two states."""
        if getattr(self, "_pinned", None) is None:
            if not Path(self.repo).is_dir():
                raise Unreadable("ref %s not readable in %s" % (self.ref, Path(self.repo).name))
            r = self._git("rev-parse", "--verify", "--quiet", self.full + "^{commit}")
            sha = r.stdout.decode(errors="replace").strip() if r.returncode == 0 else ""
            if not sha:
                raise Unreadable("ref %s not readable in %s" % (self.ref, Path(self.repo).name))
            self._pinned = sha
        return self._pinned

    def ok(self):
        try:
            self._pin()
            return True
        except Unreadable:
            return False

    def read(self, path):
        sha = self._pin()
        r = self._git("cat-file", "-p", "%s:%s" % (sha, path))
        if r.returncode == 0:
            return r.stdout
        t = self._git("ls-tree", "--name-only", sha, "--", path)
        if t.returncode != 0:
            raise Unreadable("git failed reading %s" % path)
        if t.stdout.strip():  # the tree lists it but the blob would not read: not "missing"
            raise Unreadable("%s is listed but its blob could not be read" % path)
        raise Absent(path)

    def read_at(self, ref, path):
        """The blob at an explicit commit (a source's read_ref). Any failure is unreadable."""
        r = self._git("cat-file", "-p", "%s:%s" % (ref, path))
        if r.returncode != 0:
            raise Unreadable("read_ref %s:%s not readable" % (str(ref)[:8], path))
        return r.stdout

    def listing(self):
        sha = self._pin()
        r = self._git("ls-tree", "-r", "-z", "--name-only", sha)
        if r.returncode != 0:
            raise Unreadable("git ls-tree failed (code %d)" % r.returncode)
        return sorted(os.fsdecode(n) for n in r.stdout.split(b"\0") if n)

    def _sha(self):
        return self._pin()

    def pinned_commit(self):
        """The commit every read used, or None when nothing was read yet."""
        return getattr(self, "_pinned", None)

    def _now(self):
        r = self._git("rev-parse", "--verify", "--quiet", self.full + "^{commit}")
        if r.returncode != 0:
            raise Unreadable("ref %s not readable" % self.ref)
        return r.stdout.decode().strip()

    def verify_pinned(self):
        """Called last: the ref must still name the commit every read used."""
        if self._now() != self._pin():
            raise Unreadable("%s: ref %s moved during the check (was %s)"
                             % (Path(self.repo).name, self.ref, self._pin()[:8]))

    def freshness(self):
        """Proves the local ref is the remote's current tip. Runs read-only
        `git ls-remote <remote> refs/heads/<branch>` (no fetch, no prompt, bounded time) and
        compares with the local ref. Returns the read time when equal. Different sha, a failure,
        a timeout or a missing branch all raise Unreadable (could not check, never clean)."""
        name = Path(self.repo).name
        if not self.remote or not self.branch:
            raise Unreadable("%s: ref %s names no remote branch" % (name, self.ref))
        local = self._pin()
        if self._now() != local:
            raise Unreadable("%s: ref %s moved during the check (was %s)" % (name, self.ref, local[:8]))
        env = dict(os.environ, GIT_TERMINAL_PROMPT="0",
                   GIT_SSH_COMMAND="ssh -o BatchMode=yes -o ConnectTimeout=15")
        want = "refs/heads/" + self.branch
        try:
            r = self._run(["git", "-C", self.repo, "ls-remote", self.remote, want],
                          env=env, timeout=LS_REMOTE_TIMEOUT)
        except subprocess.TimeoutExpired:
            raise Unreadable("%s: ls-remote timed out" % name)
        except OSError as e:
            raise Unreadable("%s: ls-remote could not run: %s" % (name, e))
        if r.returncode != 0:
            raise Unreadable("%s: ls-remote failed (code %d)" % (name, r.returncode))
        remote = [ln.split("\t")[0] for ln in r.stdout.decode("utf-8", "replace").splitlines()
                  if ln.split("\t")[-1:] == [want]]
        if len(remote) != 1 or not re.fullmatch(r"[0-9a-f]{40,64}", remote[0]):
            raise Unreadable("%s: remote has no %s" % (name, want))
        if remote[0] != local:
            raise Unreadable("%s: local %s is not remote %s (fetch needed)"
                             % (name, local[:8], remote[0][:8]))
        return time.strftime("%Y-%m-%d %H:%M:%S")


class FileReader:
    def __init__(self, root):
        self.root = Path(root)

    def read_at(self, ref, path):
        return self.read(path)

    def verify_pinned(self):
        return None

    def read(self, path):
        if not self.root.is_dir():
            raise Unreadable("root folder missing")
        why = unsafe_path(path)
        if why:
            raise Unreadable("%s: %s" % (path, why))
        f = self.root / path
        try:
            inside = f.resolve().is_relative_to(self.root.resolve())
        except (OSError, RuntimeError) as e:
            raise Unreadable("%s: %s" % (path, e))
        if not inside:
            raise Unreadable("%s: leaves the root through a symlink" % path)
        if not f.is_file():
            raise Absent(path)
        try:
            return f.read_bytes()
        except OSError as e:
            raise Unreadable(str(e))

    def listing(self):
        if not self.root.is_dir():
            raise Unreadable("root folder missing")
        # Never cached: a second call must see the disk as it is now (the observation re-reads it).
        # A .git folder is the repository's own bookkeeping, never a source: it is not walked.
        out, failed = [], []
        for cur, dirs, names in os.walk(self.root, followlinks=False, onerror=failed.append):
            if ".git" in dirs:
                dirs.remove(".git")
            here = Path(cur)
            out += [(here / n).relative_to(self.root).as_posix() for n in names if (here / n).is_file()]
        if failed:  # a folder that could not be listed is a hole in the discovery: could not check, never clean
            e = failed[0]
            raise Unreadable("could not list a folder under the root (%s)" % (e.strerror or type(e).__name__))
        return sorted(out)

    def freshness(self):
        return time.strftime("%Y-%m-%d %H:%M:%S")


class FakeReader:
    """Test double. files: path -> bytes. unreadable: whole root unreadable.
    stale: message raised by freshness() (None means fresh)."""

    def __init__(self, files=None, unreadable=False, stale=None, at=None, moved=None):
        self.files, self.unreadable, self.stale = dict(files or {}), unreadable, stale
        self.at = at  # read_ref blobs: (ref, path) -> bytes; None means "same as files"
        self.moved = moved  # message raised by verify_pinned() (None means the ref held still)
        self.fresh_calls = 0
        self.commit = None  # a stand-in for the pinned commit of a git root (tests set it)

    def pinned_commit(self):
        return self.commit

    def read_at(self, ref, path):
        if self.unreadable:
            raise Unreadable("ref not readable")
        if self.at is None:
            return self.read(path)
        if (ref, path) not in self.at:
            raise Unreadable("read_ref %s:%s not readable" % (str(ref)[:8], path))
        return self.at[(ref, path)]

    def verify_pinned(self):
        if self.moved:
            raise Unreadable(self.moved)

    def read(self, path):
        if self.unreadable:
            raise Unreadable("ref not readable")
        if path not in self.files:
            raise Absent(path)
        return self.files[path]

    def listing(self):
        if self.unreadable:
            raise Unreadable("ref not readable")
        return sorted(self.files)

    def freshness(self):
        self.fresh_calls += 1
        if self.stale:
            raise Unreadable(self.stale)
        return "2000-01-01 00:00:00"


def default_readers(m, factory=FACTORY):
    readers = {}
    for r in m["root"]:
        if r["kind"] == "git":
            readers[r["id"]] = GitReader(config.git_root_path(r, factory), r["ref"])
        else:
            readers[r["id"]] = FileReader(config.file_root_path(r["id"], factory))
    return readers


def run_check(m, readers, reads=None, reviewed=None):
    """Returns list of findings (kind, subject, detail). Kinds: changed, missing,
    unreadable, undeclared, ignored-gate-wording. 'unreadable' means could not check.
    reads (optional dict) receives root id -> time the remote tip was read and matched.
    reviewed (optional list of {root, path, sha256, reason}) are files a person read: a hit in one
    is not reported while its whole-file sha256 still matches. A blank reason is refused, a changed
    file is reported again, and an entry that no longer has a hit is reported."""
    f = list(cite_findings(m))  # every declared citation must be a usable citation of a declared source, before anything is grounded
    honoured, seen = {}, set()
    for e in reviewed or []:
        key = (e.get("root", ""), e.get("path", ""))
        if not str(e.get("reason", "")).strip():
            f.append(("reviewed-reason", "%s:%s" % key, "blank reason, entry not honoured"))
            continue
        honoured[key] = e
    declared = {}
    for s in m["source"]:
        declared.setdefault(s["root"], set()).add(s["path"])
    rd_bad = set()
    texts = {}
    pinned = {}  # source id -> bytes at read_ref, for the section model
    good = {}  # source id -> the bytes whose sha256 is the pinned one: what cites and rule texts are judged against
    for s in sorted(m["source"], key=lambda s: s["id"]):
        rd = readers[s["root"]]
        try:
            data = rd.read(s["path"])
        except Absent:
            f.append(("missing", s["id"], s["path"]))
            continue
        except Unreadable as e:
            rd_bad.add(s["root"])
            f.append(("unreadable", s["id"], str(e)))
            continue
        texts[s["id"]] = (s["root"], data.decode("utf-8", "replace"))
        if sha256_bytes(data) != s["sha256"]:
            f.append(("changed", s["id"], s["path"]))
        else:
            good[s["id"]] = data  # the bytes the model was written from
        if s.get("read_ref"):  # the commit the claims were read at must still give the recorded bytes
            try:
                old = rd.read_at(s["read_ref"], s["path"])
            except Unreadable as e:
                f.append(("unreadable", s["id"], str(e)))
                continue
            if sha256_bytes(old) != s["sha256"]:
                f.append(("read-ref-differs", s["id"], "%s at read_ref %s" % (s["path"], s["read_ref"][:8])))
            else:
                pinned[s["id"]] = old
    _check_sections(m, pinned, f)
    good.update(pinned)
    from . import pincheck
    f += pincheck.findings(m, good, m.get("grounding_pins"))  # check_core puts the pins of grounding.toml in m
    for x in m.get("ignored", []):  # a plain ignored file is matched by path only: edits
        # outside the lanes must not block a publish. Playbook inventory entries stay hash-pinned.
        if x["root"] in rd_bad:
            continue
        try:
            data = readers[x["root"]].read(x["path"])
        except Absent:
            f.append(("missing", "ignored:%s:%s" % (x["root"], x["path"]), x["path"]))
            continue
        except Unreadable as e:
            rd_bad.add(x["root"])
            f.append(("unreadable", "ignored:%s:%s" % (x["root"], x["path"]), str(e)))
            continue
        if not x.get("inventory"):  # a plain ignored file: path only
            continue
        if sha256_bytes(data) != x.get("sha256"):  # a playbook inventory entry stays hash-pinned
            f.append(("changed", "ignored:%s:%s" % (x["root"], x["path"]), x["path"]))
        else:  # the reason must still be visible on the line the model cites
            ls = data.decode("utf-8", "replace").split("\n")
            n = x.get("evidence_line")
            if not isinstance(n, int) or not 1 <= n <= len(ls) or str(x.get("evidence_text")) not in ls[n - 1]:
                f.append(("bad-evidence", "ignored:%s:%s" % (x["root"], x["path"]),
                          "line %s does not show %r" % (n, x.get("evidence_text"))))
    for r in m["root"]:
        if r["kind"] != "git" or r["id"] in rd_bad:
            continue
        try:
            when = readers[r["id"]].freshness()
        except Unreadable as e:
            f.append(("unreadable", r["id"], str(e)))
            continue
        if reads is not None:
            reads[r["id"]] = when
    ignored = {}
    for d in m["discover"]:
        for root in discover_roots(d, m):
            ignored.setdefault(root, set()).update(d.get("ignore", []))
    for x in m.get("ignored", []):  # one file, one reason, read by a person
        ignored.setdefault(x["root"], set()).add(x["path"])
    known = {}
    for x in m.get("known", []):  # known on a date, NOT read: only silences "undeclared"
        known.setdefault(x["root"], set()).add(x["path"])
        ignored.setdefault(x["root"], set()).add(x["path"])
    for d in m["discover"]:
        for root in discover_roots(d, m):
            _discover_root(d, root, readers[root], declared.get(root, set()), ignored[root],
                           honoured, seen, rd_bad, f)
    _check_baseline(m, readers, known, declared, rd_bad, texts, f)
    scanned = {root for d in m["discover"] if d.get("scan_ignored") for root in discover_roots(d, m)}
    for key, e in honoured.items():
        if key not in seen and key[0] in scanned and key[0] not in rd_bad:
            f.append(("reviewed-orphan", "%s:%s" % key, "no gate wording found now, remove the entry"))
        elif key[0] not in scanned:
            f.append(("reviewed-orphan", "%s:%s" % key, "root is not scanned, remove the entry"))
    for r in m["root"]:  # last: did any ref move while we read?
        if r["kind"] == "git" and r["id"] not in rd_bad:
            try:
                readers[r["id"]].verify_pinned()
            except Unreadable as e:
                f.append(("unreadable", r["id"], str(e)))
    # Two [[discover]] entries over the same root and globs each report the same new file; the
    # finding is one fact. Only identical (kind, subject, detail) triples are merged.
    return sorted(set(f))


_FENCE = re.compile(r"^ {0,3}(`{3,}|~{3,})")


def section_headings(text):
    """[(line number, heading)] of every '## ' heading outside a code fence."""
    out, fence = [], None
    for i, line in enumerate(text.splitlines(), 1):
        m = _FENCE.match(line)
        if m:
            ch = m.group(1)[0]
            fence = ch if fence is None else (None if fence == ch else fence)
            continue
        if fence is None and line.startswith("## "):
            out.append((i, line[3:].strip()))
    return out


_DIVIDER = re.compile(r"^[\s|:-]*$")


def unaccounted_lines(m, d, text):
    """[(line number, text)] of lines in the bound sections of document model d that no cite of a bound id covers.
    Blank lines, '## ' headings, code-fence lines and table divider lines need no accounting. One implementation: check and tests use it."""
    from .validate import _cites_of
    from .model import by_id
    items = {}
    for k in ("stage", "gate", "rule"):
        items.update(by_id(m.get(k, [])))
    sid = {s["path"]: s["id"] for s in m["source"] if s.get("root") == "playbook"}.get(d.get("path"))
    lines = text.splitlines()
    heads = {n for n, _ in section_headings(text)}
    secs = d.get("sections", [])
    out, fence = [], None
    inside = {}
    for i, x in enumerate(secs):
        last = (secs[i + 1]["line"] - 1) if i + 1 < len(secs) else len(lines)
        if x.get("disp") != "bound":
            continue
        covered = [c for b in x.get("ids", []) if b in items for c in _cites_of(items[b], sid)]
        for n in range(x["line"] + 1, last + 1):
            inside[n] = covered
    for n, line in enumerate(lines, 1):
        fm = _FENCE.match(line)
        is_fence = bool(fm)
        if fm:
            ch = fm.group(1)[0]
            fence = ch if fence is None else (None if fence == ch else fence)
        if n not in inside or n in heads or is_fence or not line.strip() or (fence is None and _DIVIDER.match(line) and "-" in line):
            continue
        if not any(a <= n <= b for a, b in inside[n]):
            out.append((n, line))
    return out


def _check_inventory(m, f):
    """The inventory is checked here too, not only in validate: a deleted section record must not give a clean report."""
    docs = {d.get("path") for d in m.get("playbook_doc", [])}
    src = {s["id"]: s for s in m["source"]}
    traced = {x["path"]: x for x in m.get("playbook_file", []) if x.get("disposition") == "traced"}
    for p in sorted(set(traced) - docs):
        f.append(("inventory", p, "traced playbook file has no section record"))
    for p in sorted(docs - set(traced)):
        f.append(("inventory", p, "section record for a file that is not traced"))
    for p, x in sorted(traced.items()):
        if x.get("source") not in src:
            f.append(("inventory", p, "traced playbook file names source %r, which has no [[source]]" % x.get("source")))


def _check_sections(m, pinned, f):
    """The section model must match the headings and line count of the pinned text, byte for byte."""
    by_path = {s["path"]: s["id"] for s in m["source"] if s.get("root") == "playbook"}
    _check_inventory(m, f)
    for d in m.get("playbook_doc", []):
        sid = by_path.get(d.get("path"))
        if sid is None:
            continue
        if sid not in pinned:
            if any(x[1] == sid for x in f):
                continue  # already reported for this source (missing, unreadable, read-ref-differs)
            f.append(("unreadable", "sections:%s" % d["path"], "pinned text not read, sections not checked"))
            continue
        text = pinned[sid].decode("utf-8", "replace")
        heads = section_headings(text)
        want = sorted({1} | {n for n, _ in heads})
        got = [x.get("line") for x in d.get("sections", [])]
        n = len(text.splitlines())
        if got != want:
            f.append(("section-drift", d["path"], "model lines %s, pinned headings at %s" % (got, want)))
            continue
        if d.get("lines") != n:
            f.append(("section-drift", d["path"], "model says %s lines, pinned text has %s" % (d.get("lines"), n)))
            continue
        hd = dict(heads)
        for x in d["sections"]:
            if x.get("heading", "") != hd.get(x["line"], ""):
                f.append(("section-drift", d["path"], "line %s: model heading %r, pinned %r" % (x["line"], x.get("heading"), hd.get(x["line"], ""))))
        for n, line in unaccounted_lines(m, d, text):
            f.append(("unaccounted", d["path"], "line %d: %s" % (n, line.strip()[:60])))


# What may stand directly before a script name and still be a call of that file: a path prefix made of
# ./ or ../ or a shell variable or command substitution (./x.sh, $ROOT/x.sh, "$DIR/x.sh", ${X}/x.sh,
# $(dirname "$0")/x.sh). A directory name or a longer file name in front is a different file.
_PREFIX = r"(?:\.{1,2}/|\$[A-Za-z_]\w*/|\$\{[^}\s]+\}/|\$\([^()\n]*\)/)+"


def _name_rx(name):
    n = re.escape(name)
    return re.compile(r"(?<![\w./-])" + n + r"(?![\w-])|(?<![\w./$})-])" + _PREFIX + n + r"(?![\w-])")


def _invoked_by(root, path, texts):
    """Ids of modelled sources whose text names the baselined file: its full path anywhere, or its
    file name (boundary-matched) in a source of the same root. A call through ./, ../ or a shell
    variable prefix counts; a longer name or another directory in front does not."""
    full = _name_rx(path)
    short = _name_rx(path.rsplit("/", 1)[-1])
    return sorted(sid for sid, (r, t) in texts.items()
                  if full.search(t) or (r == root and short.search(t)))


def _check_baseline(m, readers, known, declared, rd_bad, texts, f):
    for root, paths in sorted(known.items()):
        if root in rd_bad or root not in readers:
            continue
        try:
            names = set(readers[root].listing())
        except Unreadable as e:
            f.append(("unreadable", "baseline:" + root, str(e)))
            continue
        for p in sorted(paths):
            if p in declared.get(root, set()):
                f.append(("baseline-declared", "%s:%s" % (root, p), "is a modelled source, remove it from the baseline"))
            if p not in names:
                f.append(("baseline-gone", "%s:%s" % (root, p), "known on the baseline date, no longer there"))
                continue
            by = _invoked_by(root, p, texts)
            if by:
                f.append(("baseline-invoked", "%s:%s" % (root, p),
                          "named by modelled source %s: read it and model it" % ", ".join(by)))


def baseline_counts(m):
    out = {}
    for x in m.get("known", []):
        out[x["root"]] = out.get(x["root"], 0) + 1
    return dict(sorted(out.items()))


BASELINE_LIMIT = ("Baselined files were known on the baseline date and were NOT read. They never count as "
                  "covered. A new file still flags. A change inside a baselined file is not tracked.")


def discover_roots(d, m):
    """Root ids a [[discover]] entry covers: `root`, `roots`, or `git_roots = true` (every git root)."""
    out = []
    if d.get("root"):
        out.append(d["root"])
    out += list(d.get("roots", []))
    if d.get("git_roots"):
        out += [r["id"] for r in m["root"] if r["kind"] == "git"]
    return sorted(set(out))


def _qualifies(d, name, read):
    """With no name_words and no content_patterns every glob match counts. With either, a file
    counts when its path has a word, or its content matches a pattern (honest noise: a hit is
    a prompt to look, not a decision)."""
    words, pats = d.get("name_words", []), d.get("content_patterns", [])
    if not words and not pats:
        return True
    if any(re.search(w, name, re.I) for w in words):
        return True
    if not pats:
        return False
    raw = read(name)
    if raw is None:  # `read` has already recorded why: could not check, never "not a gate"
        return False
    text = raw.decode("utf-8", "replace")
    return any(re.search(p, text, re.I | re.M) for p in pats)


def _discover_root(d, root, rd, declared, ignored, honoured, seen, rd_bad, f):
    if root in rd_bad:
        return
    try:
        names = rd.listing()
    except Unreadable as e:
        f.append(("unreadable", "discover:" + root, str(e)))
        return
    failed = []

    def read(n):
        try:
            return rd.read(n)
        except Absent:
            failed.append("%s is listed but gone when read" % n)
            return None
        except Unreadable as e:
            failed.append(str(e))
            return None

    for n in names:
        if any(glob_match(n, g) for g in d["globs"]) and n not in ignored and n not in declared \
                and not any(glob_match(n, g) for g in d.get("exclude_globs", [])) \
                and _qualifies(d, n, read):
            f.append(("undeclared", root, n))
    for msg in sorted(set(failed)):
        f.append(("unreadable", "discover:" + root, msg))
    if not d.get("scan_ignored"):
        return
    for n in names:
        if n not in d.get("ignore", []) or not any(glob_match(n, g) for g in d["globs"]):
            continue
        try:
            raw = rd.read(n)
            text = raw.decode("utf-8", "replace")
        except Absent:
            continue
        except Unreadable as e:
            f.append(("unreadable", "discover:" + root, str(e)))
            continue
        hits = gate_hits(text)
        if not hits:
            continue
        key = (root, n)
        e = honoured.get(key)
        if e is not None:
            seen.add(key)
            if e.get("sha256") == sha256_bytes(raw):
                continue
            f.append(("ignored-gate-wording", root + ":" + n,
                      ", ".join(hits) + " (changed since review)"))
            continue
        f.append(("ignored-gate-wording", root + ":" + n, ", ".join(hits)))


def exit_code(findings):
    if any(k == "unreadable" for k, _, _ in findings):
        return COULD_NOT
    return DRIFT if findings else CLEAN


def report_md(findings, code, baseline=None, reads=None):
    head = {0: "clean", 1: "drift", 2: "COULD NOT CHECK (this is not clean)"}[code]
    lines = ["# Factory source check", "", "Result: " + head, ""]
    for k, s, d in findings:
        lines.append("- %s: %s (%s)" % (k, s, d))
    if not findings:
        lines.append("Nothing differs from the recorded hashes.")
    if baseline:
        lines += ["", "Baseline (known, NOT read, never covered): %d files. %s" % (sum(baseline.values()), BASELINE_LIMIT)]
        lines += ["- %s: %d" % kv for kv in baseline.items()]
    if reads:
        lines += ["", "Remote tips observed at (a point in time, the remote may have moved since):"]
        lines += ["- %s: %s" % kv for kv in sorted(reads.items())]
    return "\n".join(lines) + "\n"


class Observer:
    """Stands between the check and one raw reader and records what the check relied on: the sha256
    of every file it read (None for a file that was absent) and the first file listing it saw. The
    listing is handed back unchanged for the rest of the run, so one check works from one view.
    With `capture` (a file root, which has no commit to pin) the bytes of the first read of each
    file are kept and every later read returns them: the check is evaluated from that capture, and
    Observation.again compares the disk as it is now with it. A git root is read at its pinned commit
    and needs no capture."""

    def __init__(self, raw, capture=False):
        self.raw, self.capture = raw, capture
        self.reads = {}
        self.captured = {}  # path -> bytes, or None for a file that was absent
        self.torn = []
        self.first_listing = None

    def _note(self, path, digest):
        if self.reads.get(path, digest) != digest and path not in self.torn:
            self.torn.append(path)  # the same file gave two answers inside one run
        self.reads.setdefault(path, digest)

    def read(self, path):
        if self.capture and path in self.captured:
            if self.captured[path] is None:
                raise Absent(path)
            return self.captured[path]
        try:
            data = self.raw.read(path)
        except Absent:
            self._note(path, None)
            if self.capture:
                self.captured[path] = None
            raise
        self._note(path, sha256_bytes(data))
        if self.capture:
            self.captured[path] = data
        return data

    def listing(self):
        if self.first_listing is None:
            self.first_listing = list(self.raw.listing())
        return list(self.first_listing)

    def read_at(self, ref, path):
        return self.raw.read_at(ref, path)

    def freshness(self):
        return self.raw.freshness()

    def verify_pinned(self):
        return self.raw.verify_pinned()


class Observation:
    """What one check relied on, for every root. `again` looks at the same things now and returns the
    reasons they are not the same (an empty list means unchanged). A git root is the commit its
    ref was pinned to: its ref must still name it and, when `fresh`, still equal the remote tip
    (one read-only ls-remote). A file root is the bytes of every file the check read (kept as a
    capture, so the check was evaluated from them) plus the listing the check itself asked for,
    compared only inside the real discovery domains (the globs of the [[discover]] entries and the
    baseline paths): files nothing declared or read, and folders like .git, never count.
    The remote observation is a point in time: `remote` holds the time it was last made.
    `certified` is the exact input set a release may claim: it is what was captured, never the disk
    as it is later."""

    def __init__(self, m, readers):
        self.kinds = {r["id"]: r["kind"] for r in m["root"]}
        self.observers = {rid: Observer(rd, capture=self.kinds.get(rid) == "file")
                          for rid, rd in readers.items()}
        self.remote = {}
        self.domains, self.known = {}, {}
        for d in m.get("discover", []):
            for rid in discover_roots(d, m):
                self.domains.setdefault(rid, []).extend(d.get("globs", []))
        for k in m.get("known", []):
            self.known.setdefault(k["root"], set()).add(k["path"])

    def readers(self):
        return self.observers

    def _in_domain(self, rid, names):
        pats, known = self.domains.get(rid, []), self.known.get(rid, set())
        return [n for n in names if n in known or any(glob_match(n, g) for g in pats)]

    def again(self, fresh=False):
        out = []
        for rid, ob in sorted(self.observers.items()):
            for p in ob.torn:
                out.append("%s: %s gave two different answers during the check" % (rid, p))
            try:
                ob.raw.verify_pinned()
            except Unreadable as e:
                out.append("%s: %s" % (rid, e))
            if self.kinds.get(rid) == "git":
                if fresh:
                    try:
                        self.remote[rid] = ob.raw.freshness()
                    except Unreadable as e:
                        out.append("%s: %s" % (rid, e))
                continue
            out += self._file_root_again(rid, ob)
        return out

    def refs_unmoved(self):
        """Local only, no network: every git root's ref still names the commit that was read."""
        out = []
        for rid, ob in sorted(self.observers.items()):
            if self.kinds.get(rid) != "git":
                continue
            try:
                ob.raw.verify_pinned()
            except Unreadable as e:
                out.append("%s: %s" % (rid, e))
        return out

    def certified(self):
        """The inputs this check was evaluated from, as plain data: per git root the ref, the commit
        and the time the remote tip was last observed; per file root the sha256 of every file read
        ("absent" for one that was not there) and the digest of the listing the check saw."""
        out = {}
        for rid, ob in sorted(self.observers.items()):
            if self.kinds.get(rid) == "git":
                commit = ob.raw.pinned_commit() if hasattr(ob.raw, "pinned_commit") else None
                if commit is not None:
                    out[rid] = {"kind": "git", "ref": getattr(ob.raw, "ref", None), "commit": commit,
                                "remote_observed_at": self.remote.get(rid)}
                continue
            if not ob.reads and ob.first_listing is None:
                continue  # the check never looked at this root
            names = None if ob.first_listing is None else self._in_domain(rid, ob.first_listing)
            out[rid] = {"kind": "file",
                        "files": {p: (d or "absent") for p, d in sorted(ob.reads.items())},
                        "listing_sha256": None if names is None else sha256_bytes("\n".join(names).encode())}
        return out

    def _file_root_again(self, rid, ob):
        if ob.first_listing is None and not ob.reads:
            return []  # the check never looked at this root
        out = []
        if ob.first_listing is not None:
            try:
                now = self._in_domain(rid, ob.raw.listing())
            except Unreadable as e:
                return ["%s: %s" % (rid, e)]
            was = self._in_domain(rid, ob.first_listing)
            if now != was:
                out.append("%s: the file list changed during the run (added %s, removed %s)"
                           % (rid, sorted(set(now) - set(was))[:3], sorted(set(was) - set(now))[:3]))
        for path, want in sorted(ob.reads.items()):
            try:
                have = sha256_bytes(ob.raw.read(path))
            except Absent:
                have = None
            except Unreadable as e:
                out.append("%s: %s could not be re-read: %s" % (rid, path, e))
                continue
            if have != want:
                out.append("%s: %s changed during the run" % (rid, path))
        return out


class Result:
    """The outcome of one check: exit code, findings, the revision, the remote read times, the
    baseline counts and the Observation (None when a stand-in produced it)."""

    def __init__(self, code, findings, rev=None, reads=None, baseline=None, obs=None):
        self.code, self.findings, self.rev = code, findings, rev
        self.reads, self.baseline, self.obs = dict(reads or {}), dict(baseline or {}), obs


def check_core(factory=FACTORY, readers=None, on_rev=None):
    """One check, nothing written. The model, the revision and the reviewed list come from ONE
    snapshot of the inputs. The readers are wrapped in an Observation and, last of all, every root
    is observed again: a ref, a file list or a file the check read that moved makes the result
    "could not check" (exit 2). The live inputs are compared once more before returning. Returns a
    Result. Raises when the check cannot complete (malformed model, inputs changed)."""
    import tempfile
    import tomllib
    from .common import inputs_id, revision, take_snapshot
    factory = Path(factory)
    before = inputs_id(factory)
    with tempfile.TemporaryDirectory() as td:
        snap = take_snapshot(factory, Path(td) / "snap")
        if inputs_id(snap) != before:
            raise RuntimeError("inputs changed while they were being copied; run the check again")
        m = load(snap / "model")
        rev = revision(snap / "model", snap)
        reviewed = []
        gp = snap / "grounding.toml"
        pins = tomllib.loads(gp.read_text(encoding="utf-8")).get("pinned", []) if gp.exists() else []
    if on_rev:
        on_rev(rev)
    obs = Observation(m, readers or default_readers(m, factory))
    reads = {}
    m["grounding_pins"] = pins
    findings = run_check(m, obs.readers(), reads, reviewed)
    findings = sorted(set(findings) | {("unreadable", "observation", why) for why in obs.again(fresh=False)})
    if inputs_id(factory) != before:
        raise RuntimeError("inputs changed while the check was running; run the check again")
    return Result(exit_code(findings), findings, rev, reads, baseline_counts(m), obs)


def run(factory=FACTORY, readers=None):
    """Run the check and record the outcome (reports/latest-check.{json,md}, atomically). It takes the
    same non-blocking lock as publish: when another check or publish holds it, Busy is raised and
    nothing is written (the holder records its own result). Every attempt
    leaves a terminal result: an attempt marker is written first and removed only after the result is
    recorded, so a check that fails, raises or is killed never leaves an older clean report as the
    latest word. Returns (code, findings). Raises when the check cannot complete; main turns that into
    exit 2."""
    from .attempt import Attempt, invalidate
    from .lock import Lock, LockError
    lk = Lock(factory)
    try:
        lock = lk.__enter__()  # raises Busy (nothing written) or LockError
    except LockError as e:
        invalidate(factory, str(e))  # an earlier clean report must not stay the latest word
        raise
    try:
        att = Attempt(factory, "check", lock)
        try:
            res = check_core(factory, readers, on_rev=att.set_rev)
            att.set_rev(res.rev)
            att.record(res.code, res.findings, res.reads, res.baseline,
                       inputs=res.obs.certified() if res.obs else None,
                       proved_at=time.strftime("%Y-%m-%d %H:%M:%S") if res.obs else None)
        except BaseException as e:
            att.fail("%s: %s" % (type(e).__name__, e))
            raise
        att.close()
    finally:
        lk.__exit__()
    return res.code, res.findings


def main(argv, factory=FACTORY, readers=None):
    """Exit 0 clean, 1 drift only, 2 anything that kept the check from completing."""
    from .lock import Busy
    try:
        code, findings = run(factory, readers)
    except Busy as e:  # nothing written: the running attempt records its own result
        print("check could not run: %s (this is not clean)" % e, file=sys.stderr)
        return COULD_NOT
    except Exception as e:  # malformed model, unwritable report, anything unexpected
        print("check could not complete: %s: %s (this is not clean)" % (type(e).__name__, e),
              file=sys.stderr)
        return COULD_NOT
    print(report_md(findings, code), end="")
    return code
