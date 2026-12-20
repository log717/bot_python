from __future__ import annotations

from pathlib import Path
from typing import Any

from sqlalchemy import CheckConstraint, DateTime, Integer, String, create_engine, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, sessionmaker
from sqlalchemy.sql import func


class Base(DeclarativeBase):
    pass


class PublishedBook(Base):
    __tablename__ = "published_books"
    __table_args__ = (
        CheckConstraint("gutenberg_id > 0", name="ck_published_books_positive_gutenberg_id"),
    )

    gutenberg_id: Mapped[int] = mapped_column(Integer, primary_key=True)
    title: Mapped[str] = mapped_column(String(500), nullable=False)
    author: Mapped[str] = mapped_column(String(300), nullable=False)
    published_at: Mapped[Any] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.current_timestamp(),
    )


class PublishedBookStore:
    """Persists Gutenberg IDs for books successfully published to Discord."""

    def __init__(self, database_path: str) -> None:
        self.database_path = Path(database_path)
        self.database_path.parent.mkdir(parents=True, exist_ok=True)
        self.engine = create_engine(
            f"sqlite:///{self.database_path.as_posix()}",
            connect_args={"timeout": 10, "check_same_thread": False},
        )
        self._sessions = sessionmaker(bind=self.engine, expire_on_commit=False)
        Base.metadata.create_all(self.engine)

    def is_published(self, gutenberg_id: int) -> bool:
        with self._sessions() as session:
            return session.scalar(
                select(PublishedBook.gutenberg_id).where(
                    PublishedBook.gutenberg_id == gutenberg_id
                )
            ) is not None

    def mark_published(self, book: dict[str, Any]) -> bool:
        """Record a book after Discord accepts its message; return whether it was new."""
        gutenberg_id = int(book["gutenberg_id"])
        if gutenberg_id <= 0:
            raise ValueError("gutenberg_id deve ser um inteiro positivo")

        record = PublishedBook(
            gutenberg_id=gutenberg_id,
            title=str(book["title"]),
            author=str(book.get("author") or "Autor não identificado"),
        )
        try:
            with self._sessions.begin() as session:
                session.add(record)
                session.flush()
        except IntegrityError:
            # The primary key makes duplicate publication records idempotent,
            # including when more than one process races to insert the same ID.
            return False
        return True

    def dispose(self) -> None:
        self.engine.dispose()
