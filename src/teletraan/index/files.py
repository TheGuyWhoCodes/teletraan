"""Teletraan's own index of file and folder names.

Lifecycle (all on one background thread):
  1. load the last snapshot from SQLite, so search works instantly after a restart
  2. crawl every root, honouring the ignore rules, and swap in the fresh result
  3. keep it current with inotify (one watch per indexed folder)
  4. save a snapshot after the crawl and periodically after changes

Search happens on the caller's thread against an in-memory list of names.
"""

import errno
import logging
import os
import sqlite3
import threading
import time
from contextlib import closing
from dataclasses import dataclass
from pathlib import Path
from typing import Callable

import inotify_simple
from inotify_simple import flags as F
from rapidfuzz import fuzz, process

from teletraan.config import FileSearchConfig
from teletraan.index.ignore import IgnoreRules, Matchers
from teletraan.search.matching import score_name

log = logging.getLogger(__name__)

WATCH_MASK = F.CREATE | F.DELETE | F.MOVED_FROM | F.MOVED_TO | F.ONLYDIR | F.DONT_FOLLOW
SNAPSHOT_EVERY_S = 60.0
MAX_QUERY = 255  # longest file name Linux allows


@dataclass(frozen=True, slots=True)
class FileHit:
    path: str
    is_dir: bool
    score: float


