"""Settings, read from ~/.config/teletraan/config.toml.

Example:

    [files]
    roots = ["~", "/run/media/me/Data"]
    exclude = ["/SteamLibrary/", "*.iso"]   # gitignore syntax, relative to each root
    include_hidden = false
    use_ignore_files = true                 # honour .gitignore / .ignore / .teletraanignore

    [keywords]                              # type one + space to search only that source
    tasks = ["t", "todo"]
    gmail = ["gm"]
"""

import logging
import os
import tomllib
from dataclasses import dataclass, field
from pathlib import Path

log = logging.getLogger(__name__)


def _xdg(var: str, fallback: str) -> Path:
    return Path(os.environ.get(var) or Path.home() / fallback) / "teletraan"


CONFIG_DIR = _xdg("XDG_CONFIG_HOME", ".config")
DATA_DIR = _xdg("XDG_DATA_HOME", ".local/share")    # things we can't rebuild (pick history)
CACHE_DIR = _xdg("XDG_CACHE_HOME", ".cache")         # things we can rebuild (file index)
STATE_DIR = _xdg("XDG_STATE_HOME", ".local/state")   # logs
CONFIG_FILE = CONFIG_DIR / "config.toml"


@dataclass
class FileSearchConfig:
    roots: list[Path] = field(default_factory=lambda: [Path.home()])
    exclude: list[str] = field(default_factory=list)
    include_hidden: bool = False
    use_ignore_files: bool = True


@dataclass
class Config:
    files: FileSearchConfig = field(default_factory=FileSearchConfig)
    keywords: dict[str, list[str]] = field(default_factory=dict)  # provider name -> keywords


def load(path: Path = CONFIG_FILE) -> Config:
    cfg = Config()
    if not path.exists():
        return cfg
    try:
        raw = tomllib.loads(path.read_text())
    except (OSError, tomllib.TOMLDecodeError):
        log.exception("could not read %s; using defaults", path)
        return cfg

    files = raw.get("files", {})
    if "roots" in files:
        cfg.files.roots = [Path(os.path.expandvars(r)).expanduser().resolve() for r in files["roots"]]
    cfg.files.exclude = list(files.get("exclude", cfg.files.exclude))
    cfg.files.include_hidden = bool(files.get("include_hidden", cfg.files.include_hidden))
    cfg.files.use_ignore_files = bool(files.get("use_ignore_files", cfg.files.use_ignore_files))
    cfg.keywords = {name: [str(k) for k in (v if isinstance(v, list) else [v])]
                    for name, v in raw.get("keywords", {}).items()}
    return cfg
