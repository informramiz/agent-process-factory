"""Strict citations, containment, a frozen config, release metadata,
one fail-closed tree scanner. Generic: every test builds its own small model in a temporary working copy."""
import contextlib
import io
import json
import os
import shutil
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from lib import check as C
from lib import config, loader
from lib import publish as P
from lib.build import make_tree, write_tree
from lib.model import parse_cites
from lib.treescan import scan_tree
from tests.helpers import STAND_IN, StubObs
from tests.test_second_model import NOT_TESTS, second_factory

RULES = "model/rules.toml"


def build_out(f):
    tree, rev, errs = make_tree(f)
    if not errs:
        write_tree(tree, f / "out")
    return tree, rev, errs


def run_check(f):
    out = io.StringIO()
    with contextlib.redirect_stdout(out):
        code = C.main([], factory=f)
    return code, out.getvalue()


class StrictCitations(unittest.TestCase):
    def test_the_parser_refuses_a_dangling_or_doubled_range(self):
        for bad in ("ex-qa:11-", "ex-qa:-3", "ex-qa:1-2-3", "no citation syntax", "unknown", ":4", "a:1,,b", "a: 1"):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                parse_cites(bad)
        self.assertEqual(parse_cites("a:1-3, b:5"), [("a", 1, 3), ("b", 5, 5)])

    def test_build_and_check_refuse_a_bad_rule_cite_whoever_owns_the_rule(self):
        for bad in ("unknown-source:1", "no citation syntax", "doc:2-"):
            with self.subTest(bad=bad), second_factory() as f:
                p = f / RULES
                p.write_text(p.read_text().replace('cite = "doc:1"', 'cite = "%s"' % bad))
                _, _, errs = make_tree(f)
                self.assertTrue(errs, "build validation accepted %r" % bad)
                # the check runs its own copy of the same validation: force a built out/ with the good model first
                p.write_text(p.read_text().replace('cite = "%s"' % bad, 'cite = "doc:1"'))
                build_out(f)
                p.write_text(p.read_text().replace('cite = "doc:1"', 'cite = "%s"' % bad))
                code, text = run_check(f)
                self.assertNotEqual(code, 0, text)
                self.assertIn("bad-cite", text)


class Containment(unittest.TestCase):
    def test_a_model_dir_outside_git_base_is_refused(self):
        with tempfile.TemporaryDirectory() as td:
            base = Path(td) / "base"
            base.mkdir()
            with mock.patch.dict(os.environ, {"FACTORY_SRC_ROOT": str(base)}):
                self.assertEqual(config.git_root_path({"id": "zz-unset", "dir": "app"}), base / "app")
                for bad in ("../elsewhere", "/etc", "a/../../x"):
                    with self.subTest(dir=bad), self.assertRaises(ValueError):
                        config.git_root_path({"id": "zz-unset", "dir": bad})
                (base / "link").symlink_to(Path(td))
                with self.assertRaises(ValueError):
                    config.git_root_path({"id": "zz-unset", "dir": "link"})
                # an explicit override is the way to select another place
                with mock.patch.dict(os.environ, {"FACTORY_ROOT_ZZ_UNSET": "/somewhere/else"}):
                    self.assertEqual(config.git_root_path({"id": "zz-unset", "dir": "../x"}), Path("/somewhere/else"))

    def test_a_symlinked_releases_root_is_refused_by_publish_rollback_and_load(self):
        with second_factory() as f, tempfile.TemporaryDirectory() as other:
            build_out(f)
            other = Path(other)
            (other / ".stage-keep").mkdir()
            (other / ".CURRENT.x.tmp").write_text("x")
            (f / "releases").symlink_to(other)
            code, msgs = P.publish(f, checker=STAND_IN, test_cmd=NOT_TESTS)
            self.assertEqual(code, 1, msgs)
            self.assertIn("symlink", " ".join(msgs))
            self.assertEqual(sorted(p.name for p in other.iterdir()), [".CURRENT.x.tmp", ".stage-keep"])
            code, msgs = P.rollback("abc", f)
            self.assertEqual(code, 1)
            self.assertIn("symlink", " ".join(msgs))
            err = io.StringIO()
            code, _, _ = loader.fetch("agent/owner.txt", f / "releases", err)
            self.assertEqual(code, 3)
            self.assertIn("symlink", err.getvalue())


