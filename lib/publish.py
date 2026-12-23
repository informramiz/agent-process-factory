"""Rebuild in a clean temp folder, compare with out/, and write releases/<rev>/."""
import hashlib
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path

from .build import make_tree, write_tree
from .treescan import scan_tree
from .lock import Busy, Lock, LockError
from . import config
from .model import load as load_model
from .common import FACTORY, src_root, write_atomic, take_snapshot, suite_id, inputs_id as _inputs_id  # noqa: F401


def _bytes(v):
    return v.encode("utf-8") if isinstance(v, str) else v


def scan_dir(root):
    """Walk root without following links (lib/treescan.py, shared with the loader). Returns (files, problems):
    files maps path -> exact bytes; problems lists symlinks, special files, folders that hold no file and
    every folder or file that could not be listed, stat-ed or read."""
    return scan_tree(root)


def read_tree(root):
    """Path -> exact bytes (no newline translation). Links and empty folders are not hidden:
    use scan_dir or compare_dir to see them."""
    return scan_dir(root)[0]


def diff_trees(want, have):
    """Returns list of 'missing x' / 'changed x' / 'extra x'. Values compare as exact bytes."""
    out = []
    for k in sorted(want):
        if k not in have:
            out.append("missing " + k)
        elif _bytes(want[k]) != _bytes(have[k]):
            out.append("changed " + k)
    out += ["extra " + k for k in sorted(set(have) - set(want))]
    return out


def compare_dir(want, root):
    """Exact comparison of a folder with the wanted tree: bytes (CRLF counts), the exact set of
    files, and no symlinks, special files or empty folders. Returns a list of differences."""
    if Path(root).is_symlink():
        return ["symlink " + Path(root).name]
    have, problems = scan_dir(root)
    return problems + diff_trees(want, have)


def binding(revision, seq, manifest_bytes, inputs=None, suite=None):
    """Ties the revision, the sequence number, the manifest bytes and (when the release records
    them) the certified inputs together, so a RELEASE.json cannot be edited, stripped of its inputs
    or moved to another directory unnoticed. A release made before inputs were recorded has none and
    keeps the older binding."""
    h = hashlib.sha256()
    h.update(("%s\0%d\0" % (revision, seq)).encode() + hashlib.sha256(manifest_bytes).digest())
    if inputs is not None:
        h.update(b"\0inputs\0" + json.dumps(inputs, sort_keys=True, separators=(",", ":")).encode())
    if suite is not None:  # the test suite the release was tested with (releases made before it was recorded have none)
        h.update(b"\0suite\0" + suite.encode())
    return h.hexdigest()


def release_json(revision, seq, manifest_bytes, inputs=None, suite=None):
    """RELEASE.json. `inputs` is the exact input set the check certified (see Observation.certified):
    per git root the commit, per file root the sha256 of every file read, and the time the remote
    tip was observed. It claims those inputs and nothing after the last look."""
    doc = {"revision": revision, "seq": seq, "binding": binding(revision, seq, manifest_bytes, inputs, suite)}
    if inputs is not None:
        doc["inputs"] = inputs
    if suite is not None:
        doc["suite"] = suite
    return json.dumps(doc, indent=2, sort_keys=True) + "\n"


def release_root_problem(rdir):
    """Why the releases folder may not be used ('' when it may): a symlinked root is refused before anything is
    scanned, cleaned up or written through it."""
    rdir = Path(rdir)
    if rdir.is_symlink():
        return "the releases folder %s is a symlink" % rdir.name
    try:
        if rdir.is_dir():
            next(rdir.iterdir(), None)
            if not os.access(rdir, os.R_OK | os.X_OK):  # lists but cannot be entered, or the reverse
                return "the releases folder %s cannot be read (no read or search permission)" % rdir.name
    except OSError as e:
        return "the releases folder %s cannot be read (%s)" % (rdir.name, e.strerror or e)
    return ""


