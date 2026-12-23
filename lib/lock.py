"""The one exclusive lock for every attempt that writes reports/ or releases/ (check, publish,
rollback). An OS lock on .publish.lock: a crashed process never leaves a stale one behind, the file
may stay and the lock goes with the process. Never blocks: a held lock is `Busy`; any other failure
to open or lock the file is `LockError` with the true reason."""
import os
from pathlib import Path


class Busy(Exception):
    """Another check or publish holds the lock."""


class LockError(Exception):
    """The lock file could not be opened or locked (unwritable folder, symlink, ...)."""


class Lock:
    def __init__(self, factory):
        self.path = Path(factory) / ".publish.lock"
        self.fh = None

    def __enter__(self):
        flags = os.O_RDWR | os.O_CREAT | getattr(os, "O_NOFOLLOW", 0) | getattr(os, "O_CLOEXEC", 0)
        try:
            fd = os.open(self.path, flags, 0o644)
        except OSError as e:
            raise LockError("cannot open %s (%s)" % (self.path.name, e.strerror or e)) from e
        self.fh = os.fdopen(fd, "a+")
        try:
            try:
                import fcntl
            except ImportError:
                import msvcrt
                self.fh.seek(0)
                msvcrt.locking(self.fh.fileno(), msvcrt.LK_NBLCK, 1)
            else:
                fcntl.flock(self.fh.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError as e:
            self.fh.close()
            self.fh = None
            import errno
            if e.errno in (errno.EAGAIN, errno.EACCES, errno.EWOULDBLOCK):
                raise Busy("another check or publish is running") from e
            raise LockError("cannot lock %s (%s)" % (self.path.name, e.strerror or e)) from e
        return self

    @property
    def held(self):
        return self.fh is not None

    def __exit__(self, *a):
        if self.fh:
            self.fh.close()  # closing drops the OS lock
            self.fh = None
