"""Every check or publish attempt ends in a recorded result, or leaves a marker saying it did not.

The marker (reports/attempt-*.json) is written BEFORE the attempt starts and removed only after its
terminal result (reports/latest-check.json and .md) is on disk. The loader reads any leftover marker
as "not clean": so an attempt that is refused, fails, raises, is killed, or cannot write its report
never leaves an older clean report standing as the latest word."""
import json
import os
import tempfile
import time
from pathlib import Path

from .common import write_atomic

MARKER_PREFIX = "attempt-"
UNRECORDED = ".attempt-unrecorded"  # beside reports/, not in it: still writable when reports/ is not
STALE_UNPARSABLE_SECONDS = 60


def markers(rdir):
    """The attempt markers in a reports folder. Raises OSError when the folder cannot be listed."""
    return sorted(p for p in Path(rdir).iterdir()
                  if p.name.startswith(MARKER_PREFIX) and p.name.endswith(".json"))


def read_state(rdir, tries=3):
    """One consistent view of the attempt state for a reader that does not hold the lock.
    The writer's order is: marker created, report replaced, directory synced, marker removed. The
    reader lists the markers, reads the report, lists the markers again and reads the report again.
    A marker at either listing is ("marker", None): an attempt is running or did not finish. Two
    different report reads mean a writer finished in between: look again, and after `tries` rounds
    say ("unstable", None). Only an unchanged report with no marker on either side is
    ("report", bytes). A missing report is ("missing", None). The folder or report that cannot be
    read raises OSError. Nothing here ever returns an earlier report while a writer is between its
    first step and its last."""
    rdir = Path(rdir)
    f = rdir / "latest-check.json"
    for _ in range(tries):
        if markers(rdir):
            return "marker", None
        try:
            first = f.read_bytes()
        except FileNotFoundError:
            return ("marker", None) if markers(rdir) else ("missing", None)
        if markers(rdir):
            return "marker", None
        try:
            second = f.read_bytes()
        except FileNotFoundError:
            continue
        if first == second:
            return "report", first
    return "unstable", None


def unrecorded(factory):
    """True when an attempt could not be recorded and the earlier report could not be replaced or
    removed (see invalidate): the earlier report is then not the latest word."""
    return (Path(factory) / UNRECORDED).exists()


def _note_unrecorded(factory, why):
    """Plain open, no temp file: the last resort when nothing under reports/ can be written."""
    try:
        fd = os.open(str(Path(factory) / UNRECORDED), os.O_CREAT | os.O_WRONLY | os.O_TRUNC, 0o644)
        try:
            os.write(fd, why.encode("utf-8", "replace"))
        finally:
            os.close(fd)
    except OSError:
        pass


def invalidate(factory, why):
    """Best effort, used when an attempt cannot even be recorded (the lock cannot be opened, the
    marker cannot be created or synced): an earlier report must not stay the latest word. Replace the
    report with a plain exit-2 result naming why; if that cannot be done, remove it; if that cannot
    be done either, leave a sentinel beside reports/ that the loader reads as not clean. True when
    the earlier report is no longer there to be read as current (a sentinel counts as marked)."""
    from .check import report_md
    rdir = Path(factory) / "reports"
    if not rdir.is_dir():
        return True  # nothing earlier exists
    findings = [("unreadable", "attempt", "this attempt could not be recorded: %s" % why)]
    stamp = time.strftime("%Y-%m-%d %H:%M:%S")
    try:
        write_atomic(rdir / "latest-check.json", json.dumps(
            {"checked": stamp, "exit": 2, "revision": None, "findings": [list(x) for x in findings],
             "fresh_read": {}, "baseline": {}, "kind": "invalid"}, indent=2) + "\n")
        done = True
    except OSError:
        done = False
        try:
            (rdir / "latest-check.json").unlink()
            done = True
        except FileNotFoundError:
            done = True
        except OSError:
            pass
    if not done:
        _note_unrecorded(factory, why)
        done = unrecorded(factory)
    try:
        write_atomic(rdir / "latest-check.md", report_md(findings, 2) + "\nChecked: %s\n" % stamp)
    except OSError:
        try:
            (rdir / "latest-check.md").unlink()
        except OSError:
            pass
    try:
        _fsync_dir(rdir)
    except OSError:
        pass
    return done