def scan(rdir):
    """Returns (valid, failed). valid: sorted (seq, name, dir). failed: (name, reason) for
    every release folder that is not a usable candidate (so load can say so)."""
    valid, failed = [], []
    rdir = Path(rdir)
    if not rdir.is_dir():
        return valid, failed
    for d in sorted(rdir.iterdir()):
        if d.name.startswith("."):
            continue  # staging folders and temp files are never candidates
        if not d.is_dir() and not d.is_symlink():
            continue  # loose files (CURRENT) are not candidates
        f = d / "RELEASE.json"
        try:
            if d.is_symlink():
                raise ValueError("release folder is a symlink")
            info = json.loads(f.read_text(encoding="utf-8"))
            if not isinstance(info, dict):
                raise ValueError("RELEASE.json is not an object")
            seq = info.get("seq")
            if type(seq) is not int or seq < 1:
                raise ValueError("seq is not a positive integer")
            if info.get("revision") != d.name:
                raise ValueError("revision differs from folder name")
        except (OSError, ValueError) as e:
            failed.append((d.name, "RELEASE.json unusable: %s" % e))
            continue
        valid.append((seq, d.name, d))
    return sorted(valid), failed


def releases(rdir):
    return scan(rdir)[0]


def read_current_info(rdir):
    """(revision, history) from CURRENT, or (None, []) when absent. history lists every revision
    that was ever current, newest first; only those may be served. Raises ValueError if unusable."""
    f = Path(rdir) / "CURRENT"
    if not f.exists() and not f.is_symlink():
        return None, []
    if f.is_symlink():
        raise ValueError("CURRENT is a symlink")
    info = json.loads(f.read_text(encoding="utf-8"))
    rev = info.get("revision") if isinstance(info, dict) else None
    if not isinstance(rev, str) or not rev:
        raise ValueError("CURRENT has no revision string")
    hist = info.get("history", [rev])
    if not isinstance(hist, list) or not all(isinstance(h, str) and h for h in hist):
        raise ValueError("CURRENT history is not a list of revisions")
    return rev, [rev] + [h for h in hist if h != rev]


def read_current(rdir):
    """The CURRENT pointer's revision, or None when absent. Raises ValueError if unusable."""
    return read_current_info(rdir)[0]


def _fsync_dir(path):
    try:
        fd = os.open(str(path), os.O_RDONLY)
    except OSError:
        return
    try:
        os.fsync(fd)
    except OSError:
        pass
    finally:
        os.close(fd)


def set_current(rdir, rev):
    """Atomic replace of the CURRENT pointer. It names the revision and keeps the list of every
    revision that was ever current, so one write decides what the loader may serve."""
    rdir = Path(rdir)
    try:
        _, hist = read_current_info(rdir)
    except (OSError, ValueError):
        hist = []
    body = json.dumps({"revision": rev, "history": [rev] + [h for h in hist if h != rev]},
                      sort_keys=True) + "\n"
    write_atomic(rdir / "CURRENT", body, prefix=".CURRENT.")
    _fsync_dir(rdir)


def _write_certificate(target, rev, inputs, suite=None):
    """Replace RELEASE.json of an existing release (atomic) with one that carries the certificate of
    the check that just gated this activation. The release content (manifest and files) is untouched;
    the seq is kept."""
    old = json.loads((target / "RELEASE.json").read_text(encoding="utf-8"))
    if old.get("inputs") is not None:
        raise ValueError("release %s already has a certificate; it is never overwritten" % rev)
    man = (target / "manifest.json").read_bytes()
    write_atomic(target / "RELEASE.json", release_json(rev, old["seq"], man, inputs, suite))


