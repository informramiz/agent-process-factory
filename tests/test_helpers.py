"""The test helper's working copy never reaches the live documents, whatever form the config gives a root in."""
import os
import shutil
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from lib import config
from tests import helpers as H


class TempFactoryStaysInsideItself(unittest.TestCase):
    def test_an_absolute_root_is_copied_into_the_temp_tree_not_onto_the_live_folder(self):
        with tempfile.TemporaryDirectory() as td:
            td = Path(td)
            live = td / "live"
            (live / "docs").mkdir(parents=True)
            (live / "docs" / "a.md").write_text("original\n")
            fake = td / "fake"  # a checkout whose config gives its only root as an absolute path
            shutil.copytree(H.FACTORY / "model", fake / "model")
            shutil.copytree(H.FACTORY / "lib", fake / "lib", ignore=shutil.ignore_patterns("__pycache__"))
            (fake / "factory.toml").write_text('[roots.file]\nteam = "%s"\n\n[guard]\nshared_roots = ["team"]\n' % (live / "docs"))
            with mock.patch.object(H, "FACTORY", fake), mock.patch.object(H, "DOCS", {"team": live / "docs"}), \
                    mock.patch.dict(os.environ, {}):
                os.environ.pop("FACTORY_CONFIG", None)
                f = H.temp_factory(td / "copy")
                root = config.file_root_path("team", f)
            self.assertTrue(Path(os.path.realpath(root)).is_relative_to(os.path.realpath(td / "copy")), root)
            self.assertEqual((root / "a.md").read_text(), "original\n")
            (root / "a.md").write_text("changed in the copy\n")
            self.assertEqual((live / "docs" / "a.md").read_text(), "original\n")


if __name__ == "__main__":
    unittest.main()
