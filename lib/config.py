"""The one config file (factory.toml, next to ./build) and its environment overrides.

Everything that depends on the machine or the team lives here and nowhere else in lib/:
  [project]  name, about: words used in page titles; load_command: the command the generated texts tell a reader to run
  [roots]    git_base: folder that holds the git roots (a git root's `dir` is relative to it)
             [roots.file]: file root id -> folder; [roots.git_dirs]: git root id -> folder (overrides git_base/dir)
             [roots.env]: root id -> an env var name of your own
             factory_relative: file root ids that publish always hands to its snapshot as the folder the config
             gives next to the factory in use, ignoring an inherited variable (the repository that holds the factory)
  [guard]    shared_roots, shared_repos, repo_owners, repo_name_patterns, origin_tag_patterns, no_baseline_roots
  [schema]   require_basis: every rule and stage must carry a `basis` label

Relative paths are relative to the folder of factory.toml; `~` is expanded.
Env overrides, strongest first: FACTORY_ROOT_<ID> (id upper-cased, '-' becomes '_') for one root,
the names in [roots.env], FACTORY_SRC_ROOT for git_base, FACTORY_CONFIG for the file itself.
A missing config file means all defaults (nothing machine-specific is assumed)."""
import os
import tomllib
from pathlib import Path

FACTORY = Path(__file__).resolve().parents[1]

DEFAULTS = {
    "project": {"name": "Factory", "about": "How the work is built, tested and released", "load_command": "./load"},
    "roots": {"git_base": "..", "file": {}, "git_dirs": {}, "env": {}, "factory_relative": []},
    "guard": {"shared_roots": [], "shared_repos": [], "repo_owners": [], "repo_name_patterns": [],
              "origin_tag_patterns": [], "no_baseline_roots": [],
              "role_words": ["QA", "UI", "UX", "AI", "CI", "PR", "OS", "SDK", "API", "APK", "AAB", "IPA", "OK", "ID",
                             "URL", "KIT", "ZIP", "PDF", "GIF", "CSV", "JSON"]},
    "schema": {"require_basis": False},
}


class Settings:
    """One resolved view of the configuration: the parsed settings, the folder of the config file the relative paths
    are relative to, and the environment overrides (FACTORY_ROOT_<ID>, the names in [roots.env], FACTORY_SRC_ROOT) in force.
    `live()` reads the process environment and the file now; `freeze()` is the same view kept as plain data, so a
    later change of the file or of the variables does not change it."""

    def __init__(self, cfg, base, environ, raw):
        self.cfg, self.base, self.environ, self.raw = cfg, Path(base), dict(environ), raw

    @classmethod
    def live(cls, factory=None):
        p = config_path(factory)
        cfg = load(factory)
        names = {"FACTORY_SRC_ROOT"} | {k for k in os.environ if k.startswith("FACTORY_ROOT_")}
        names |= {v for v in cfg["roots"]["env"].values() if v}
        environ = {n: os.environ[n] for n in sorted(names) if os.environ.get(n)}
        return cls(cfg, p.parent, environ, p.read_bytes() if p.is_file() else b"")

    def digest(self):
        """sha256 of the effective settings (defaults overlaid with the file), as canonical JSON."""
        import hashlib
        import json
        return hashlib.sha256(json.dumps(self.cfg, sort_keys=True, separators=(",", ":")).encode()).hexdigest()

    def resolve(self, value):
        """A relative path is relative to the folder of the config file; `~` is expanded."""
        p = Path(os.path.expanduser(str(value)))
        return p if p.is_absolute() else Path(os.path.normpath(self.base / p))

    def _env(self, root_id):
        for name in (env_name(root_id), self.cfg["roots"]["env"].get(root_id)):
            if name and self.environ.get(name):
                return Path(self.environ[name])
        return None

    def git_base(self):
        env = self.environ.get("FACTORY_SRC_ROOT")
        return Path(env) if env else self.resolve(self.cfg["roots"]["git_base"])

    def git_root_path(self, root):
        """Folder of a git root: env, then [roots.git_dirs], then git_base / the model's `dir`. A model `dir` must
        stay inside git_base (no absolute path, no `..`, no symlink that leaves it): another place is chosen with
        an explicit override, never by the model."""
        got = self._env(root["id"])
        if got:
            return got
        if root["id"] in self.cfg["roots"]["git_dirs"]:
            return self.resolve(self.cfg["roots"]["git_dirs"][root["id"]])
        base = self.git_base()
        path = base / root["dir"]
        try:
            inside = os.path.realpath(path).startswith(os.path.realpath(base).rstrip(os.sep) + os.sep) or \
                os.path.realpath(path) == os.path.realpath(base)
        except (OSError, ValueError):
            inside = False
        if not inside:
            raise ValueError("git root %r: dir %r resolves outside git_base; set FACTORY_ROOT_%s or [roots.git_dirs] to "
                             "select another folder" % (root["id"], root["dir"], env_name(root["id"])[len("FACTORY_ROOT_"):]))
        return path

    def file_root_path(self, root_id):
        """Folder of a file root: env, then [roots.file]. A file root with no folder is an error, not a guess."""
        got = self._env(root_id)
        if got:
            return got
        if root_id in self.cfg["roots"]["file"]:
            return self.resolve(self.cfg["roots"]["file"][root_id])
        raise ValueError("no folder for file root %r: set [roots.file] %s in factory.toml or %s"
                         % (root_id, root_id, env_name(root_id)))

    def roots_env(self, model_roots):
        """Env that makes a copy of the factory (a snapshot, a test copy) read the very same folders: git_base
        and one FACTORY_ROOT_<ID> per root, resolved here against this view."""
        cfg = self.cfg
        env = {"FACTORY_SRC_ROOT": str(self.git_base())}
        for r in model_roots:
            try:
                if r["kind"] == "git":
                    if r["id"] in cfg["roots"]["git_dirs"] or self._env(r["id"]):  # else git_base + dir already says it
                        env[env_name(r["id"])] = str(self.git_root_path(r))
                else:  # the name the config lists for this root (it stays the one in use), else FACTORY_ROOT_<ID>
                    if r["id"] in cfg["roots"]["factory_relative"] and r["id"] in cfg["roots"]["file"]:
                        path = self.resolve(cfg["roots"]["file"][r["id"]])  # follows the factory in use, never an inherited variable
                    else:
                        path = self.file_root_path(r["id"])
                    env[cfg["roots"]["env"].get(r["id"]) or env_name(r["id"])] = str(path)
            except ValueError:
                pass  # a root with no folder (or a git dir outside git_base) is reported by the check, not here
        return env

    def override_names(self):
        """Every environment variable name that selects a root or the git base in this view."""
        return set(self.environ) | {"FACTORY_SRC_ROOT"} | {env_name(r) for r in _root_ids(self.cfg)} \
            | {k for k in os.environ if k.startswith("FACTORY_ROOT_")} | {v for v in self.cfg["roots"]["env"].values() if v}

    def fingerprint(self):
        """What must not move while one run uses a frozen view: the settings and every resolved override."""
        import json
        return json.dumps([self.digest(), str(self.base), sorted(self.environ.items())], sort_keys=True)


