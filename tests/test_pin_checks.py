"""Cites, grounding, path containment, discovery failures, the suite fingerprint and the frozen config.
Generic: runs against any model (tiny models and a temporary working copy)."""
import hashlib
import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from lib import check as C
from lib import grounding as G
from lib import pincheck
from lib.build import make_tree, write_tree
from lib.common import revision, suite_id, take_snapshot
from lib.model import parse_cites
from lib.publish import publish
from tests.helpers import STAND_IN, real_model, temp_factory

NOT_TESTS = ["python3", "-c", "pass"]


def sha(b):
    return hashlib.sha256(b).hexdigest()


def tiny(text, cite, doc=b"A change is reviewed before QA.\n"):
    """A model with one file source and one rule; the reader holds the same bytes the source was pinned on."""
    m = {"root": [{"id": "docs", "kind": "file"}],
         "source": [{"id": "src", "root": "docs", "path": "p.md", "sha256": sha(doc)}],
         "discover": [], "rule": [{"id": "r.x", "text": text, "cite": cite}]}
    return m, {"docs": C.FakeReader({"p.md": doc})}


class Grounding(unittest.TestCase):
    def kinds(self, text, cite="src:1", doc=b"A change is reviewed before QA.\n"):
        m, readers = tiny(text, cite, doc)
        return {(k, s) for k, s, _ in C.run_check(m, readers)}

    def test_a_grounded_rule_gives_no_finding(self):
        self.assertEqual(self.kinds("A change is reviewed before QA."), set())

    def test_before_changed_to_after_is_a_finding(self):
        self.assertIn(("grounding", "r.x"), self.kinds("A change is reviewed after QA."))

    def test_the_ordering_words_are_compared_in_both_directions(self):
        doc = b"A change is merged after the review passes.\n"
        self.assertEqual(self.kinds("A change is merged after the review passes.", doc=doc), set())
        self.assertIn(("grounding", "r.x"), self.kinds("A change is merged before the review passes.", doc=doc))
        for text in ("A build is released prior to the check.", "A build is released following the check."):
            d = b"A build is released following the check.\n" if "prior" in text else b"A build is released prior to the check.\n"
            self.assertIn(("grounding", "r.x"), self.kinds(text, doc=d), text)

    def test_the_ordering_problem_is_named(self):
        got = G.ground("A change is reviewed after QA.", ["A change is reviewed before QA."])
        self.assertEqual([p for _, ps in got for p in ps if p.startswith("order")], ["order after"])

    def test_a_sequence_with_both_words_is_not_one_reversed_claim(self):
        self.assertEqual(G.order_problems("Read the file, then run it first.", [], "Run it after reading, before anything else."), [])

    def test_a_pinned_problem_list_is_accepted_only_for_exactly_that_text(self):
        m, readers = tiny("A change is reviewed after QA.", "src:1")
        good = {"src": b"A change is reviewed before QA.\n"}
        got = pincheck.sentence_problems(m, m["rule"][0], good)
        pin = {"rule": "r.x", "fingerprint": pincheck.rule_fingerprint(m["rule"][0]),
               "sentences": [[o] + ps for o, ps in got]}
        self.assertEqual(pincheck.grounding_findings(m, good, [pin]), [])
        m["rule"][0]["text"] = "A change is reviewed after QA, always."
        self.assertTrue(pincheck.grounding_findings(m, good, [pin]))
        fresh = tiny("A change is reviewed after QA.", "src:1")[0]
        self.assertEqual([(k, r) for k, r, _ in pincheck.grounding_findings(fresh, good, [])], [("grounding", "r.x")])


