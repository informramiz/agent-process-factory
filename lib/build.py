"""Validate, then write out/ deterministically."""
import shutil
import sys
from pathlib import Path, PurePosixPath

from . import guard, model, pages, sheets, validate
from .common import FACTORY, MODEL_DIR, revision


def make_tree(factory=FACTORY):
    """Returns (tree incl. manifest, revision, errors)."""
    mdir = Path(factory) / "model"
    m = model.load(mdir)
    errs = validate.validate(m) + guard.shared_root_errors(m) + guard.identity_errors(m) + guard.unknown_id_errors(m) + sheets.errors(m)
    rev = revision(mdir, Path(factory))
    if errs:
        return None, rev, errs
    tree = pages.build_tree(m, rev)
    errs = guard.tree_errors(m, tree)
    if errs:
        return None, rev, errs
    tree["manifest.json"] = pages.manifest(tree, rev)
    return tree, rev, []


def safe_rel(rel):
    """A tree path must be plain, relative and stay inside the output folder."""
    parts = PurePosixPath(rel).parts
    return bool(rel) and "\\" not in rel and "\0" not in rel and not PurePosixPath(rel).is_absolute() \
        and all(p not in ("", ".", "..") for p in parts) and PurePosixPath(rel).as_posix() == rel


def write_tree(tree, dest):
    """Write text (as UTF-8 with \\n) or bytes. A path that would leave dest is refused."""
    dest = Path(dest)
    for rel in tree:
        if not safe_rel(rel):
            raise ValueError("unsafe output path %r" % (rel,))
    if dest.exists():
        shutil.rmtree(dest)
    root = dest.resolve() if dest.exists() else None
    for rel, data in sorted(tree.items()):
        f = dest / rel
        f.parent.mkdir(parents=True, exist_ok=True)
        if root is None:
            root = dest.resolve()
        try:
            f.parent.resolve().relative_to(root)
        except ValueError:
            raise ValueError("output path %r leaves the output folder" % rel)
        if isinstance(data, str):
            data = data.encode("utf-8")
        with open(f, "wb") as fh:
            fh.write(data)


def main(argv=None):
    tree, rev, errs = make_tree()
    if errs:
        for e in errs:
            print("invalid: " + e, file=sys.stderr)
        return 1
    write_tree(tree, FACTORY / "out")
    print("built %d files, revision %s" % (len(tree), rev))
    return 0