def _root_ids(cfg):
    r = cfg["roots"]
    return set(r["file"]) | set(r["git_dirs"]) | set(r["env"]) | set(r["factory_relative"])


def freeze(factory=None):
    """The configuration in force right now, as data that never changes afterwards (see Settings)."""
    return Settings.live(factory)


def digest(factory=None, settings=None):
    """sha256 of the effective config (defaults overlaid with the file in use), as canonical JSON. Two
    configs that give the same settings have the same digest; FACTORY_CONFIG=/dev/null does not equal the file.
    With `settings` (a frozen view) the digest is of that view, whatever the file or the environment say now."""
    return (settings or Settings.live(factory)).digest()


def config_bytes(factory=None):
    """The bytes of the config file in use (empty when there is none): what a snapshot keeps as its own factory.toml."""
    p = config_path(factory)
    return p.read_bytes() if p.is_file() else b""


def load_command(factory=None):
    return load(factory)["project"]["load_command"]


def config_path(factory=None):
    env = os.environ.get("FACTORY_CONFIG")
    return Path(env) if env else Path(factory or FACTORY) / "factory.toml"


def load(factory=None):
    """Defaults overlaid with the file. Unknown sections or keys are refused so a typo is not silent."""
    out = {k: (dict(v) if isinstance(v, dict) else v) for k, v in DEFAULTS.items()}
    p = config_path(factory)
    if not p.is_file():
        return out
    with open(p, "rb") as f:
        data = tomllib.load(f)
    return overlay(out, data)


def parse(raw):
    """Defaults overlaid with the given config bytes (the same rules as load)."""
    out = {k: (dict(v) if isinstance(v, dict) else v) for k, v in DEFAULTS.items()}
    return overlay(out, tomllib.loads(raw.decode("utf-8")) if raw else {})


def overlay(out, data):
    for sec, vals in data.items():
        if sec not in DEFAULTS or not isinstance(vals, dict):
            raise ValueError("factory.toml: unknown section %r" % sec)
        for k, v in vals.items():
            if k not in DEFAULTS[sec]:
                raise ValueError("factory.toml: unknown key %s.%s" % (sec, k))
            out[sec][k] = v
    return out


def env_name(root_id):
    return "FACTORY_ROOT_" + "".join(c if c.isalnum() else "_" for c in root_id).upper()


def git_base(factory=None):
    return Settings.live(factory).git_base()


def git_root_path(root, factory=None):
    return Settings.live(factory).git_root_path(root)


def file_root_path(root_id, factory=None):
    return Settings.live(factory).file_root_path(root_id)


def roots_env(model_roots, factory=None):
    return Settings.live(factory).roots_env(model_roots)


def guard(factory=None):
    return load(factory)["guard"]


def project(factory=None):
    return load(factory)["project"]


def require_basis(factory=None):
    return bool(load(factory)["schema"]["require_basis"])