def _repoint_existing(rdir, rev, target, prove=lambda: [], certificate=None, suite=None):
    """The release already exists and matches the rebuild. Verify its content the way the loader does, then make
    CURRENT name it (atomic) if it is missing, unusable or names another revision. An existing certificate is
    never overwritten: it is the record of the activation that made the release. Only an older release that has
    none is given the certificate of this activation (once). prove() is the freshness proof: it runs immediately
    before CURRENT would move, and also when CURRENT is already right (the release is then re-proven, never
    trusted on an earlier look). `certificate()` returns the certified inputs of the check that gated this
    activation; the release is verified in full (certificate and suite included) once more right before CURRENT
    moves."""
    from .loader import verify
    ok, why, _ = verify(target, require_certificate=False)
    if not ok:
        return 1, ["refused: existing release %s is not valid (%s); CURRENT left as is" % (rev, why)]
    try:
        cur = read_current(rdir)
        state = "absent" if cur is None else ("already %s" % rev if cur == rev else "named %s" % cur)
    except (OSError, ValueError) as e:
        cur, state = "?", "unusable (%s)" % e
    bad = prove()  # the same last look in every case, including "nothing to move"
    if bad:
        return 1, bad
    has_certificate = json.loads((target / "RELEASE.json").read_text(encoding="utf-8")).get("inputs") is not None
    if not has_certificate:  # an older release: it gets the certificate of this activation, once
        inputs = certificate() if certificate else None
        if inputs is not None:
            _write_certificate(target, rev, inputs, suite)
    ok, why, _ = verify(target)  # last verification, certificate included, right before CURRENT moves
    if not ok:
        return 1, ["refused: existing release %s is not serveable (%s); its certificate is kept as it is and "
                   "CURRENT left as is" % (rev, why)]
    if state == "already " + rev:
        return 0, ["already published: %s; CURRENT already points at it, unchanged" % rev]
    set_current(rdir, rev)
    return 0, ["already published: %s; CURRENT was %s, now points at %s" % (rev, state, rev)]


_Lock = Lock


def _only_moved_refs(res):
    """True when the check could not check only because a remote ref moved while it ran."""
    fs = list(res.findings)
    return res.code == 2 and bool(fs) and all(
        k == "unreadable" and "moved during the check" in str(d) for k, _, d in fs)


def check_gate(factory, checker=None, env=None):
    """Run the source check. Returns (bad, result): bad is [] when clean, else the reasons publish
    must refuse; result is the check's Result (None when it raised). There is no way to skip it.
    `checker(factory)` may return a Result, or a (code, findings) pair as a stand-in does; a stand-in
    has no observation, so nothing is proven afterwards. env is applied to this process for the call
    (paths of the real checkout, since the factory given may be a snapshot)."""
    from .check import Result, check_core
    checker = checker or check_core
    saved = {k: os.environ.get(k) for k in (env or {})}
    try:
        for k, v in (env or {}).items():  # a value of None means: not set for this call
            if v is None:
                os.environ.pop(k, None)
            else:
                os.environ[k] = v
        res = checker(factory)
        if not isinstance(res, Result):
            res = Result(res[0], list(res[1]))
        if _only_moved_refs(res):  # a repo pushed during the check: run it once more
            res = checker(factory)
            if not isinstance(res, Result):
                res = Result(res[0], list(res[1]))
    except Exception as e:  # a check that cannot run is "could not check", never clean
        return ["refused: check could not run (%s); this is not clean" % e], None
    finally:
        for k, v in saved.items():
            if v is None:
                os.environ.pop(k, None)
            else:
                os.environ[k] = v
    code, findings = res.code, res.findings
    if code == 0:
        return [], res
    if code == 1:
        head = "refused: check found drift (exit 1)"
    elif code == 2:
        head = "refused: check could not check (exit 2); this is not clean"
    else:
        head = "refused: check returned unknown exit %r; this is not clean" % (code,)
    return [head] + ["  %s: %s (%s)" % tuple(f) for f in findings], res


def _live_state(factory):
    """What the inputs are right now: the revision (model + engine bytes) and the exact out/ tree."""
    out = factory / "out"
    if out.is_symlink():
        files, problems = {}, ["symlink out"]
    else:
        files, problems = scan_dir(out) if out.is_dir() else ({}, ["no out/"])
    return _inputs_id(factory), files, problems, suite_id(factory), config.freeze(factory).fingerprint()


def _fingerprint(root):
    """One digest of every file under root except out/ (path and exact bytes)."""
    files, _ = scan_dir(root)
    h = hashlib.sha256()
    for k in sorted(files):
        if k.startswith("out/"):
            continue
        h.update(k.encode() + b"\0" + hashlib.sha256(files[k]).digest())
    return h.hexdigest()


def _stale_leftovers(rdir):
    for p in Path(rdir).iterdir():
        if p.name.startswith(".stage-") and p.is_dir() and not p.is_symlink():
            shutil.rmtree(p, ignore_errors=True)
        elif p.name.startswith(".CURRENT.") and p.name.endswith(".tmp"):
            try:
                p.unlink()
            except OSError:
                pass


