"""factory.toml and its environment overrides (lib/config.py)."""
import os
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from lib import config, validate
from lib.model import load
from tests.helpers import example_factory, load_model


def write(path, text):
    Path(path).write_text(text, encoding="utf-8")
    return Path(path)


class Config(unittest.TestCase):
    def test_no_file_means_defaults_and_nothing_machine_specific(self):
        with tempfile.TemporaryDirectory() as td, mock.patch.dict(os.environ, {"FACTORY_CONFIG": str(Path(td) / "none.toml")}):
            cfg = config.load()
            self.assertEqual(cfg["roots"]["file"], {})
            self.assertFalse(cfg["schema"]["require_basis"])

    def test_an_unknown_section_or_key_is_refused(self):
        with tempfile.TemporaryDirectory() as td:
            for text, word in (("[nope]\na = 1\n", "section"), ("[project]\nnaem = \"x\"\n", "key")):
                p = write(Path(td) / "c.toml", text)
                with mock.patch.dict(os.environ, {"FACTORY_CONFIG": str(p)}):
                    with self.assertRaises(ValueError) as cm:
                        config.load()
                    self.assertIn(word, str(cm.exception))

    def test_a_relative_path_is_relative_to_the_config_file(self):
        with tempfile.TemporaryDirectory() as td:
            f = Path(td) / "factory"
            f.mkdir()
            write(f / "factory.toml", "[roots.file]\nteam = \"docs-here\"\n")
            with mock.patch.dict(os.environ, {}, clear=False):
                os.environ.pop("FACTORY_CONFIG", None)
                os.environ.pop("FACTORY_ROOT_TEAM", None)
                self.assertEqual(config.file_root_path("team", f), f / "docs-here")

    def test_the_environment_beats_the_file(self):
        with mock.patch.dict(os.environ, {"FACTORY_ROOT_TEAM": "/somewhere/else"}):
            self.assertEqual(config.file_root_path("team"), Path("/somewhere/else"))

    def test_the_env_name_of_a_root_id(self):
        self.assertEqual(config.env_name("my-docs.v2"), "FACTORY_ROOT_MY_DOCS_V2")

    def test_a_file_root_with_no_folder_is_an_error_not_a_guess(self):
        with self.assertRaises(ValueError) as cm:
            config.file_root_path("not-configured-anywhere")
        self.assertIn("FACTORY_ROOT_NOT_CONFIGURED_ANYWHERE", str(cm.exception))

    def test_a_git_root_folder_is_env_then_git_dirs_then_base_and_dir(self):
        root = {"id": "code", "kind": "git", "dir": "repo"}
        with tempfile.TemporaryDirectory() as td:
            f = Path(td)
            write(f / "factory.toml", "[roots]\ngit_base = \"base\"\n[roots.git_dirs]\ncode = \"moved\"\n")
            with mock.patch.dict(os.environ, {"FACTORY_CONFIG": str(f / "factory.toml")}):
                for k in ("FACTORY_SRC_ROOT", "FACTORY_ROOT_CODE"):
                    os.environ.pop(k, None)
                self.assertEqual(config.git_root_path(root), f / "moved")
                os.environ["FACTORY_ROOT_CODE"] = "/env/code"
                self.assertEqual(config.git_root_path(root), Path("/env/code"))
            write(f / "factory.toml", "[roots]\ngit_base = \"base\"\n")
            with mock.patch.dict(os.environ, {"FACTORY_CONFIG": str(f / "factory.toml")}):
                os.environ.pop("FACTORY_ROOT_CODE", None)
                os.environ.pop("FACTORY_SRC_ROOT", None)
                self.assertEqual(config.git_root_path(root), f / "base" / "repo")
                os.environ["FACTORY_SRC_ROOT"] = "/env/src"
                self.assertEqual(config.git_root_path(root), Path("/env/src/repo"))

    def test_roots_env_hands_a_copy_of_the_factory_the_same_folders(self):
        with example_factory() as f:
            env = config.roots_env(load_model(f)["root"])
            self.assertEqual(Path(env["FACTORY_ROOT_TEAM"]), config.file_root_path("team"))
            self.assertIn("FACTORY_SRC_ROOT", env)

    def test_a_custom_env_name_of_a_root_is_honoured(self):
        with tempfile.TemporaryDirectory() as td:
            write(Path(td) / "factory.toml", "[roots.env]\nteam = \"MY_TEAM_DOCS\"\n[roots.file]\nteam = \"x\"\n")
            with mock.patch.dict(os.environ, {"FACTORY_CONFIG": str(Path(td) / "factory.toml"), "MY_TEAM_DOCS": "/custom"}):
                os.environ.pop("FACTORY_ROOT_TEAM", None)
                self.assertEqual(config.file_root_path("team"), Path("/custom"))


