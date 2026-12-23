"""The bundled example model: valid, deterministic, labelled, and complete enough to learn from.
Everything here runs against tests/fixtures/example (a copy of the shipped example), so a team that replaces
model/ with its own model still passes this file."""
import json
import re
import unittest
from pathlib import Path

from lib import guard, loader, pages, sheets, validate
from lib.build import make_tree
from lib.model import BASIS, by_id
from tests.helpers import EXAMPLE, example_factory, load_model


class ExampleModel(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cm = example_factory()
        cls.f = cm.__enter__()
        cls.addClassCleanup(cm.__exit__, None, None, None)
        cls.m = load_model(cls.f)

    def test_model_is_valid(self):
        m = self.m
        errs = (validate.validate(m) + guard.shared_root_errors(m) + guard.identity_errors(m)
                + guard.unknown_id_errors(m) + sheets.errors(m))
        self.assertEqual(errs, [])

    def test_it_is_a_handful_of_each_kind_of_thing(self):
        m = self.m
        self.assertGreaterEqual(len(m["lane"]), 2)
        self.assertIn("qa", [l["id"] for l in m["lane"]])
        self.assertGreaterEqual(len(m["rule"]), 5)
        self.assertGreaterEqual(len(m["gate"]), 3)
        self.assertGreaterEqual(len(m["handoff"]), 2)
        self.assertGreaterEqual(len(m["conflict"]), 2)
        self.assertGreaterEqual(len(m["gap"]), 3)
        self.assertTrue(m["bypass"])
        kinds = {o["kind"] for g in m["gate"] for o in g.get("outcome", [])}
        self.assertTrue({"PASS", "FAIL-defect", "BLOCKED", "RETRY", "WAIVE", "BYPASS", "ERROR"} <= kinds, kinds)

    def test_the_qa_lane_has_a_scripted_gate_that_names_its_exit_codes(self):
        m = self.m
        stages = by_id(m["stage"])
        scripted = [g for g in m["gate"] if g["kind"] == "scripted" and stages[g["stage"]]["lane"] == "qa"]
        self.assertTrue(scripted)
        self.assertEqual(scripted[0]["exit_codes"], [0, 1, 2])

    def test_every_rule_stage_gate_and_handoff_carries_a_basis(self):
        for key in ("rule", "stage", "gate", "handoff"):
            for x in self.m[key]:
                self.assertIn(x.get("basis"), BASIS, "%s %s" % (key, x["id"]))

    def test_all_three_kinds_of_content_are_present(self):
        used = {x["basis"] for key in ("rule", "stage") for x in self.m[key]}
        self.assertEqual(used, {"observed", "default", "proposed"})

    def test_a_proposal_does_not_claim_to_be_practice(self):
        for r in self.m["rule"]:
            if r["basis"] == "proposed":
                self.assertTrue(r["cite"].startswith("ex-proposals"), r["id"])
            if r["basis"] == "default":
                self.assertTrue(r["cite"].startswith("ex-defaults"), r["id"])

    def test_the_open_gaps_are_visible(self):
        gaps = by_id(self.m["gap"])
        for gid in ("G2", "G3"):
            self.assertIn(gid, gaps)
        tree, _, errs = make_tree(self.f)
        self.assertEqual(errs, [])
        for gid in ("G2", "G3"):
            self.assertIn(gid, tree["docs/gaps.md"])


class ExampleBuild(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cm = example_factory()
        cls.f = cm.__enter__()
        cls.addClassCleanup(cm.__exit__, None, None, None)
        cls.m = load_model(cls.f)

    def test_two_builds_are_identical_bytes(self):
        a, rev_a, errs_a = make_tree(self.f)
        b, rev_b, errs_b = make_tree(self.f)
        self.assertEqual((errs_a, errs_b), ([], []))
        self.assertEqual(rev_a, rev_b)
        self.assertEqual(a, b)

    def test_every_role_has_an_agent_file_under_the_size_limit(self):
        tree, _, _ = make_tree(self.f)
        for r in self.m["role"]:
            text = tree["agent/%s.txt" % r["id"]]
            self.assertLess(len(text.encode("utf-8")), 32000, r["id"])

    def test_the_basis_label_shows_in_pages_agent_text_and_rules_json(self):
        tree, _, _ = make_tree(self.f)
        self.assertIn("[observed practice]", tree["docs/guide.md"])
        self.assertIn("[configurable default]", tree["docs/guide.md"])
        self.assertIn("[proposed improvement]", tree["docs/guide.md"])
        self.assertIn("[observed practice]", tree["agent/lead.txt"])
        rules = json.loads(tree["agent/rules.json"])["rules"]
        self.assertEqual({r["basis"] for r in rules}, {"observed", "default", "proposed"})

    def test_the_loader_prints_the_basis_of_a_rule(self):
        tree, _, _ = make_tree(self.f)
        rules = json.loads(tree["agent/rules.json"])["rules"]
        text = loader._rule_block(next(r for r in rules if r["basis"] == "proposed"))
        self.assertIn("Basis: proposed improvement", text)

    def test_the_page_title_comes_from_the_config(self):
        tree, _, _ = make_tree(self.f)
        self.assertIn("Example team factory guide", tree["docs/guide.md"])

    def test_an_open_conflict_marks_its_rule(self):
        tree, _, _ = make_tree(self.f)
        rules = {r["id"]: r for r in json.loads(tree["agent/rules.json"])["rules"]}
        self.assertEqual([u["id"] for u in rules["r.review-count"]["undecided"]], ["c1"])
        self.assertIn("[undecided c1]", loader._rule_block(rules["r.review-count"]))
        self.assertEqual(rules["r.one-verdict"]["undecided"], [])


class ExampleReadme(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.text = (EXAMPLE / "README.md").read_text(encoding="utf-8")

    def test_it_explains_the_three_kinds(self):
        for word in ("observed practice", "configurable default", "proposed improvement"):
            self.assertIn(word, self.text)

    def test_it_lists_the_open_gaps(self):
        for gid in ("G2", "G3"):
            self.assertIn(gid, self.text)

    def test_every_command_it_names_exists(self):
        for cmd in sorted(set(re.findall(r"`\./(\w+)", self.text))):
            self.assertTrue((EXAMPLE.parents[2] / cmd).is_file(), cmd)


if __name__ == "__main__":
    unittest.main()