class CiteRanges(unittest.TestCase):
    def kinds(self, cite, doc=b"one\ntwo\nthree\n"):
        m, readers = tiny("one two three", cite, doc)
        return {(k, s) for k, s, _ in C.run_check(m, readers) if k == "cite-range"}

    def test_a_line_past_the_end_is_a_finding(self):
        self.assertEqual(self.kinds("src:9999"), {("cite-range", "src:9999")})
        self.assertEqual(self.kinds("src:2-4"), {("cite-range", "src:2-4")})

    def test_lines_inside_the_file_are_fine(self):
        self.assertEqual(self.kinds("src:1-3"), set())
        self.assertEqual(self.kinds("src:3"), set())
        self.assertEqual(self.kinds("src:3", doc=b"one\ntwo\nthree"), set())  # no newline at the end

    def test_a_cite_in_any_text_of_the_model_is_checked(self):
        m, readers = tiny("one two three", "src:1")
        m["gap"] = [{"id": "G1", "text": "Nothing says why (src:77).", "cite": "src:1"}]
        self.assertIn(("cite-range", "src:77"), {(k, s) for k, s, _ in C.run_check(m, readers)})

    def test_a_malformed_range_is_an_error(self):
        for bad in ("src:5-3", "src:0", "src:x", "src:", ":4"):
            with self.assertRaises(ValueError, msg=bad):
                parse_cites(bad)
        self.assertEqual(parse_cites("a:1-3, b:5"), [("a", 1, 3), ("b", 5, 5)])
        self.assertIn(("cite-range", "src:5-3"), {(k, s) for k, s, _ in pincheck.cite_range_findings(
            {"rule": [{"text": "see src:5-3"}]}, {"src": b"a\nb\nc\nd\ne\n"})})

    def test_validate_reports_a_malformed_range(self):
        from lib import validate
        m = real_model()
        key = next(k for k in ("stage", "rule", "gate") if m[k] and m[k][0].get("cite"))
        m[key][0]["cite"] = "src:5-3"
        self.assertTrue(any(i.startswith("bad-cite:") for i in validate.validate(m)))


class PathContainment(unittest.TestCase):
    def test_absolute_dotdot_and_symlink_escapes_are_refused(self):
        with tempfile.TemporaryDirectory() as td:
            td = Path(td)
            (td / "root").mkdir()
            (td / "root" / "ok.md").write_text("fine\n")
            (td / "outside.md").write_text("secret\n")
            os.symlink(td / "outside.md", td / "root" / "link.md")
            os.symlink(td, td / "root" / "dirlink")
            rd = C.FileReader(td / "root")
            self.assertEqual(rd.read("ok.md"), b"fine\n")
            for bad in ("../outside.md", str(td / "outside.md"), "link.md", "dirlink/outside.md", "a/../ok.md", "./ok.md", ""):
                with self.assertRaises(C.Unreadable, msg=bad):
                    rd.read(bad)

    def test_validate_refuses_such_a_source_path(self):
        from lib import validate
        for bad in ("/etc/passwd", "../x.md", "a/../x.md", "a//x.md"):
            m = real_model()
            m["source"][0]["path"] = bad
            self.assertTrue(any(i.startswith("source-path:") for i in validate.validate(m)), bad)


class Discovery(unittest.TestCase):
    def test_a_folder_that_cannot_be_listed_is_could_not_check(self):
        def walk(top, followlinks=False, onerror=None):
            onerror(PermissionError(13, "Permission denied", str(top) + "/locked"))
            return iter([(str(top), [], ["a.md"])])

        with tempfile.TemporaryDirectory() as td:
            (Path(td) / "a.md").write_text("x\n")
            rd = C.FileReader(td)
            with mock.patch.object(C.os, "walk", walk):
                with self.assertRaises(C.Unreadable):
                    rd.listing()
                m = {"root": [{"id": "docs", "kind": "file"}], "source": [], "rule": [],
                     "discover": [{"root": "docs", "globs": ["*.md"]}]}
                found = C.run_check(m, {"docs": rd})
            self.assertEqual(C.exit_code(found), C.COULD_NOT)
            self.assertTrue(any(k == "unreadable" and s == "discover:docs" for k, s, _ in found), found)

    def test_a_real_unreadable_folder_is_reported_too(self):
        if os.geteuid() == 0:
            return  # root reads everything; the mocked walk above covers the same branch
        with tempfile.TemporaryDirectory() as td:
            locked = Path(td) / "locked"
            locked.mkdir()
            (locked / "x.md").write_text("x\n")
            locked.chmod(0)
            try:
                with self.assertRaises(C.Unreadable):
                    C.FileReader(td).listing()
            finally:
                locked.chmod(0o700)


