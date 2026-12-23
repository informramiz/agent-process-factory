"""The one fail-closed folder scanner. Publish (exact tree comparison) and the loader (release verification) both
use it, so neither can skip what it could not look at.

scan_tree(root) walks without following links and returns (files, problems):
  files     relative path -> exact bytes (or, with read=False, -> None)
  problems  sorted strings: a walk error (a folder that cannot be listed), a stat or read error, a symlink,
            a file that is not a regular file (device, socket, fifo) and a folder that holds nothing.
A tree with any problem is not a clean tree: callers refuse it."""
import os
import stat
from pathlib import Path


def scan_tree(root, read=True):
    root = Path(root)
    files, problems = {}, []

    def rel(p):
        try:
            return Path(p).relative_to(root).as_posix() or "."
        except ValueError:
            return str(p)

    def onerror(e):
        problems.append("cannot list %s (%s)" % (rel(e.filename or root), e.strerror or e))

    try:
        top = os.lstat(root)
    except OSError as e:
        return {}, ["cannot read %s (%s)" % (root.name, e.strerror or e)]
    if stat.S_ISLNK(top.st_mode):
        return {}, ["symlink " + root.name]
    for cur, dirs, names in os.walk(root, followlinks=False, onerror=onerror):
        here = Path(cur)
        for n in list(dirs):
            try:
                mode = os.lstat(here / n).st_mode
            except OSError as e:
                problems.append("cannot stat %s (%s)" % (rel(here / n), e.strerror or e))
                dirs.remove(n)
                continue
            if stat.S_ISLNK(mode):
                problems.append("symlink " + rel(here / n))
                dirs.remove(n)
        if not dirs and not names and here != root:
            problems.append("extra directory " + rel(here))
        for n in names:
            f = here / n
            try:
                mode = os.lstat(f).st_mode
            except OSError as e:
                problems.append("cannot stat %s (%s)" % (rel(f), e.strerror or e))
                continue
            if stat.S_ISLNK(mode):
                problems.append("symlink " + rel(f))
            elif not stat.S_ISREG(mode):
                problems.append("not a regular file " + rel(f))
            elif not read:
                files[rel(f)] = None
            else:
                try:
                    files[rel(f)] = f.read_bytes()
                except OSError as e:
                    problems.append("cannot read %s (%s)" % (rel(f), e.strerror or e))
    return files, sorted(set(problems))