class FrozenConfig(unittest.TestCase):
    def external(self, td, f):
        """The config lives outside the factory (FACTORY_CONFIG), with a root relative to ITS folder."""
        ext = Path(td) / "ext"
        ext.mkdir()
        shutil.move(str(f / "docs"), str(ext / "docs"))
        (ext / "factory.toml").write_bytes((f / "factory.toml").read_bytes())
        (f / "factory.toml").unlink()
        return ext

    def test_publish_uses_the_config_as_it_was_when_the_snapshot_was_taken(self):
        with second_factory() as f, tempfile.TemporaryDirectory() as td:
            ext = self.external(td, f)
            cfg = ext / "factory.toml"
            with mock.patch.dict(os.environ, {"FACTORY_CONFIG": str(cfg)}):
                build_out(f)
                real = P.take_snapshot

                def snap_then_edit(*a, **k):
                    out = real(*a, **k)
                    cfg.write_text(cfg.read_text().replace("Second model", "Edited meanwhile"))
                    return out

                with mock.patch.object(P, "take_snapshot", snap_then_edit):
                    code, msgs = P.publish(f, checker=STAND_IN, test_cmd=NOT_TESTS)
                self.assertEqual(code, 1, msgs)
                self.assertIn("changed", " ".join(msgs))
                self.assertFalse(list((f / "releases").glob("*/RELEASE.json")) if (f / "releases").exists() else [])

    def test_every_phase_gets_the_root_overrides_frozen_at_the_start(self):
        with second_factory() as f, tempfile.TemporaryDirectory() as td:
            ext = self.external(td, f)
            seen = []

            def checker(snap):
                seen.append((os.environ.get("FACTORY_ROOT_DOCS"), os.environ.get("FACTORY_CONFIG")))
                return STAND_IN(snap)

            with mock.patch.dict(os.environ, {"FACTORY_CONFIG": str(ext / "factory.toml")}):
                build_out(f)
                code, msgs = P.publish(f, checker=checker, test_cmd=NOT_TESTS)
            self.assertEqual(code, 0, msgs)
            self.assertEqual(seen, [(str(ext / "docs"), None)])

    def test_a_root_override_that_moves_during_publish_is_refused(self):
        with second_factory() as f, tempfile.TemporaryDirectory() as td:
            build_out(f)
            elsewhere = Path(td) / "docs2"
            shutil.copytree(f / "docs", elsewhere)
            real = P.take_snapshot

            def snap_then_move(*a, **k):
                out = real(*a, **k)
                os.environ["FACTORY_ROOT_DOCS"] = str(elsewhere)
                return out

            with mock.patch.dict(os.environ, {}), mock.patch.object(P, "take_snapshot", snap_then_move):
                code, msgs = P.publish(f, checker=STAND_IN, test_cmd=NOT_TESTS)
            self.assertEqual(code, 1, msgs)


def publish_ok(f, checker=STAND_IN):
    build_out(f)
    code, msgs = P.publish(f, checker=checker, test_cmd=NOT_TESTS)
    assert code == 0, msgs
    rdir = f / "releases"
    return next(p for p in rdir.iterdir() if p.is_dir() and not p.name.startswith("."))


