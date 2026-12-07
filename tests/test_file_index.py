import time
from pathlib import Path

import pytest

from teletraan.config import FileSearchConfig
from teletraan.index.files import FileIndex


def make_tree(root: Path) -> None:
    files = {
        "notes/todo.md": "",
        "notes/Summary of Raycast.md": "",
        "proj/.gitignore": "build/\n*.log\n",
        "proj/src/main.py": "",
        "proj/build/out.bin": "",
        "proj/debug.log": "",
        "proj/node_modules/pkg/index.js": "",
        ".hidden/secret.txt": "",
        "SteamLibrary/game.pak": "",
    }
    for rel, content in files.items():
        p = root / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(content)


def names(hits) -> set[str]:
    return {Path(h.path).name for h in hits}


def wait_for(predicate, timeout=3.0) -> bool:
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if predicate():
            return True
        time.sleep(0.05)
    return False


@pytest.fixture
def index(tmp_path):
    root = tmp_path / "root"
    make_tree(root)
    cfg = FileSearchConfig(roots=[root], exclude=["/SteamLibrary/"])
    idx = FileIndex(cfg, tmp_path / "files.db")
    idx.start()
    assert wait_for(lambda: len(idx) > 0)
    yield idx, root
    idx.stop()


def test_finds_files_and_folders(index):
    idx, _ = index
    assert "main.py" in names(idx.search("main"))
    assert "notes" in names(idx.search("notes"))
    assert names(idx.search("raycast summary")) == {"Summary of Raycast.md"}


def test_respects_ignore_rules(index):
    idx, _ = index
    for query in ("out.bin", "debug", "index.js", "secret", "game.pak", "node_modules"):
        assert not idx.search(query), query


def test_typo_tolerance(index):
    idx, _ = index
    assert "Summary of Raycast.md" in names(idx.search("summary of raycats"))


def test_live_updates(index):
    idx, root = index
    (root / "notes" / "fresh-idea.txt").write_text("")
    assert wait_for(lambda: idx.search("fresh-idea"))

    new_dir = root / "notes" / "inbox"
    new_dir.mkdir()
    (new_dir / "later.md").write_text("")
    assert wait_for(lambda: idx.search("later.md"))

    (root / "proj" / "build" / "ignored-new.bin").write_text("")
    time.sleep(0.5)
    assert not idx.search("ignored-new")

    (root / "notes" / "fresh-idea.txt").unlink()
    assert wait_for(lambda: not idx.search("fresh-idea"))

    (new_dir / "later.md").rename(root / "moved-later.md")
    assert wait_for(lambda: names(idx.search("later")) == {"moved-later.md"})


def test_snapshot_survives_restart(tmp_path, index):
    idx, root = index
    idx.stop()
    cfg = FileSearchConfig(roots=[root], exclude=["/SteamLibrary/"])
    again = FileIndex(cfg, tmp_path / "files.db")
    again._load_snapshot()  # before any crawl
    assert "main.py" in names(again.search("main"))
