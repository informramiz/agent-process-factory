"""Shared helpers of the standalone tests."""
import contextlib
import importlib
import os
import shutil
import sys
import tempfile
from pathlib import Path
from unittest import mock

FACTORY = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(FACTORY))

from lib import config, model  # noqa: E402
from lib.common import MODEL_DIR  # noqa: E402

EXAMPLE = FACTORY / "tests" / "fixtures" / "example"  # the bundled example team: model, documents, config (a copy, never edited)
ENGINE_TOP = ("build", "check", "publish", "load", "baseline")

# ./publish runs the tests in a copy of the factory that has no documents folder, and tells the copy where the
# real folders are through FACTORY_* variables. Read the real folder first, then drop the variables, so every test
# below starts from the same place: the files next to the config in use.
DOCS = {r["id"]: config.file_root_path(r["id"]) for r in model.load(MODEL_DIR)["root"] if r["kind"] == "file"}
for _k in [k for k in os.environ if k.startswith("FACTORY_")]:
    del os.environ[_k]


def real_model():
    """The model of this checkout (the example, until you replace model/ with your own)."""
    return model.load(MODEL_DIR)


def _engine(f, ignore):
    for d in ("lib", "hooks"):
        if (FACTORY / d).is_dir():
            shutil.copytree(FACTORY / d, f / d, ignore=ignore)
    for n in ENGINE_TOP:
        if (FACTORY / n).is_file():
            shutil.copy2(FACTORY / n, f / n)


def temp_factory(tmp):
    """A working copy of the factory (engine, config, model and the documents of each file root) so a test can
    change or break a copy and never touch the real out/ or the real sources."""
    f = Path(tmp) / "factory"
    ignore = shutil.ignore_patterns("__pycache__", "*.pyc")
    shutil.copytree(FACTORY / "model", f / "model", ignore=ignore)
    _engine(f, ignore)
    text = _without_tables((FACTORY / "factory.toml").read_text(encoding="utf-8"), ("[roots.file]", "[roots.env]"))
    # Every copied root lands inside the copy, whatever the original config says (relative, absolute or ~/...): the copy's
    # own [roots.file] names <copy>/.roots/<id>, so a test can never read or write the live folder through its copy.
    text += "\n[roots.file]\n" + "".join('"%s" = ".roots/%s"\n' % (i, i) for i in DOCS)
    (f / "factory.toml").write_text(text, encoding="utf-8")
    for root_id, docs in DOCS.items():
        dest = config.file_root_path(root_id, f)
        assert Path(os.path.realpath(dest)).is_relative_to(os.path.realpath(f)), "root %s would leave the temp tree" % root_id
        shutil.copytree(docs, dest, ignore=ignore)
    return f


def _without_tables(text, headers):
    """The config text without the named `[table]` blocks."""
    out, skip = [], False
    for line in text.splitlines(keepends=True):
        stripped = line.split("#")[0].strip()
        if stripped.startswith("["):
            skip = stripped in headers
        if not skip:
            out.append(line)
    return "".join(out)


@contextlib.contextmanager
def example_factory():
    """A working copy made of this engine and the BUNDLED example (tests/fixtures/example), whatever model/ holds now.
    The settings in force are the copy's own factory.toml. Tests about the example use this, not real_model()."""
    ignore = shutil.ignore_patterns("__pycache__", "*.pyc")
    with tempfile.TemporaryDirectory() as td:
        f = Path(td) / "factory"
        shutil.copytree(EXAMPLE / "model", f / "model", ignore=ignore)
        shutil.copytree(EXAMPLE / "team", f / "team", ignore=ignore)
        shutil.copy2(EXAMPLE / "factory.toml", f / "factory.toml")
        _engine(f, ignore)
        env = {"FACTORY_CONFIG": str(f / "factory.toml")}
        from lib import guard  # reads the guard lists of the config at import time: read the example's, then the team's again
        try:
            with mock.patch.dict(os.environ, env):
                importlib.reload(guard)
                yield f
        finally:
            importlib.reload(guard)


def load_model(f):
    return model.load(Path(f) / "model")


class StubObs:
    """The observation of a stand-in check: nothing to look at again, and one well-formed certified
    input, so a release made by a stand-in carries a certificate the loader accepts."""
    remote = {}

    def again(self, fresh=False):
        return []

    def refs_unmoved(self):
        return []

    def certified(self):
        return {"stub": {"kind": "git", "ref": "refs/heads/main", "commit": "a" * 40,
                         "remote_observed_at": None}}


def STAND_IN(factory):
    """A clean stand-in for the source check (exit 0) that carries a stub observation."""
    from lib.check import Result
    return Result(0, [], obs=StubObs())