class RequireBasis(unittest.TestCase):
    """About the bundled example (tests/fixtures/example), which requires a basis label on every item."""

    def test_the_example_requires_it_and_a_missing_label_is_a_finding(self):
        with example_factory() as f:
            self.assertTrue(config.require_basis())
            m = load_model(f)
            m["rule"][0].pop("basis")
            self.assertTrue(any(i.startswith("basis-missing:") for i in validate.validate(m)))

    def test_an_unknown_label_is_a_finding(self):
        with example_factory() as f:
            m = load_model(f)
            m["stage"][0]["basis"] = "rumour"
            self.assertTrue(any(i.startswith("basis-unknown:") for i in validate.validate(m)))

    def test_a_default_that_cites_observed_practice_is_a_finding(self):
        with example_factory() as f:
            m = load_model(f)
            self.assertEqual(m["default_sources"], ["ex-defaults"])
            rule = next(r for r in m["rule"] if r["basis"] == "default")
            rule["cite"] = "ex-release:3"
            self.assertTrue(any(i.startswith("basis-default-source:") for i in validate.validate(m)))

    def test_without_require_basis_the_label_is_optional_but_still_checked(self):
        with example_factory() as f, tempfile.TemporaryDirectory() as td:
            p = write(Path(td) / "c.toml", "[schema]\nrequire_basis = false\n")
            m = load_model(f)
            with mock.patch.dict(os.environ, {"FACTORY_CONFIG": str(p)}):
                m["rule"][0].pop("basis")
                self.assertEqual([i for i in validate.validate(m) if i.startswith("basis")], [])
                m["rule"][1]["basis"] = "rumour"
                self.assertTrue(any(i.startswith("basis-unknown:") for i in validate.validate(m)))


class Roots(unittest.TestCase):
    def test_the_example_reads_only_its_own_folder(self):
        with example_factory() as f:
            m = load_model(f)
            self.assertEqual([r["kind"] for r in m["root"]], ["file"])
            self.assertTrue((f / "team" / "docs").is_dir())

    def test_a_copy_of_the_factory_reads_its_own_documents(self):
        with example_factory() as f:
            self.assertEqual(config.file_root_path("team", f), f / "team")
            self.assertEqual(len(load(f / "model")["source"]), 6)


class FrozenConfig(unittest.TestCase):
    """The settings in force are part of the revision, whatever file they come from."""

    def test_no_config_file_gives_other_bytes_and_so_another_revision(self):
        from lib.common import revision
        with example_factory() as f:
            same = revision(f / "model", f)
            with mock.patch.dict(os.environ, {"FACTORY_CONFIG": os.devnull}):
                other = revision(f / "model", f)
            self.assertNotEqual(same, other)
            self.assertEqual(revision(f / "model", f), same)

    def test_a_comment_in_the_config_does_not_change_the_revision_but_a_setting_does(self):
        from lib.common import revision
        with example_factory() as f:
            base = revision(f / "model", f)
            text = (f / "factory.toml").read_text()
            (f / "factory.toml").write_text("# a comment\n" + text)
            self.assertEqual(revision(f / "model", f), base)
            (f / "factory.toml").write_text(text.replace("Example team factory", "Another name"))
            self.assertNotEqual(revision(f / "model", f), base)

    def test_a_snapshot_keeps_the_config_in_force_as_its_own_factory_toml(self):
        from lib.common import take_snapshot
        with example_factory() as f, tempfile.TemporaryDirectory() as td:
            ext = write(Path(td) / "elsewhere.toml", "[project]\nname = \"Elsewhere\"\n")
            with mock.patch.dict(os.environ, {"FACTORY_CONFIG": str(ext)}):
                snap = take_snapshot(f, Path(td) / "snap")
            self.assertEqual((snap / "factory.toml").read_bytes(), ext.read_bytes())
            self.assertNotEqual((snap / "factory.toml").read_bytes(), (f / "factory.toml").read_bytes())


if __name__ == "__main__":
    unittest.main()
