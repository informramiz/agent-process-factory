"""Every rule that names a role is reachable from that role's agent file: listed by title there (cross-lane
and lane-less rules), or covered by a single-lane summary line whose exact command (`load --role R --lane L`)
serves it. The loader serves the same id, title and [undecided cN] / [hdr] marks as the agent file prints."""
import json
import re
import unittest

from lib import config, loader, pages
from lib.model import open_conflicts_by_rule
from tests.helpers import real_model

SUMMARY = re.compile(r"^\[([^\]+]+)\] (\d+) rules: (\S+) --rev <rev> --role (\S+) --lane (\S+)$")


def served_ids(rules, role, lane):
    """What `load --role role --lane lane` serves (same filter as loader.serve_rules)."""
    return {r["id"] for r in rules if lane in r["lanes"] and role in r["roles"]}


class Reachability(unittest.TestCase):
    def test_every_role_rule_is_listed_or_served_by_its_lane_command(self):
        m = real_model()
        rules = json.loads(pages.rules_json(m, "r0"))["rules"]
        seen = 0
        for role in m["role"]:
            lines = pages._rule_index(m, role)
            covered = set()
            for ln in lines:
                s = SUMMARY.match(ln)
                if s:
                    g, n, cmd, r, lane = s.groups()
                    self.assertEqual(cmd, config.load_command(), ln)
                    self.assertEqual((r, lane), (role["id"], g), ln)
                    ids = served_ids(rules, role["id"], lane)
                    self.assertTrue(int(n) <= len(ids), ln)
                    covered |= {i for i in ids if len(next(x for x in rules if x["id"] == i)["lanes"]) == 1}
            for r in m["rule"]:
                if role["id"] not in r.get("roles", []):
                    continue
                short = r["id"].removeprefix("r.")
                listed = any(l.startswith(short + " ") for l in lines)
                with self.subTest(role=role["id"], rule=r["id"]):
                    self.assertTrue(listed != (r["id"] in covered), "listed=%s covered=%s" % (listed, r["id"] in covered))
                    seen += 1
            for r in m["rule"]:  # cross-lane and lane-less are always listed in full
                if role["id"] in r.get("roles", []) and len(r.get("lanes", [])) != 1:
                    self.assertTrue(any(l.startswith(r["id"].removeprefix("r.") + " ") for l in lines), r["id"])
        if any(r.get("roles") for r in m["rule"]):  # a model whose rules name no role has nothing to reach
            self.assertTrue(seen)

    def test_summary_counts_match_the_lane_load(self):
        m = real_model()
        rules = json.loads(pages.rules_json(m, "r0"))["rules"]
        for role in m["role"]:
            for ln in pages._rule_index(m, role):
                s = SUMMARY.match(ln)
                if s:
                    g, n, _, _, lane = s.groups()
                    single = [x for x in served_ids(rules, role["id"], lane)
                              if len(next(y for y in rules if y["id"] == x)["lanes"]) == 1]
                    self.assertEqual(int(n), len(single), ln)

    def test_loader_block_carries_the_same_marks_as_the_index(self):
        m = real_model()
        rules = {r["id"]: r for r in json.loads(pages.rules_json(m, "r0"))["rules"]}
        openc = open_conflicts_by_rule(m)
        for r in m["rule"]:  # the marks are whatever this model has (none is a valid case)
            head = loader._rule_block(rules[r["id"]]).split("\n")[0]
            want = "%s%s%s  %s" % (r["id"], pages._undecided_mark(openc, r["id"]), pages._hdr_mark(r), r["title"])
            self.assertEqual(head, want)


if __name__ == "__main__":
    unittest.main()