def built(td):
    f = temp_factory(td)
    tree, rev, errs = make_tree(f)
    assert not errs, errs
    write_tree(tree, f / "out")
    (f / "tests").mkdir(exist_ok=True)
    (f / "tests" / "test_a.py").write_text("x = 1\n")
    return f, rev


class SuiteFingerprint(unittest.TestCase):
    def test_the_release_certificate_carries_the_suite_fingerprint(self):
        with tempfile.TemporaryDirectory() as td:
            f, rev = built(td)
            code, msgs = publish(f, checker=STAND_IN, test_cmd=NOT_TESTS)
            self.assertEqual(code, 0, msgs)
            rel = json.loads((f / "releases" / rev / "RELEASE.json").read_text())
            self.assertEqual(rel["suite"], suite_id(f))

    def test_a_test_file_changed_during_publish_prevents_activation(self):
        with tempfile.TemporaryDirectory() as td:
            f, rev = built(td)

            def checker(snap):
                (f / "tests" / "test_a.py").write_text("x = 2\n")  # the live checkout moves while publish runs
                return STAND_IN(snap)

            code, msgs = publish(f, checker=checker, test_cmd=NOT_TESTS)
            self.assertEqual(code, 1, msgs)
            self.assertTrue(any("test suite changed" in m for m in msgs), msgs)
            self.assertFalse((f / "releases" / rev).exists())
            self.assertFalse((f / "releases" / "CURRENT").exists())

    def test_a_tampered_suite_fingerprint_breaks_the_release_binding(self):
        from lib import loader
        with tempfile.TemporaryDirectory() as td:
            f, rev = built(td)
            self.assertEqual(publish(f, checker=STAND_IN, test_cmd=NOT_TESTS)[0], 0)
            p = f / "releases" / rev / "RELEASE.json"
            doc = json.loads(p.read_text())
            doc["suite"] = "0" * 64
            p.write_text(json.dumps(doc))
            ok, why, _ = loader.verify(f / "releases" / rev)
            self.assertFalse(ok)
            self.assertIn("binding", why)


class FrozenConfig(unittest.TestCase):
    def test_a_config_from_elsewhere_changes_the_revision_when_it_changes_the_settings(self):
        with tempfile.TemporaryDirectory() as td:
            f = temp_factory(td)
            here = revision(f / "model", f)
            with mock.patch.dict(os.environ, {"FACTORY_CONFIG": os.devnull}):
                nothing = revision(f / "model", f)
            self.assertNotEqual(here, nothing)
            ext = Path(td) / "same-settings.toml"
            ext.write_text("# the same settings, kept elsewhere\n" + (f / "factory.toml").read_text())
            with mock.patch.dict(os.environ, {"FACTORY_CONFIG": str(ext)}):
                self.assertEqual(revision(f / "model", f), here)

    def test_publish_hands_every_phase_the_one_snapshot_config(self):
        with tempfile.TemporaryDirectory() as td:
            f, rev = built(td)
            ext = Path(td) / "same-settings.toml"
            ext.write_text("# kept elsewhere\n" + (f / "factory.toml").read_text())
            seen = {}

            def checker(snap):
                seen["env"] = os.environ.get("FACTORY_CONFIG")
                seen["bytes"] = (Path(snap) / "factory.toml").read_bytes()
                return STAND_IN(snap)

            with mock.patch.dict(os.environ, {"FACTORY_CONFIG": str(ext)}):
                code, msgs = publish(f, checker=checker, test_cmd=NOT_TESTS)
            self.assertEqual(code, 0, msgs)
            self.assertIsNone(seen["env"])  # the phase reads the snapshot's own factory.toml, not the external file
            self.assertEqual(seen["bytes"], ext.read_bytes())
            self.assertTrue((f / "releases" / rev).is_dir())

    def test_a_snapshot_of_an_external_config_keeps_its_bytes(self):
        with tempfile.TemporaryDirectory() as td:
            f = temp_factory(td)
            ext = Path(td) / "other.toml"
            ext.write_text("[project]\nname = \"Elsewhere\"\n")
            with mock.patch.dict(os.environ, {"FACTORY_CONFIG": str(ext)}):
                snap = take_snapshot(f, Path(td) / "snap")
            self.assertEqual((snap / "factory.toml").read_bytes(), ext.read_bytes())


if __name__ == "__main__":
    unittest.main()
