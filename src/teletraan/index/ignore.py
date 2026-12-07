"""Which files the index skips. Modelled on Raycast's File Search rules:

* hidden files and folders (unless include_hidden)
* well-known junk folders (node_modules, __pycache__, virtualenvs, caches)
* patterns from .gitignore / .ignore / .teletraanignore, applied to the folder
  they live in and everything below it
* the user's global `exclude` patterns (gitignore syntax, relative to each root)

Simplification: a negation (`!pattern`) only works within the same ignore
file; a deeper file can't un-ignore what a higher one ignored.
"""

import os

import pathspec

from teletraan.config import FileSearchConfig

JUNK_DIRS = frozenset({
    "node_modules", "__pycache__", ".git", ".hg", ".svn",
    ".venv", "venv", ".tox", ".nox", ".mypy_cache", ".pytest_cache", ".ruff_cache",
    ".gradle", ".cache", ".npm", ".cargo", ".rustup",
})
JUNK_SUFFIXES = (".tmp", ".swp", ".swo", "~", ".pyc")
IGNORE_FILES = (".gitignore", ".ignore", ".teletraanignore")

# Active ignore specs for a folder: (folder the spec lives in, spec), outermost first.
Matchers = tuple[tuple[str, pathspec.PathSpec], ...]


def _spec(lines: list[str]) -> pathspec.PathSpec:
    return pathspec.GitIgnoreSpec.from_lines(lines)


class IgnoreRules:
    def __init__(self, cfg: FileSearchConfig):
        self.include_hidden = cfg.include_hidden
        self.use_ignore_files = cfg.use_ignore_files
        self._global = _spec(cfg.exclude) if cfg.exclude else None

    def for_root(self, root: str) -> Matchers:
        return ((root, self._global),) if self._global else ()

    def enter_dir(self, folder: str, inherited: Matchers) -> Matchers:
        """Matchers that apply inside `folder`: inherited ones plus its own ignore files."""
        if not self.use_ignore_files:
            return inherited
        lines: list[str] = []
        for name in IGNORE_FILES:
            try:
                with open(os.path.join(folder, name), encoding="utf-8", errors="replace") as f:
                    lines.extend(f.read().splitlines())
            except OSError:
                pass
        return inherited + ((folder, _spec(lines)),) if lines else inherited

    def is_ignored(self, path: str, name: str, is_dir: bool, matchers: Matchers) -> bool:
        if not self.include_hidden and name.startswith("."):
            return True
        if is_dir and name in JUNK_DIRS:
            return True
        if not is_dir and name.endswith(JUNK_SUFFIXES):
            return True
        for base, spec in matchers:
            rel = path[len(base) + 1:]
            if spec.match_file(rel + "/" if is_dir else rel):
                return True
        return False