class _Run:
    """What publish learns on the way, for the terminal record: the revision and the check result."""

    def __init__(self):
        self.rev = None
        self.result = None
        self.fresh = {}
        self.inputs = None  # the certified inputs at the last successful proof
        self.proved_at = None


TEST_CMD = [sys.executable, "-m", "lib.testrun"]
TEST_TIMEOUT = 2700  # seconds


def publish(factory=FACTORY, run_tests=True, tmp_parent=None, checker=None, test_cmd=None):
    """(run_tests, tmp_parent, checker and test_cmd are for the unit tests only: main never passes
    them, so the command line cannot skip the tests or the check.)
    One transaction under a lock: snapshot the inputs once, then build, check, hash and release
    that same snapshot. Order: build, tests (snapshot only), then the source check, then the proofs.
    The check's own observation (the commits it read, the listing and the
    bytes of every file root file it read) is observed again right after the check and again immediately
    before CURRENT moves, together with the live inputs and out/. Every attempt, successful or not,
    ends in a terminal record under reports/ (see lib/attempt.py). `checker` and `test_cmd` exist
    so tests can stand in for the network and inject movement; a stand-in check has no
    observation, so nothing is proven afterwards. The real command passes neither."""
    from .attempt import Attempt
    factory = Path(factory)
    rdir = factory / "releases"
    try:
        lock = Lock(factory).__enter__()
    except Busy:
        return 1, ["refused: another check or publish is running"]
    except LockError as e:
        from .attempt import invalidate
        invalidate(factory, "cannot take the publish lock: %s" % e)
        return 1, ["refused: cannot take the publish lock: %s" % e]
    try:
        try:
            att = Attempt(factory, "publish", lock)
        except OSError as e:
            return 1, ["refused: cannot record this attempt under reports/ (%s)" % e]
        st = _Run()
        try:
            why = release_root_problem(rdir)
            if why:  # before any scan, cleanup or write through it
                return _finish(att, st, 1, ["refused: " + why])
            if rdir.is_dir():
                _stale_leftovers(rdir)
            code, msgs = _publish_locked(factory, rdir, run_tests, tmp_parent, checker, test_cmd, st, att)
        except BaseException as e:
            att.fail("publish raised %s: %s" % (type(e).__name__, e))
            raise
        return _finish(att, st, code, msgs)
    finally:
        lock.__exit__()


def _finish(att, st, code, msgs):
    """Record the terminal result for this attempt, then clear the marker. A clean report is
    written only for a publish that succeeded."""
    att.set_rev(st.rev)
    try:
        if code == 0:
            res = st.result
            reads = dict(res.reads) if res else {}
            reads.update(st.fresh)
            att.record(0, res.findings if res else [], reads, res.baseline if res else {},
                       inputs=st.inputs, proved_at=st.proved_at)
        elif st.result is not None and msgs and msgs[0].startswith("refused: check found drift"):
            att.record(st.result.code, st.result.findings, st.result.reads, st.result.baseline)
        else:
            att.record(2, [("unreadable", "publish", " | ".join(m.strip() for m in msgs[:6]))])
    except OSError as e:
        note = "the terminal report could not be written (%s); the attempt marker stays and the page reads not clean" % e
        return 1, (msgs + [note]) if code else (["published, but " + note] + msgs)
    att.close()
    return code, msgs


def _prove(factory, obs, live, st, fresh):
    """Look again at everything the release depends on. Order: what the check relied on (and,
    when `fresh`, the remote tips), then the live factory inputs and out/, then the local refs
    last, so the last thing looked at before CURRENT moves is the thing most likely to move."""
    bad = []
    if obs is not None:
        bad += obs.again(fresh=fresh)
        st.fresh.update(obs.remote)
    now = _live_state(factory)
    if now[0] != live[0] or now[1] != live[1] or now[2] != live[2]:
        bad.append("inputs or out/ changed while publish was running")
    if now[3] != live[3]:
        bad.append("the test suite changed while publish was running")
    if now[4] != live[4]:
        bad.append("the configuration or a root override changed while publish was running")
    if obs is not None:
        bad += obs.refs_unmoved()
    if bad:
        return ["refused: a source moved or could not be proven current before CURRENT moved"] + \
            ["  " + b for b in bad]
    if obs is not None:
        st.inputs, st.proved_at = obs.certified(), time.strftime("%Y-%m-%d %H:%M:%S")
    return []


