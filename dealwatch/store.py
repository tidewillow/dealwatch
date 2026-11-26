"""SQLite persistence with atomic deduplication and thread-safe access."""

from datetime import datetime, timezone
from pathlib import Path
import sqlite3
from threading import RLock


class Store:
    def __init__(self, database="dealwatch.db"):
        if str(database) != ":memory:":
            Path(database).expanduser().parent.mkdir(parents=True, exist_ok=True)
            database = str(Path(database).expanduser())
        self._lock = RLock()
        self._connection = sqlite3.connect(database, timeout=10, check_same_thread=False)
        self._connection.row_factory = sqlite3.Row
        self._connection.create_function(
            "casefold", 1, lambda value: (value or "").casefold(), deterministic=True
        )
        with self._connection:
            self._connection.execute(
                """CREATE TABLE IF NOT EXISTS matches (
                    id TEXT PRIMARY KEY,
                    title TEXT NOT NULL,
                    url TEXT NOT NULL,
                    source TEXT NOT NULL,
                    keywords TEXT NOT NULL,
                    snippet TEXT NOT NULL,
                    published_at TEXT,
                    first_seen_at TEXT NOT NULL
                )"""
            )

    def add_post(self, post, keywords):
        with self._lock, self._connection:
            cursor = self._connection.execute(
                """INSERT INTO matches
                   (id, title, url, source, keywords, snippet, published_at, first_seen_at)
                   VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                   ON CONFLICT(id) DO NOTHING""",
                (
                    str(post["id"]),
                    post["title"],
                    post["url"],
                    post["source"],
                    ",".join(keywords),
                    post.get("snippet") or "",
                    post.get("published_at"),
                    datetime.now(timezone.utc).isoformat(),
                ),
            )
            return cursor.rowcount == 1

    def list_matches(self, keyword=None, source=None, limit=200):
        clauses = []
        parameters = []
        if keyword:
            clauses.append("instr(casefold(title || ' ' || keywords || ' ' || snippet), ?) > 0")
            parameters.append(keyword.casefold())
        if source:
            clauses.append("source = ?")
            parameters.append(source)
        where = " WHERE " + " AND ".join(clauses) if clauses else ""
        parameters.append(max(1, int(limit)))
        with self._lock:
            rows = self._connection.execute(
                "SELECT * FROM matches" + where + " ORDER BY first_seen_at DESC, rowid DESC LIMIT ?",
                parameters,
            ).fetchall()
        return [dict(row) for row in rows]

    def count(self):
        with self._lock:
            return self._connection.execute("SELECT count(*) FROM matches").fetchone()[0]

    def list_sources(self):
        with self._lock:
            rows = self._connection.execute("SELECT DISTINCT source FROM matches ORDER BY source").fetchall()
        return [row[0] for row in rows]

    def close(self):
        with self._lock:
            self._connection.close()

    def __enter__(self):
        return self

    def __exit__(self, exception_type, exception, traceback):
        self.close()
