"""The example gate script does what the model says: it records build and verdict and refuses a second verdict for a build."""
import os
import subprocess
import tempfile
import unittest
from pathlib import Path

from tests.helpers import EXAMPLE

SCRIPT = EXAMPLE / "team" / "scripts" / "qa-gate.sh"


def gate(cwd, *args, records=None):
    env = dict(os.environ)
    env.pop("QA_GATE_RECORDS", None)
    if records:
        env["QA_GATE_RECORDS"] = str(records)
    r = subprocess.run(["sh", str(SCRIPT)] + list(args), cwd=str(cwd), env=env, capture_output=True, text=True, timeout=60)
    return r.returncode, r.stderr


class GateScript(unittest.TestCase):
    def test_exit_codes_and_the_record(self):
        with tempfile.TemporaryDirectory() as td:
            self.assertEqual(gate(td, "b1", "PASS")[0], 0)
            self.assertEqual(gate(td, "b2", "FAIL")[0], 1)
            rec = Path(td) / "qa-records"
            self.assertEqual((rec / "b1").read_text(), "b1\tPASS\n")
            self.assertEqual((rec / "b2").read_text(), "b2\tFAIL\n")

    def test_a_second_verdict_for_the_same_build_is_refused_and_changes_nothing(self):
        with tempfile.TemporaryDirectory() as td:
            self.assertEqual(gate(td, "b1", "FAIL")[0], 1)
            for verdict in ("PASS", "FAIL"):
                code, err = gate(td, "b1", verdict)
                self.assertEqual(code, 2, verdict)
                self.assertIn("already has a verdict", err)
            self.assertEqual((Path(td) / "qa-records" / "b1").read_text(), "b1\tFAIL\n")

    def test_the_build_argument_is_used_not_ignored(self):
        with tempfile.TemporaryDirectory() as td:
            self.assertEqual(gate(td, "b1", "PASS")[0], 0)
            self.assertEqual(gate(td, "b2", "PASS")[0], 0)  # another build still gets its verdict
            self.assertEqual(sorted(p.name for p in (Path(td) / "qa-records").iterdir()), ["b1", "b2"])

    def test_usage_errors_record_nothing(self):
        with tempfile.TemporaryDirectory() as td:
            for args in ((), ("b1",), ("b1", "MAYBE"), ("", "PASS"), ("../x", "PASS"), (".hidden", "PASS"), ("a b", "PASS")):
                self.assertEqual(gate(td, *args)[0], 2, args)
            rec = Path(td) / "qa-records"
            self.assertEqual(list(rec.iterdir()) if rec.exists() else [], [])

    def test_blocked_is_not_a_recorded_verdict(self):
        with tempfile.TemporaryDirectory() as td:
            code, err = gate(td, "b1", "BLOCKED")
            self.assertEqual(code, 2)
            self.assertIn("unknown verdict", err)
            self.assertFalse((Path(td) / "qa-records" / "b1").exists())

    def test_a_record_is_whole_and_leaves_no_temporary_file(self):
        with tempfile.TemporaryDirectory() as td:
            self.assertEqual(gate(td, "b1", "PASS")[0], 0)
            self.assertEqual(gate(td, "b1", "PASS")[0], 2)
            names = sorted(p.name for p in (Path(td) / "qa-records").iterdir())
            self.assertEqual(names, ["b1"])

    def test_a_record_that_cannot_be_written_exits_2_and_records_nothing(self):
        with tempfile.TemporaryDirectory() as td:
            rec = Path(td) / "ro"
            rec.mkdir()
            rec.chmod(0o555)
            try:
                code, err = gate(td, "b1", "PASS", records=rec)
            finally:
                rec.chmod(0o755)
            self.assertEqual(code, 2)
            self.assertEqual(list(rec.iterdir()), [])

    def test_the_record_folder_can_be_chosen(self):
        with tempfile.TemporaryDirectory() as td:
            where = Path(td) / "elsewhere"
            self.assertEqual(gate(td, "b9", "PASS", records=where)[0], 0)
            self.assertTrue((where / "b9").is_file())
            self.assertFalse((Path(td) / "qa-records").exists())


if __name__ == "__main__":
    unittest.main()
