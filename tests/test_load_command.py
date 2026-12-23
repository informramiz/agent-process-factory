"""The `load` command the generated role texts tell a reader to run comes from the config (default `./load`), and
it runs. Self-contained: a small model of its own in a temporary working copy, nothing of the model of this checkout."""
import json
import re
import subprocess
import unittest

from lib import config
from lib.build import make_tree, write_tree
from lib.publish import publish
from tests.helpers import STAND_IN
from tests.test_second_model import NOT_TESTS, second_factory

LINE = re.compile(r"^\s*(\S+) --rev <rev> --rules <id>,<id>", re.M)


def set_command(f, command):
    """Write the load_command setting of the copy's config (None removes it, so the engine default applies)."""
    text = re.sub(r"^load_command = .*\n", "", (f / "factory.toml").read_text(), flags=re.M)
    if command is not None:
        text = text.replace("[project]\n", '[project]\nload_command = "%s"\n' % command, 1)
    (f / "factory.toml").write_text(text)


class EmittedLoadCommand(unittest.TestCase):
    def test_the_default_command_is_in_every_agent_text_and_it_executes(self):
        with second_factory() as f:
            set_command(f, None)  # the engine default, nothing set
            self.assertEqual(config.load_command(f), "./load")
            tree, rev, errs = make_tree(f)
            self.assertEqual(errs, [])
            write_tree(tree, f / "out")
            code, msgs = publish(f, checker=STAND_IN, test_cmd=NOT_TESTS)
            self.assertEqual(code, 0, msgs)
            seen = 0
            for name, text in sorted(tree.items()):
                if name.startswith("agent/") and name.endswith(".txt"):
                    for cmd in LINE.findall(text):
                        self.assertEqual(cmd, "./load", name)
                        seen += 1
            self.assertGreater(seen, 0, "no role text prints the load command")
            rules = json.loads(tree["agent/rules.json"])["rules"]
            r = subprocess.run(["./load", "--rev", rev, "--rules", rules[0]["id"]], cwd=str(f), capture_output=True,
                               text=True, timeout=120)
            self.assertEqual(r.returncode, 0, r.stderr)
            self.assertIn(rules[0]["id"], r.stdout)

    def test_the_command_is_a_setting_not_a_constant(self):
        with second_factory() as f:
            set_command(f, "tools/run-load")
            self.assertEqual(config.load_command(f), "tools/run-load")
            tree, _, errs = make_tree(f)
            self.assertEqual(errs, [])
            lines = [c for n, t in tree.items() if n.startswith("agent/") and n.endswith(".txt") for c in LINE.findall(t)]
            self.assertTrue(lines)
            self.assertEqual(set(lines), {"tools/run-load"})


if __name__ == "__main__":
    unittest.main()