class FileIndex:
    def __init__(self, cfg: FileSearchConfig, snapshot_path: Path,
                 on_status: Callable[[str], None] = lambda s: None):
        self._roots = [str(r) for r in cfg.roots]
        self._rules = IgnoreRules(cfg)
        self._snapshot_path = snapshot_path
        self._on_status = on_status

        self._lock = threading.Lock()
        self._entries: dict[str, bool] = {}  # path -> is_dir
        self._dirty = True                   # search arrays need rebuilding
        self._paths: list[str] = []
        self._names: list[str] = []          # lowercase base names, parallel to _paths

        # Owned by the indexer thread only.
        self._inotify: inotify_simple.INotify | None = None
        self._watches: dict[int, tuple[str, Matchers]] = {}  # wd -> (folder, matchers)
        self._wd_by_path: dict[str, int] = {}
        self._warned_watch_limit = False
        self._changed_since_snapshot = False

        self._stop = threading.Event()
        self._reindex = threading.Event()
        self._thread: threading.Thread | None = None

    # ------------------------------------------------------------------ public

    def start(self) -> None:
        self._thread = threading.Thread(target=self._run, name="file-index", daemon=True)
        self._thread.start()

    def stop(self) -> None:
        self._stop.set()
        if self._thread:
            self._thread.join(timeout=2)

    def request_reindex(self) -> None:
        self._reindex.set()

    def __len__(self) -> int:
        return len(self._entries)

    def search(self, query: str, limit: int = 40) -> list[FileHit]:
        q = query.strip().lower()
        if not q or len(q) > MAX_QUERY:  # pasted content, not a file name
            return []
        with self._lock:
            if self._dirty:
                self._paths = list(self._entries)
                self._names = [p.rsplit("/", 1)[-1].lower() for p in self._paths]
                self._dirty = False
            paths, names, entries = self._paths, self._names, self._entries

        words = q.split()
        if len(words) == 1:
            candidates = [i for i, n in enumerate(names) if q in n]
        else:
            candidates = [i for i, n in enumerate(names) if all(w in n for w in words)]
        scored = [(score_name(q, names[i]), i) for i in candidates]

        # Few direct hits: try typo-tolerant matching too ("teletran" -> "teletraan").
        if len(scored) < limit and len(q) >= 4:
            seen = set(candidates)
            for _, s, i in process.extract(q, names, scorer=fuzz.ratio, limit=limit, score_cutoff=80):
                if i not in seen:
                    scored.append((s * 0.6, i))

        # Better score first; among equals prefer shallower, shorter paths.
        scored.sort(key=lambda si: (-si[0], paths[si[1]].count("/"), len(paths[si[1]])))
        return [FileHit(paths[i], entries.get(paths[i], False), s) for s, i in scored[:limit]]

    # ------------------------------------------------------------------ thread

    def _run(self) -> None:
        try:
            self._load_snapshot()
            self._full_crawl()
            self._watch_loop()
        except Exception:
            if self._stop.is_set():
                return  # stop() closed inotify under a running crawl; not a crash
            log.exception("file indexer crashed")
            self._on_status("File index stopped (see log)")

    def _full_crawl(self) -> None:
        if self._inotify:
            self._inotify.close()
        self._inotify = inotify_simple.INotify()
        self._watches.clear()
        self._wd_by_path.clear()

        started = time.monotonic()
        self._on_status("Indexing files…")
        found: dict[str, bool] = {}
        for root in self._roots:
            if not os.path.isdir(root):
                log.warning("index root %s does not exist (drive not mounted?)", root)
                continue
            self._crawl(root, self._rules.for_root(root), found)
            if self._stop.is_set():
                return
        with self._lock:
            self._entries = found
            self._dirty = True
        log.info("indexed %d entries in %.1fs (%d folder watches)",
                 len(found), time.monotonic() - started, len(self._watches))
        self._on_status(f"{len(found):,} files indexed")
        self._save_snapshot()

    def _crawl(self, top: str, matchers: Matchers, out: dict[str, bool]) -> None:
        """Add everything under `top` (not `top` itself) to `out`, watching each folder."""
        stack = [(top, matchers)]
        while stack and not self._stop.is_set():
            folder, inherited = stack.pop()
            active = self._rules.enter_dir(folder, inherited)
            self._watch(folder, active)
            try:
                it = os.scandir(folder)
            except OSError:
                continue
            with it:
                for entry in it:
                    try:
                        is_dir = entry.is_dir(follow_symlinks=False)
                    except OSError:
                        continue
                    if self._rules.is_ignored(entry.path, entry.name, is_dir, active):
                        continue
                    out[entry.path] = is_dir
                    if is_dir:
                        stack.append((entry.path, active))

    def _watch(self, folder: str, matchers: Matchers) -> None:
        try:
            wd = self._inotify.add_watch(folder, WATCH_MASK)
        except OSError as e:
            if e.errno == errno.ENOSPC and not self._warned_watch_limit:
                self._warned_watch_limit = True
                log.warning("inotify watch limit reached; some folders won't update live "
                            "(raise fs.inotify.max_user_watches)")
            return
        self._watches[wd] = (folder, matchers)
        self._wd_by_path[folder] = wd

    def _watch_loop(self) -> None:
        last_snapshot = time.monotonic()
        while not self._stop.is_set():
            if self._reindex.is_set():
                self._reindex.clear()
                self._full_crawl()
                last_snapshot = time.monotonic()
                continue
            events = self._inotify.read(timeout=500)
            if events:
                self._apply(events)
            if self._changed_since_snapshot and time.monotonic() - last_snapshot > SNAPSHOT_EVERY_S:
                self._save_snapshot()
                last_snapshot = time.monotonic()
        if self._changed_since_snapshot:
            self._save_snapshot()

    def _apply(self, events) -> None:
        for ev in events:
            if ev.mask & F.Q_OVERFLOW:
                log.warning("inotify queue overflowed; re-crawling")
                self._reindex.set()
                return
            if ev.mask & F.IGNORED:  # the kernel dropped this watch (folder deleted)
                folder, _ = self._watches.pop(ev.wd, (None, None))
                if folder is not None and self._wd_by_path.get(folder) == ev.wd:
                    del self._wd_by_path[folder]
                continue
            watched = self._watches.get(ev.wd)
            if not watched or not ev.name:
                continue
            folder, matchers = watched
            path = os.path.join(folder, ev.name)
            is_dir = bool(ev.mask & F.ISDIR)

            if ev.mask & (F.CREATE | F.MOVED_TO):
                if self._rules.is_ignored(path, ev.name, is_dir, matchers):
                    continue
                added = {path: is_dir}
                if is_dir:  # a new or moved-in folder may already have contents
                    self._crawl(path, matchers, added)
                with self._lock:
                    self._entries.update(added)
                    self._dirty = True
            elif ev.mask & (F.DELETE | F.MOVED_FROM):
                with self._lock:
                    self._entries.pop(path, None)
                    if is_dir:
                        prefix = path + "/"
                        for p in [p for p in self._entries if p.startswith(prefix)]:
                            del self._entries[p]
                    self._dirty = True
                if is_dir:
                    self._unwatch_tree(path)
            self._changed_since_snapshot = True

    def _unwatch_tree(self, path: str) -> None:
        prefix = path + "/"
        for folder in [f for f in self._wd_by_path if f == path or f.startswith(prefix)]:
            wd = self._wd_by_path.pop(folder)
            self._watches.pop(wd, None)
            try:
                self._inotify.rm_watch(wd)
            except OSError:
                pass  # already gone

    # ------------------------------------------------------------------ snapshot

    def _load_snapshot(self) -> None:
        if not self._snapshot_path.exists():
            return
        try:
            with closing(sqlite3.connect(self._snapshot_path)) as db:
                rows = db.execute("SELECT path, is_dir FROM entries").fetchall()
        except sqlite3.Error:
            log.exception("could not read file index snapshot; will re-crawl")
            return
        roots = tuple(r.rstrip("/") + "/" for r in self._roots)
        with self._lock:
            self._entries = {p: bool(d) for p, d in rows if p.startswith(roots)}
            self._dirty = True
        self._on_status(f"{len(rows):,} files (refreshing…)")

    def _save_snapshot(self) -> None:
        with self._lock:
            items = list(self._entries.items())
        self._snapshot_path.parent.mkdir(parents=True, exist_ok=True)
        tmp = self._snapshot_path.with_suffix(".tmp")
        tmp.unlink(missing_ok=True)
        with closing(sqlite3.connect(tmp)) as db, db:  # close, and commit on success
            db.execute("CREATE TABLE entries (path TEXT PRIMARY KEY, is_dir INTEGER)")
            db.executemany("INSERT OR REPLACE INTO entries VALUES (?, ?)", items)
        os.replace(tmp, self._snapshot_path)
        self._changed_since_snapshot = False
