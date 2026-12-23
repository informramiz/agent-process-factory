"""Paths and the revision id. No absolute machine path ever goes into output."""
import hashlib
import os
import shutil
import tempfile
from pathlib import Path

from . import config

FACTORY = Path(__file__).resolve().parents[1]
MODEL_DIR = FACTORY / "model"


def src_root():
    """Folder that holds the git roots: factory.toml [roots] git_base, env FACTORY_SRC_ROOT."""
    return config.git_base()


def sha256_bytes(data):
    return hashlib.sha256(data).hexdigest()


ENGINE_TOP = ("build", "check", "publish", "load", "baseline", "factory.toml")


def engine_files(factory=FACTORY):
    """Everything that decides what is generated, checked, published or loaded."""
    factory = Path(factory)
    files = sorted((factory / "lib").glob("*.py"))
    files += [factory / n for n in ENGINE_TOP if (factory / n).is_file()]
    hooks = factory / "hooks"
    if hooks.is_dir():
        files += sorted(p for p in hooks.iterdir() if p.is_file())
    return files


def revision(model_dir=MODEL_DIR, factory=FACTORY, settings=None):
    """12 hex chars: hash of the model files and the engine source. `settings` is a frozen config view
    (config.freeze); without it the config in force now is read."""
    h = hashlib.sha256()
    for p in sorted(model_dir.glob("*.toml")):
        h.update(b"model/" + p.name.encode() + b"\0" + p.read_bytes() + b"\0")
    for p in engine_files(factory):
        if p.name == "factory.toml" and p.parent == factory:
            continue  # the config enters as its effective settings below, not as file bytes
        h.update(b"engine/" + p.relative_to(factory).as_posix().encode() + b"\0" + p.read_bytes() + b"\0")
    h.update(b"config\0" + config.digest(factory, settings).encode() + b"\0")  # the settings in force, wherever they come from
    return h.hexdigest()[:12]


def write_atomic(path, data, prefix=None):
    """Replace `path` with `data` (str or bytes). The temp file is made by mkstemp (O_EXCL, random
    name, mode 0600) in the target folder, written through its descriptor, fsynced, then moved over
    the name with os.replace. A planted symlink at any guessable name is never followed. The temp
    file is removed on failure. Fails with OSError."""
    path = Path(path)
    if isinstance(data, str):
        data = data.encode("utf-8")
    fd, tmp = tempfile.mkstemp(prefix=prefix or ("." + path.name + "."), suffix=".tmp", dir=str(path.parent))
    try:
        with os.fdopen(fd, "wb") as fh:
            fh.write(data)
            fh.flush()
            os.fsync(fh.fileno())
        os.chmod(tmp, 0o644)
        os.replace(tmp, path)
    except BaseException:
        try:
            os.unlink(tmp)
        except OSError:
            pass
        raise


SNAP_DIRS = ("model", "lib", "hooks", "tests")
EXTRA_INPUTS = ("grounding.toml", "README.md")  # README.md: a test reads it, so the snapshot a publish tests carries it


def take_snapshot(factory, dest, settings=None):
    """Copy every input once: model, engine files and tests. Everything after reads the copy. With `settings`
    (a frozen config view) the snapshot carries exactly the bytes that view was frozen from."""
    factory, dest = Path(factory), Path(dest)
    ignore = shutil.ignore_patterns("__pycache__", "*.pyc")
    for d in SNAP_DIRS:
        if (factory / d).is_dir():
            shutil.copytree(factory / d, dest / d, ignore=ignore, symlinks=False)
    for p in list(engine_files(factory)) + [factory / n for n in EXTRA_INPUTS if (factory / n).is_file()]:
        rel = p.relative_to(factory)
        if not (dest / rel).exists():
            (dest / rel).parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(p, dest / rel)
    # The config is resolved once, here: the snapshot carries the bytes in force (FACTORY_CONFIG or the file next
    # to the factory, or none) as its own factory.toml, so every phase that reads the snapshot sees the same settings.
    (dest / "factory.toml").write_bytes(settings.raw if settings is not None else config.config_bytes(factory))
    return dest


def inputs_id(factory, settings=None):
    """The revision plus the bytes of the extra inputs: any change shows."""
    factory = Path(factory)
    h = hashlib.sha256()
    for n in EXTRA_INPUTS:
        p = factory / n
        h.update(p.read_bytes() if p.is_file() else b"-")
    return "%s:%s" % (revision(factory / "model", factory, settings), h.hexdigest()[:12])


def suite_id(factory):
    """sha256 of the test suite: path and exact bytes of every file under tests/ (no bytecode). It is part of the
    publish transaction and of the RELEASE certificate, so a test file changed during a publish is seen."""
    factory = Path(factory)
    h = hashlib.sha256()
    root = factory / "tests"
    if root.is_dir():
        for p in sorted(root.rglob("*")):
            if p.is_file() and "__pycache__" not in p.parts and p.suffix != ".pyc":
                h.update(p.relative_to(root).as_posix().encode() + b"\0" + hashlib.sha256(p.read_bytes()).digest())
    return h.hexdigest()
