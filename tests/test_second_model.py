"""A second, minimal and different model, built, checked and published end to end by this engine. A team that
replaces the example with its own model must be able to do the same, so nothing here depends on the model of this
checkout. The engine and a config of its own go into a temporary working copy."""
import contextlib
import hashlib
import importlib
import io
import os
import shutil
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from lib import check as C
from lib import loader
from lib.build import make_tree, write_tree
from lib.publish import publish
from tests.helpers import FACTORY

NOT_TESTS = ["python3", "-c", "pass"]
DOC = "A release needs a signed-off ticket.\nThe owner signs off the ticket.\n"

FILES = {
    "factory.toml": '[project]\nname = "Second model"\nabout = "How a very small team ships"\nload_command = "./load"\n\n'
                    '[roots.file]\ndocs = "docs"\n\n[guard]\nshared_roots = ["docs"]\n\n[schema]\nrequire_basis = false\n',
    "model/roles.toml": '[[role]]\nid = "owner"\nname = "Owner"\ndoes = "Signs off tickets."\ncite = "doc:2"\n',
    "model/lanes.toml": '[[lane]]\nid = "ship"\nname = "Ship"\norder = 1\nmodelled = true\n',
    "model/conflicts.toml": "",
    "model/gaps.toml": "",
    "model/qa.toml": '''[[terminal]]
id = "t.done"
name = "The release is out"
cite = "doc:1"

[[terminal]]
id = "t.stopped"
name = "Nothing is released"
cite = "doc:1"

[[stage]]
id = "s.signoff"
lane = "ship"
order = 1
name = "The owner signs off the ticket"
owner = "owner"
inputs = ["a ticket"]
outputs = ["a signed-off ticket, or a refusal"]
cite = "doc:2"
entry = true
gate = "g.signoff"

[[gate]]
id = "g.signoff"
stage = "s.signoff"
name = "Sign-off"
kind = "rule-only"
cite = "doc:1-2"

  [[gate.outcome]]
  id = "o.signed"
  label = "signed off: the release goes out"
  kind = "PASS"
  to = "t.done"
  cite = "doc:2"

  [[gate.outcome]]
  id = "o.refused"
  label = "not signed off: nothing is released"
  kind = "FAIL-nodefect"
  to = "t.stopped"
  cite = "doc:1"
''',
    "model/rules.toml": '''[[rule]]
id = "r.ticket"
title = "A release needs a signed-off ticket"
text = "A release needs a signed-off ticket."
owner = "model-owned"
cite = "doc:1"
roles = ["owner"]
lanes = ["ship"]
enforcement = { kind = "human", by = "the owner, in the ticket" }
''',
}


def write_model(f):
    for rel, text in FILES.items():
        p = f / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(text, encoding="utf-8")
    (f / "docs").mkdir()
    (f / "docs" / "process.md").write_text(DOC, encoding="utf-8")
    digest = hashlib.sha256(DOC.encode()).hexdigest()
    (f / "model" / "sources.toml").write_text(
        '[[root]]\nid = "docs"\nkind = "file"\n\n[[discover]]\nroot = "docs"\nglobs = ["*.md"]\n\n'
        '[[source]]\nid = "doc"\nroot = "docs"\npath = "process.md"\nsha256 = "%s"\n' % digest, encoding="utf-8")


def engine(f):
    ignore = shutil.ignore_patterns("__pycache__", "*.pyc")
    for d in ("lib", "hooks"):
        if (FACTORY / d).is_dir():
            shutil.copytree(FACTORY / d, f / d, ignore=ignore)
    for n in ("build", "check", "publish", "load", "baseline"):
        if (FACTORY / n).is_file():
            shutil.copy2(FACTORY / n, f / n)


@contextlib.contextmanager
def second_factory():
    from lib import guard  # it reads the guard lists of the config in force at import time
    with tempfile.TemporaryDirectory() as td:
        f = Path(td) / "factory"
        f.mkdir()
        engine(f)
        write_model(f)
        env = {k: v for k, v in os.environ.items() if not k.startswith("FACTORY_")}
        env["FACTORY_CONFIG"] = str(f / "factory.toml")
        try:
            with mock.patch.dict(os.environ, env, clear=True):
                importlib.reload(guard)
                yield f
        finally:
            importlib.reload(guard)


class SecondModel(unittest.TestCase):
    def test_it_builds_checks_publishes_and_loads_end_to_end(self):
        with second_factory() as f:
            tree, rev, errs = make_tree(f)
            self.assertEqual(errs, [])
            write_tree(tree, f / "out")
            self.assertIn("Second model guide", tree["docs/guide.md"])
            self.assertEqual(make_tree(f)[0], tree)  # same input, same bytes

            out = io.StringIO()
            with contextlib.redirect_stdout(out):
                code = C.main([], factory=f)
            self.assertEqual(code, 0, out.getvalue())

            code, msgs = publish(f, test_cmd=NOT_TESTS)
            self.assertEqual(code, 0, msgs)
            self.assertTrue((f / "releases" / rev / "RELEASE.json").is_file())

            code, text = loader.serve("owner", factory=f, rdir=f / "releases", err=io.StringIO())
            self.assertEqual(code, 0)
            self.assertIn("Role: Owner", text)
            self.assertIn("Job revision", text)

    def test_a_changed_document_is_drift_and_a_published_release_is_not_affected(self):
        with second_factory() as f:
            tree, rev, errs = make_tree(f)
            write_tree(tree, f / "out")
            (f / "docs" / "process.md").write_text(DOC + "A new line.\n")
            out = io.StringIO()
            with contextlib.redirect_stdout(out):
                code = C.main([], factory=f)
            self.assertEqual(code, 1, out.getvalue())
            code, msgs = publish(f, test_cmd=NOT_TESTS)
            self.assertNotEqual(code, 0)
            self.assertFalse((f / "releases" / rev).exists())

    def test_a_rule_that_contradicts_its_line_stops_the_check(self):
        with second_factory() as f:
            rules = (f / "model" / "rules.toml").read_text().replace("needs a signed-off", "never needs a signed-off")
            (f / "model" / "rules.toml").write_text(rules)
            tree, rev, errs = make_tree(f)
            self.assertEqual(errs, [])
            write_tree(tree, f / "out")
            out = io.StringIO()
            with contextlib.redirect_stdout(out):
                code = C.main([], factory=f)
            self.assertEqual(code, 1, out.getvalue())
            self.assertIn("grounding: r.ticket", out.getvalue())

    def test_a_cite_past_the_end_of_its_file_stops_the_check(self):
        with second_factory() as f:
            rules = (f / "model" / "rules.toml").read_text().replace('cite = "doc:1"', 'cite = "doc:9999"')
            (f / "model" / "rules.toml").write_text(rules)
            tree, rev, errs = make_tree(f)
            write_tree(tree, f / "out")
            out = io.StringIO()
            with contextlib.redirect_stdout(out):
                code = C.main([], factory=f)
            self.assertEqual(code, 1, out.getvalue())
            self.assertIn("cite-range: doc:9999", out.getvalue())


if __name__ == "__main__":
    unittest.main()
