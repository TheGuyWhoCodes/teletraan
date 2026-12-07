"""Learn from what the user picks, Raycast-style.

Every time a result is opened we remember (query, result id, time). Later
searches give that result a bonus that grows with how often it was picked and
fades with age. Picks made with the same query count most; picks made with a
related query (one is a prefix of the other) count a bit less; picks made with
an unrelated query count a little.
"""

import math
import sqlite3
import threading
import time
from collections import defaultdict
from pathlib import Path

HALF_LIFE_DAYS = 14.0
MAX_BONUS = 30.0
MAX_QUERY = 100  # pasted content (a whole JSON document) is stored truncated


class Frecency:
    def __init__(self, db_path: Path):
        db_path.parent.mkdir(parents=True, exist_ok=True)
        self._db = sqlite3.connect(db_path, check_same_thread=False)
        self._db.execute("CREATE TABLE IF NOT EXISTS picks (query TEXT, result_id TEXT, ts REAL)")
        self._lock = threading.Lock()
        self._picks: dict[str, list[tuple[str, float]]] = defaultdict(list)
        for query, result_id, ts in self._db.execute("SELECT query, result_id, ts FROM picks"):
            self._picks[result_id].append((query, ts))

    def record(self, query: str, result_id: str) -> None:
        query = query.strip().lower()[:MAX_QUERY]
        now = time.time()
        with self._lock:
            self._picks[result_id].append((query, now))
            self._db.execute("INSERT INTO picks VALUES (?, ?, ?)", (query, result_id, now))
            self._db.commit()

    def bonus(self, query: str, result_id: str) -> float:
        query = query.strip().lower()[:MAX_QUERY]
        with self._lock:
            picks = list(self._picks.get(result_id, ()))
        if not picks:
            return 0.0
        now = time.time()
        total = 0.0
        for picked_query, ts in picks:
            decay = 0.5 ** ((now - ts) / 86400 / HALF_LIFE_DAYS)
            if picked_query == query:
                total += decay
            elif picked_query.startswith(query) or query.startswith(picked_query):
                total += 0.6 * decay
            else:
                total += 0.15 * decay
        return min(MAX_BONUS, 12.0 * math.log1p(total))

    def reset(self, result_id: str) -> None:
        with self._lock:
            self._picks.pop(result_id, None)
            self._db.execute("DELETE FROM picks WHERE result_id = ?", (result_id,))
            self._db.commit()

    def close(self) -> None:
        self._db.close()