def _publish_locked(factory, rdir, run_tests, tmp_parent, checker, test_cmd, st, att):
    from .common import revision
    with tempfile.TemporaryDirectory(dir=tmp_parent) as td:
        td = Path(td)
        frozen = config.freeze(factory)  # settings, config folder and root overrides, once; every phase below uses this view
        snap = take_snapshot(factory, td / "snap", frozen)
        live = _live_state(factory)
        live_rev, live_files, live_problems, suite, live_cfg = live
        snap_rev = revision(snap / "model", snap, frozen)
        if _inputs_id(snap, frozen) != live_rev or suite_id(snap) != suite or live_cfg != frozen.fingerprint():
            return 1, ["refused: inputs changed while they were being copied; run publish again"]
        _, snap_problems = scan_dir(snap)
        if snap_problems:
            return 1, ["refused: the snapshot is not a plain tree"] + snap_problems
        st.rev = snap_rev
        # What the build and the check are given: every snapshot file except out/ (the build writes it).
        # The tests run in a copy, and the check must find this very fingerprint again.
        fp = _fingerprint(snap)
        # Build the snapshot with the snapshot's own engine, so what runs is what is hashed. The environment of every
        # phase is the frozen view: the snapshot's own factory.toml is the config, the roots are the frozen ones, and
        # no inherited variable that selects a root or the config survives.
        drop = frozen.override_names() | {"FACTORY_CONFIG"}
        env = {k: v for k, v in os.environ.items() if k not in drop}
        env["PYTHONDONTWRITEBYTECODE"] = "1"
        env.update(frozen.roots_env(load_model(snap / "model")["root"]))
        in_process = dict(env)  # the check runs in this process: unset there what the frozen view does not give
        in_process.update(dict.fromkeys([n for n in drop if n not in env]))
        r = subprocess.run([sys.executable, str(snap / "build")], cwd=str(snap), env=env,
                           capture_output=True, text=True, timeout=300)
        if r.returncode != 0:
            return 1, ["invalid: " + ln for ln in (r.stderr.strip().splitlines() or ["build failed"])]
        fresh, fresh_problems = scan_dir(snap / "out")
        if fresh_problems:
            return 1, ["refused: clean rebuild is not a plain tree"] + fresh_problems
        if live_problems == ["no out/"]:
            return 1, ["refused: out/ is missing; run build"]
        d = live_problems + diff_trees(fresh, live_files)
        if d:
            return 1, ["refused: out/ differs from a clean rebuild"] + d
        rev = snap_rev
        # The tests use only the snapshot (not the check's result or observation), so they run first:
        # the long step happens before the check's observation starts, and the window in which the
        # remote refs must hold still shrinks to the check's own duration.
        if run_tests:
            shutil.copytree(snap, td / "tests-copy", symlinks=False)  # a test can edit its copy only
            r = subprocess.run(test_cmd or TEST_CMD, cwd=str(td / "tests-copy"), env=env, capture_output=True,
                               text=True, timeout=TEST_TIMEOUT)
            tail = r.stderr.strip().splitlines()[-15:]
            if r.returncode == 3:
                return 1, ["refused: tests skipped; a skipped test proves nothing"] + tail
            if r.returncode != 0:
                return 1, ["refused: tests failed"] + tail
        bad, res = check_gate(snap, checker, in_process)
        st.result = res
        if bad:
            return 1, bad
        if _fingerprint(snap) != fp:
            return 1, ["refused: the snapshot that was checked differs from the one that was built; "
                       "nothing was activated"]
        if scan_dir(snap / "out")[0] != fresh:
            return 1, ["refused: the built output changed after the build; nothing was activated"]
        obs = res.obs
        bad = _prove(factory, obs, live, st, fresh=True)
        if bad:
            return 1, bad
        target = rdir / rev
        if target.exists() or target.is_symlink():
            have, problems = scan_dir(target)
            have.pop("RELEASE.json", None)
            if problems or diff_trees(fresh, have):
                return 1, ["refused: release %s exists with different content" % rev]
            return _repoint_existing(rdir, rev, target, lambda: _prove(factory, obs, live, st, fresh=False),
                                    lambda: obs.certified() if obs is not None else {}, suite)
        rdir.mkdir(exist_ok=True)
        valid, failed = scan(rdir)
        seq = max([s for s, _, _ in valid] or [0]) + 1
        stage = Path(tempfile.mkdtemp(prefix=".stage-", dir=rdir))
        try:
            write_tree(fresh, stage / "r")
            man = (stage / "r" / "manifest.json").read_bytes()
            write_atomic(stage / "r" / "RELEASE.json",
                         release_json(rev, seq, man, obs.certified() if obs is not None else {}, suite))
            os.rename(stage / "r", target)
        finally:
            shutil.rmtree(stage, ignore_errors=True)
        bad = _prove(factory, obs, live, st, fresh=False)  # the last look, right before the pointer
        if bad:
            shutil.rmtree(target, ignore_errors=True)  # never leave a release nobody made current
            return 1, bad
        from .loader import verify
        ok, why, _ = verify(target)  # the candidate, certificate included, once more before CURRENT moves
        if not ok:
            shutil.rmtree(target, ignore_errors=True)
            return 1, ["refused: the new release %s does not verify (%s); CURRENT left as is" % (rev, why)]
        set_current(rdir, rev)
        msgs = ["published %s (seq %d), %d files; current is now %s" % (rev, seq, len(fresh), rev)]
        msgs += ["note: release folder %s is not a usable candidate (%s)" % f for f in failed]
        return 0, msgs


