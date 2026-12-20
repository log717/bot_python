from __future__ import annotations

import sqlite3
from pathlib import Path
from typing import Any


class PublishedBookStore:
    """Persists Project Gutenberg IDs for books successfully published to Discord."""

    def __init__(self, database_path: str) -> None:
        self.database_path = Path(database_path)
        self.database_path.parent.mkdir(parents=True, exist_ok=True)
        self._initialize()

    def _connect(self) -> sqlite3.Connection:
        connection = sqlite3.connect(self.database_path, timeout=10)
        connection.execute("PRAGMA busy_timeout = 10000")
        return connection

    def _initialize(self) -> None:
        with self._connect() as connection:
            connection.execute(
                """
                CREATE TABLE IF NOT EXISTS published_books (
                    gutenberg_id INTEGER PRIMARY KEY CHECK (gutenberg_id > 0),
                    title TEXT NOT NULL,
                    author TEXT NOT NULL,
                    published_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
                )
                """
            )

    def is_published(self, gutenberg_id: int) -> bool:
        with self._connect() as connection:
            row = connection.execute(
                "SELECT 1 FROM published_books WHERE gutenberg_id = ?",
                (gutenberg_id,),
            ).fetchone()
        return row is not None

    def mark_published(self, book: dict[str, Any]) -> bool:
        """Record a book after Discord accepts its message; return whether it was new."""
        gutenberg_id = int(book["gutenberg_id"])
        if gutenberg_id <= 0:
            raise ValueError("gutenberg_id deve ser um inteiro positivo")

        with self._connect() as connection:
            cursor = connection.execute(
                """
                INSERT OR IGNORE INTO published_books (gutenberg_id, title, author)
                VALUES (?, ?, ?)
                """,
                (
                    gutenberg_id,
                    str(book["title"]),
                    str(book.get("author") or "Autor não identificado"),
                ),
            )
        return cursor.rowcount == 1
