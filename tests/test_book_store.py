import sqlite3
import tempfile
import unittest
from pathlib import Path

from book_store import PublishedBookStore


class PublishedBookStoreTests(unittest.TestCase):
    def test_new_book_is_not_published_and_can_be_recorded(self):
        with tempfile.TemporaryDirectory() as directory:
            store = PublishedBookStore(str(Path(directory) / "books.sqlite3"))

            self.assertFalse(store.is_published(1342))
            self.assertTrue(store.mark_published({
                "gutenberg_id": 1342,
                "title": "Pride and Prejudice",
                "author": "Jane Austen",
            }))
            self.assertTrue(store.is_published(1342))

    def test_duplicate_gutenberg_id_is_not_inserted_twice(self):
        with tempfile.TemporaryDirectory() as directory:
            store = PublishedBookStore(str(Path(directory) / "books.sqlite3"))
            book = {
                "gutenberg_id": 1342,
                "title": "Pride and Prejudice",
                "author": "Jane Austen",
            }

            self.assertTrue(store.mark_published(book))
            self.assertFalse(store.mark_published(book))

            with sqlite3.connect(store.database_path) as connection:
                count = connection.execute(
                    "SELECT COUNT(*) FROM published_books WHERE gutenberg_id = ?",
                    (1342,),
                ).fetchone()[0]
            self.assertEqual(count, 1)

    def test_published_books_survive_store_recreation(self):
        with tempfile.TemporaryDirectory() as directory:
            database_path = str(Path(directory) / "books.sqlite3")
            PublishedBookStore(database_path).mark_published({
                "gutenberg_id": 1342,
                "title": "Pride and Prejudice",
                "author": "Jane Austen",
            })

            reopened_store = PublishedBookStore(database_path)
            self.assertTrue(reopened_store.is_published(1342))

    def test_non_positive_gutenberg_id_is_rejected(self):
        with tempfile.TemporaryDirectory() as directory:
            store = PublishedBookStore(str(Path(directory) / "books.sqlite3"))

            with self.assertRaises(ValueError):
                store.mark_published({
                    "gutenberg_id": 0,
                    "title": "Invalid",
                    "author": "Unknown",
                })


if __name__ == "__main__":
    unittest.main()