def rollback(rev, factory=FACTORY):
    """Point CURRENT at an existing, fully verified release. Never edits a release. Takes the same
    lock as publish, so the read-modify-replace of CURRENT (and its fallback history) cannot race."""
    from .loader import verify
    factory = Path(factory)
    try:
        lock = Lock(factory).__enter__()
    except Busy:
        return 1, ["refused: another check or publish is running"]
    except LockError as e:
        return 1, ["refused: cannot take the publish lock: %s" % e]
    try:
        rdir = factory / "releases"
        why = release_root_problem(rdir)
        if why:
            return 1, ["refused: " + why]
        valid, _ = scan(rdir)
        match = [d for _, n, d in valid if n == rev]
        if not match:
            return 1, ["refused: no release %s" % rev]
        ok, why, _ = verify(match[0])
        if not ok:
            return 1, ["refused: release %s is not valid (%s)" % (rev, why)]
        # A rollback goes back to a release that was once current. A folder an interrupted publish left
        # behind was never activated (the loader refuses it), so rollback must not make it serveable.
        try:
            _, history = read_current_info(rdir)
        except (OSError, ValueError) as e:
            return 1, ["refused: CURRENT is unusable (%s); cannot tell whether release %s was ever current" % (e, rev)]
        if rev not in history:
            return 1, ["refused: release %s was never current (not in the CURRENT history); publish activates a new release" % rev]
        ok, why, _ = verify(match[0])  # the candidate once more, right before CURRENT moves
        if not ok:
            return 1, ["refused: release %s is not valid (%s)" % (rev, why)]
        set_current(rdir, rev)
        return 0, ["current is now %s" % rev]
    finally:
        lock.__exit__()


USAGE = "usage: publish | publish --rollback <revision>"


def main(argv):
    """Exactly no arguments (publish) or `--rollback <revision>`. Anything else, including any flag
    that would leave out a step, prints usage and exits 2 without doing anything. main never passes
    run_tests, checker or test_cmd: they exist for the unit tests only."""
    if argv == []:
        code, msgs = publish()
    elif len(argv) == 2 and argv[0] == "--rollback" and not argv[1].startswith("-"):
        code, msgs = rollback(argv[1])
    else:
        print(USAGE, file=sys.stderr)
        return 2
    for m in msgs:
        print(m, file=sys.stderr if code else sys.stdout)
    return code