class ReleaseMetadata(unittest.TestCase):
    def edit(self, d, **changes):
        doc = json.loads((d / "RELEASE.json").read_text())
        for k, v in changes.items():
            if v is KeyError:
                doc.pop(k, None)
            else:
                doc[k] = v
        (d / "RELEASE.json").write_text(json.dumps(doc))

    def test_malformed_metadata_is_a_refusal_not_an_exception(self):
        with second_factory() as f:
            d = publish_ok(f)
            for key, bad in (("suite", 5), ("suite", ["x"]), ("suite", "nothex"), ("inputs", [1]), ("inputs", "x"), ("seq", "1"),
                             ("binding", 7), ("revision", 3)):
                with self.subTest(key=key, bad=bad):
                    good = (d / "RELEASE.json").read_bytes()
                    self.edit(d, **{key: bad})
                    ok, why, _ = loader.verify(d)
                    self.assertFalse(ok)
                    self.assertTrue(why)
                    (d / "RELEASE.json").write_bytes(good)
            self.assertTrue(loader.verify(d)[0])

    def test_a_malformed_suite_does_not_stop_the_fallback_or_a_rollback(self):
        with second_factory() as f:
            first = publish_ok(f)
            # a second revision: any change of the model files makes a new revision
            (f / "model" / "gaps.toml").write_text("# changed\n")
            build_out(f)
            code, msgs = P.publish(f, checker=STAND_IN, test_cmd=NOT_TESTS)
            self.assertEqual(code, 0, msgs)
            second = next(p for p in (f / "releases").iterdir() if p.is_dir() and p.name != first.name and not p.name.startswith("."))
            self.edit(second, suite=5)
            err = io.StringIO()
            code, data, name = loader.fetch("agent/owner.txt", f / "releases", err)
            self.assertEqual((code, name), (0, first.name), err.getvalue())
            code, msgs = P.rollback(second.name, f)
            self.assertEqual(code, 1)

    def test_the_current_format_needs_the_suite_digest(self):
        with second_factory() as f:
            d = publish_ok(f)
            man = (d / "manifest.json").read_bytes()
            doc = json.loads((d / "RELEASE.json").read_text())
            doc.pop("suite")
            doc["binding"] = P.binding(doc["revision"], doc["seq"], man, doc["inputs"], None)
            (d / "RELEASE.json").write_text(json.dumps(doc))
            ok, why, _ = loader.verify(d)
            self.assertFalse(ok)
            self.assertIn("suite", why)

    def test_a_republish_never_overwrites_the_existing_certificate(self):
        class Other(StubObs):
            def certified(self):
                return {"stub": {"kind": "git", "ref": "refs/heads/main", "commit": "b" * 40, "remote_observed_at": None}}

        def other_checker(factory):
            from lib.check import Result
            return Result(0, [], obs=Other())

        with second_factory() as f:
            d = publish_ok(f)
            before = (d / "RELEASE.json").read_bytes()
            code, msgs = P.publish(f, checker=other_checker, test_cmd=NOT_TESTS)
            self.assertEqual(code, 0, msgs)
            self.assertEqual((d / "RELEASE.json").read_bytes(), before)


class OneScanner(unittest.TestCase):
    def tree(self, td):
        root = Path(td) / "t"
        (root / "a").mkdir(parents=True)
        (root / "a" / "f.txt").write_text("x")
        (root / "g.txt").write_text("y")
        return root

    def test_it_reads_a_plain_tree(self):
        with tempfile.TemporaryDirectory() as td:
            files, problems = scan_tree(self.tree(td))
            self.assertEqual((sorted(files), problems), (["a/f.txt", "g.txt"], []))
            files, _ = scan_tree(Path(td) / "t", read=False)
            self.assertEqual(sorted(files), ["a/f.txt", "g.txt"])

    def test_symlinks_special_files_and_unreadable_folders_are_problems(self):
        with tempfile.TemporaryDirectory() as td:
            root = self.tree(td)
            (root / "ln").symlink_to(root / "g.txt")
            os.mkfifo(root / "fifo")
            (root / "dl").symlink_to(root / "a")
            locked = root / "locked"
            locked.mkdir()
            (locked / "hidden.txt").write_text("z")
            locked.chmod(0)
            try:
                _, problems = scan_tree(root)
            finally:
                locked.chmod(0o755)
            text = " | ".join(problems)
            for want in ("symlink ln", "not a regular file fifo", "symlink dl", "locked"):
                self.assertIn(want, text)

    def test_the_loader_and_publish_report_an_unreadable_extra_folder(self):
        with second_factory() as f:
            d = publish_ok(f)
            locked = d / "extra"
            locked.mkdir()
            (locked / "x.txt").write_text("z")
            locked.chmod(0)
            try:
                ok, why, _ = loader.verify(d)
                _, problems = P.scan_dir(d)
            finally:
                locked.chmod(0o755)
            self.assertFalse(ok)
            self.assertTrue(problems)


if __name__ == "__main__":
    unittest.main()
