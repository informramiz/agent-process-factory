"""check, publish and load against the BUNDLED example (tests/fixtures/example), in a working copy, with no other repository and no home folder files."""
import contextlib
import io
import json
import tempfile
import unittest
from pathlib import Path

from lib import check as C
from lib import loader
from lib.build import make_tree, write_tree
from lib.publish import publish
from tests.helpers import example_factory

NOT_TESTS = ["python3", "-c", "pass"]


def built(f):
    tree, rev, errs = make_tree(f)
    assert not errs, errs
    write_tree(tree, f / "out")
    return rev


def run_check(f):
    out = io.StringIO()
    with contextlib.redirect_stdout(out):
        code = C.main([], factory=f)
    return code, out.getvalue()


class CheckOnTheExample(unittest.TestCase):
    def test_a_clean_copy_exits_0(self):
        with example_factory() as f:
            built(f)
            code, text = run_check(f)
            self.assertEqual(code, 0, text)
            self.assertIn("Result: clean", text)

    def test_a_changed_source_is_drift_exit_1(self):
        with example_factory() as f:
            built(f)
            p = f / "team" / "docs" / "qa-process.md"
            p.write_text(p.read_text() + "\nA new sentence.\n")
            code, text = run_check(f)
            self.assertEqual(code, 1, text)
            self.assertIn("qa-process.md", text)

    def test_a_new_undeclared_document_is_reported(self):
        with example_factory() as f:
            built(f)
            (f / "team" / "docs" / "new-policy.md").write_text("A new policy nobody modelled.\n")
            code, text = run_check(f)
            self.assertEqual(code, 1, text)
            self.assertIn("new-policy.md", text)

    def test_a_missing_source_is_reported(self):
        with example_factory() as f:
            built(f)
            (f / "team" / "docs" / "proposals.md").unlink()
            code, text = run_check(f)
            self.assertEqual(code, 1, text)
            self.assertIn("proposals.md", text)

    def test_a_missing_root_folder_is_could_not_check_never_clean(self):
        import shutil
        with example_factory() as f:
            built(f)
            shutil.rmtree(f / "team")
            code, text = run_check(f)
            self.assertEqual(code, 2, text)
            self.assertNotIn("Result: clean", text)

    def test_a_changed_ignored_file_is_quiet(self):  # ignored files are matched by path only
        with example_factory() as f:
            built(f)
            p = f / "team" / "docs" / "changelog.md"
            p.write_text(p.read_text() + "\nNew release notes.\n")
            code, text = run_check(f)
            self.assertEqual(code, 0, text)

    def test_a_removed_ignored_file_is_reported(self):
        with example_factory() as f:
            built(f)
            (f / "team" / "docs" / "changelog.md").unlink()
            code, text = run_check(f)
            self.assertEqual(code, 1, text)
            self.assertIn("changelog.md", text)


class PublishAndLoadTheExample(unittest.TestCase):
    def test_publish_writes_a_certified_release_and_load_serves_it(self):
        with example_factory() as f:
            rev = built(f)
            code, msgs = publish(f, test_cmd=NOT_TESTS)
            self.assertEqual(code, 0, msgs)
            rel = json.loads((f / "releases" / rev / "RELEASE.json").read_text())
            self.assertIn("team", rel["inputs"])
            self.assertEqual(rel["inputs"]["team"]["kind"], "file")
            self.assertTrue(rel["inputs"]["team"]["files"])
            code, text = loader.serve("lead", factory=f, rdir=f / "releases", err=io.StringIO())
            self.assertEqual(code, 0)
            self.assertIn("Job revision", text)
            self.assertIn("Role: Team lead", text)

    def test_publish_refuses_when_a_source_drifted(self):
        with example_factory() as f:
            rev = built(f)
            p = f / "team" / "docs" / "dev-process.md"
            p.write_text(p.read_text() + "\nA change after the model was written.\n")
            code, msgs = publish(f, test_cmd=NOT_TESTS)
            self.assertNotEqual(code, 0)
            self.assertFalse((f / "releases" / rev).exists())

    def test_publish_refuses_when_out_is_stale(self):
        with example_factory() as f:
            rev = built(f)
            (f / "out" / "docs" / "guide.md").write_text("edited by hand\n")
            code, msgs = publish(f, test_cmd=NOT_TESTS)
            self.assertNotEqual(code, 0)
            self.assertTrue(any("differs" in m or "out/" in m for m in msgs), msgs)

    def test_publish_refuses_when_the_tests_fail(self):
        with example_factory() as f:
            rev = built(f)
            code, msgs = publish(f, test_cmd=["python3", "-c", "raise SystemExit(1)"])
            self.assertNotEqual(code, 0)
            self.assertFalse((f / "releases" / rev).exists())

    def test_load_with_no_release_says_so(self):
        with example_factory() as f:
            built(f)
            code, text = loader.serve("lead", factory=f, rdir=f / "releases", err=io.StringIO())
            self.assertEqual(code, 3)
            self.assertEqual(text, "")


if __name__ == "__main__":
    unittest.main()