def _pid_alive(pid):
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    except OSError:
        return True  # exists but not ours: alive
    return True


def _fsync_dir(rdir):
    fd = os.open(str(rdir), os.O_RDONLY)
    try:
        os.fsync(fd)
    finally:
        os.close(fd)


def _reap(rdir):
    """Remove markers of attempts that can no longer finish: their process is gone."""
    for p in markers(rdir):
        try:
            pid = json.loads(p.read_text(encoding="utf-8")).get("pid")
            dead = type(pid) is int and not _pid_alive(pid)
        except (OSError, ValueError, AttributeError):
            try:
                dead = time.time() - p.stat().st_mtime > STALE_UNPARSABLE_SECONDS
            except OSError:
                dead = False
        if dead:
            try:
                p.unlink()
            except OSError:
                pass


class Attempt:
    """One attempt. Creating it writes the marker (raises OSError when it cannot be written: no
    attempt may start unrecorded). record() writes the terminal result; close() removes the marker
    and is only called after record() succeeded. fail() records exit 2 for an attempt that raised."""

    def __init__(self, factory, kind, lock):
        """`lock` is the held lib.lock.Lock: only an attempt holding it may write a marker or reap
        another's, so a live attempt's marker is never removed and results never interleave."""
        if lock is None or not lock.held:
            raise ValueError("an attempt must hold the factory lock")
        self.rdir = Path(factory) / "reports"
        self.rdir.mkdir(exist_ok=True)
        self.lock = lock
        self.kind, self.rev = kind, None
        try:
            fd, name = tempfile.mkstemp(prefix=MARKER_PREFIX, suffix=".json", dir=str(self.rdir))
        except OSError as e:  # no marker, so no attempt: an earlier clean report must not stay current
            invalidate(factory, "the attempt marker could not be created (%s)" % e)
            raise
        self.path = Path(name)
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as fh:
                json.dump({"kind": kind, "pid": os.getpid(),
                           "started": time.strftime("%Y-%m-%d %H:%M:%S")}, fh)
                fh.flush()
                os.fsync(fh.fileno())
            os.chmod(self.path, 0o644)
            _fsync_dir(self.rdir)
        except BaseException as e:
            # The marker is the only thing that makes the loader distrust the old report. It goes
            # only once the old report is replaced or removed; if that failed too, it stays.
            if invalidate(factory, "the attempt marker could not be synced (%s)" % e):
                self.path.unlink(missing_ok=True)
            raise

    def set_rev(self, rev):
        self.rev = rev

    def record(self, code, findings, reads=None, baseline=None, inputs=None, proved_at=None):
        """The terminal result for the attempted revision. json first (what the loader reads), then md."""
        from .check import report_md
        stamp = time.strftime("%Y-%m-%d %H:%M:%S")
        write_atomic(self.rdir / "latest-check.json", json.dumps(
            {"checked": stamp, "exit": code, "revision": self.rev, "findings": [list(f) for f in findings],
             "fresh_read": dict(reads or {}), "baseline": dict(baseline or {}), "kind": self.kind,
             "inputs": inputs, "proved_at": proved_at},
            indent=2) + "\n")
        write_atomic(self.rdir / "latest-check.md",
                     report_md(findings, code, baseline, reads)
                     + "\nChecked: %s\nFactory revision: %s\n" % (stamp, self.rev or "unknown"))
        _fsync_dir(self.rdir)  # the replaced reports are durable before close() clears the marker
        try:
            (self.rdir.parent / UNRECORDED).unlink()  # a result is on disk again
        except OSError:
            pass

    def fail(self, why):
        """Best effort: a terminal exit-2 result. If it cannot be written the marker stays."""
        try:
            self.record(2, [("unreadable", self.kind, why)])
        except BaseException:
            return False
        self.close()
        return True

    def close(self):
        """Called only after record() succeeded: removes this marker, then (still under the lock)
        the markers of dead attempts. Nothing is reaped before this attempt's result is on disk, so
        a failure to create the marker or to record leaves every older marker, and "not clean"."""
        try:
            self.path.unlink()
        except OSError:
            pass
        if self.lock.held:
            _reap(self.rdir)
