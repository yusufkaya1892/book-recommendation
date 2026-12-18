"""Regression coverage for safe, repeatable SQLite dataset imports."""

import csv
import sqlite3
import subprocess
import sys
import tempfile
import unittest
from contextlib import closing
from datetime import date
from pathlib import Path

from backend.database import connect_db, initialize_database, seed_database
from backend.import_books import import_books


HEADERS = [
    "ISBN",
    "Book-Title",
    "Book-Author",
    "Year-Of-Publication",
    "Publisher",
    "Image-URL-S",
    "Image-URL-M",
    "Image-URL-L",
]

# Keep the pre-import schema in this fixture so migration is tested against an
# actual old database, not against the implementation's current schema.
LEGACY_SCHEMA = """
CREATE TABLE books (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    title TEXT NOT NULL,
    author TEXT NOT NULL,
    genre TEXT,
    description TEXT,
    cover_url TEXT,
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);
CREATE TABLE users (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    username TEXT NOT NULL UNIQUE,
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);
CREATE TABLE reading_history (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id INTEGER NOT NULL,
    book_id INTEGER NOT NULL,
    rating INTEGER CHECK (rating BETWEEN 1 AND 5),
    read_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE,
    FOREIGN KEY (book_id) REFERENCES books(id) ON DELETE CASCADE,
    UNIQUE (user_id, book_id)
);
CREATE TABLE llm_analysis (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    book_id INTEGER NOT NULL UNIQUE,
    themes TEXT,
    tone TEXT,
    characters TEXT,
    raw_json TEXT,
    model TEXT,
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (book_id) REFERENCES books(id) ON DELETE CASCADE
);
"""


def book_row(isbn="001234567X", title="A Book", author="An Author", **overrides):
    row = {
        "ISBN": isbn,
        "Book-Title": title,
        "Book-Author": author,
        "Year-Of-Publication": "2001",
        "Publisher": "A Publisher",
        "Image-URL-S": "https://covers.example/s.jpg",
        "Image-URL-M": "https://covers.example/m.jpg",
        "Image-URL-L": "https://covers.example/l.jpg",
    }
    row.update(overrides)
    return [row[name] for name in HEADERS]


class DatabaseImportTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.db_path = self.root / "books.db"
        self.csv_path = self.root / "Books.csv"

    def write_csv(self, rows, headers=HEADERS):
        with self.csv_path.open("w", encoding="utf-8-sig", newline="") as handle:
            writer = csv.writer(handle)
            writer.writerow(headers)
            writer.writerows(rows)
        return self.csv_path

    def connect(self):
        conn = connect_db(self.db_path)
        self.addCleanup(conn.close)
        return conn

    def table_counts(self, conn):
        return {
            table: conn.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0]
            for table in ("books", "users", "reading_history", "llm_analysis")
        }

    def test_initialize_creates_empty_database_with_foreign_keys(self):
        conn = self.connect()
        initialize_database(conn)
        initialize_database(conn)
        self.assertEqual(conn.execute("PRAGMA foreign_keys").fetchone()[0], 1)
        self.assertEqual(self.table_counts(conn), dict.fromkeys(self.table_counts(conn), 0))
        with self.assertRaises(sqlite3.IntegrityError):
            conn.execute(
                "INSERT INTO reading_history (user_id, book_id) VALUES (?, ?)",
                (999, 999),
            )

    def test_import_normalizes_text_keeps_source_and_does_not_add_demo_data(self):
        self.write_csv([
            book_row(
                isbn=" 001234567x ",
                title='  Kitap &amp; Dünya, "Bir Öykü"  ',
                author="  Oğuz &amp; Ayşe  ",
                Publisher="  Press &amp; Co.  ",
            )
        ])
        original = self.csv_path.read_bytes()
        report = import_books(self.csv_path, self.db_path)
        self.assertEqual(self.csv_path.read_bytes(), original)
        self.assertEqual(report["rows_read"], 1)
        self.assertEqual(report["inserted"], 1)
        self.assertEqual(report["rejected"], 0)
        conn = self.connect()
        book = conn.execute("SELECT * FROM books").fetchone()
        self.assertIsInstance(book, sqlite3.Row)
        self.assertEqual(book["title"], 'Kitap & Dünya, "Bir Öykü"')
        self.assertEqual(book["author"], "Oğuz & Ayşe")
        self.assertEqual(book["isbn"], "001234567X")
        self.assertEqual(book["publisher"], "Press & Co.")
        self.assertEqual(book["published_year"], 2001)
        self.assertEqual(book["cover_url"], "https://covers.example/l.jpg")
        self.assertIsNone(book["genre"])
        self.assertIsNone(book["description"])
        self.assertEqual(self.table_counts(conn), {
            "books": 1, "users": 0, "reading_history": 0, "llm_analysis": 0,
        })

    def test_duplicate_and_repeat_import_preserve_ids_enrichment_and_relations(self):
        self.write_csv([
            book_row(isbn=" 001234567x ", title="First accepted title"),
            book_row(isbn="001234567X", title="Duplicate title"),
        ])
        first = import_books(self.csv_path, self.db_path)
        self.assertEqual((first["inserted"], first["duplicates"]), (1, 1))
        conn = self.connect()
        book_id = conn.execute("SELECT id FROM books").fetchone()[0]
        conn.execute("INSERT INTO users (id, username) VALUES (77, 'reader')")
        conn.execute(
            "INSERT INTO reading_history (user_id, book_id, rating) VALUES (77, ?, 5)",
            (book_id,),
        )
        conn.execute(
            "INSERT INTO llm_analysis (book_id, themes, model) VALUES (?, ?, ?)",
            (book_id, '["friendship"]', "test-model"),
        )
        conn.execute(
            "UPDATE books SET genre = 'Novel', description = 'Reader notes' WHERE id = ?",
            (book_id,),
        )
        conn.commit()
        before = {table: [tuple(row) for row in conn.execute(f"SELECT * FROM {table}")]
                  for table in self.table_counts(conn)}
        second = import_books(self.csv_path, self.db_path)
        self.assertEqual((second["inserted"], second["duplicates"]), (0, 2))
        for table, rows in before.items():
            self.assertEqual([tuple(row) for row in conn.execute(f"SELECT * FROM {table}")], rows)
        self.assertEqual(conn.execute("SELECT title FROM books").fetchone()[0], "First accepted title")
        self.assertEqual(conn.execute("PRAGMA foreign_key_check").fetchall(), [])

    def test_legacy_migration_preserves_primary_keys_and_associations(self):
        conn = self.connect()
        conn.executescript(LEGACY_SCHEMA)
        conn.execute("INSERT INTO books (id, title, author) VALUES (42, 'Legacy', 'Writer')")
        conn.execute("INSERT INTO users (id, username) VALUES (7, 'existing-reader')")
        conn.execute("INSERT INTO reading_history (id, user_id, book_id, rating) VALUES (9, 7, 42, 4)")
        conn.execute("INSERT INTO llm_analysis (id, book_id, tone) VALUES (11, 42, 'hopeful')")
        conn.commit()
        initialize_database(conn)
        initialize_database(conn)
        analysis_columns = {row[1] for row in conn.execute("PRAGMA table_info(llm_analysis)")}
        self.assertIn("summary", analysis_columns)
        self.write_csv([book_row()])
        report = import_books(self.csv_path, self.db_path)
        self.assertEqual(report["inserted"], 1)
        self.assertEqual(conn.execute("SELECT title FROM books WHERE id = 42").fetchone()[0], "Legacy")
        self.assertEqual(tuple(conn.execute("SELECT id, user_id, book_id, rating FROM reading_history").fetchone()), (9, 7, 42, 4))
        self.assertEqual(tuple(conn.execute("SELECT id, book_id, tone FROM llm_analysis").fetchone()), (11, 42, "hopeful"))
        self.assertGreater(conn.execute("SELECT id FROM books WHERE title = 'A Book'").fetchone()[0], 42)
        self.assertEqual(conn.execute("PRAGMA foreign_key_check").fetchall(), [])

    def test_seed_import_order_cannot_attach_demo_history_to_dataset_books(self):
        self.write_csv([book_row()])
        import_books(self.csv_path, self.db_path)
        conn = self.connect()
        before = self.table_counts(conn)
        with self.assertRaises(ValueError):
            seed_database(conn)
        self.assertEqual(self.table_counts(conn), before)
        self.assertEqual(conn.execute("SELECT title FROM books WHERE id = 1").fetchone()[0], "A Book")

    def test_seed_refuses_database_with_only_existing_user(self):
        conn = self.connect()
        initialize_database(conn)
        conn.execute("INSERT INTO users (username) VALUES ('real-reader')")
        conn.commit()
        with self.assertRaises(ValueError):
            seed_database(conn)
        self.assertEqual(self.table_counts(conn), {
            "books": 0, "users": 1, "reading_history": 0, "llm_analysis": 0,
        })

    def test_seed_succeeds_only_on_empty_database(self):
        conn = self.connect()
        initialize_database(conn)
        seed_database(conn)
        self.assertEqual(self.table_counts(conn), {
            "books": 20, "users": 3, "reading_history": 12, "llm_analysis": 0,
        })
        self.assertEqual(conn.execute("SELECT title FROM books WHERE id = 1").fetchone()[0], "1984")
        self.assertEqual(conn.execute("PRAGMA foreign_key_check").fetchall(), [])
        with self.assertRaises(ValueError):
            seed_database(conn)

    def test_bad_rows_are_reported_without_losing_valid_rows(self):
        rows = [
            book_row(isbn="GOOD"),
            book_row(isbn=""),
            book_row(isbn="NO-TITLE", title=" "),
            book_row(isbn="NO-AUTHOR", author=" "),
            book_row(isbn="SHORT")[:-1],
            book_row(isbn="LONG") + ["extra"],
            book_row(isbn="SHIFTED", author="2001", **{
                "Year-Of-Publication": "Publisher shifted into year",
                "Publisher": "http://covers.example/shifted.jpg",
            }),
            book_row(isbn="ALSO-GOOD", title="Another valid book"),
        ]
        self.write_csv(rows)
        report = import_books(self.csv_path, self.db_path)
        self.assertEqual((report["rows_read"], report["inserted"], report["rejected"]), (8, 2, 6))
        self.assertEqual(len(report["rejected_rows"]), 6)
        for rejected in report["rejected_rows"]:
            self.assertTrue(rejected["reason"])
            self.assertIn("row", rejected)
            self.assertIn("values", rejected)
        self.assertEqual(self.connect().execute("SELECT COUNT(*) FROM books").fetchone()[0], 2)

    def test_invalid_years_become_null_and_valid_boundary_years_survive(self):
        upper_year = date.today().year + 1
        years = ["", "0", "1999.0", "-1", str(upper_year + 1), "unknown", "1", str(upper_year)]
        self.write_csv([
            book_row(isbn=f"YEAR-{index}", **{"Year-Of-Publication": year})
            for index, year in enumerate(years)
        ])
        report = import_books(self.csv_path, self.db_path)
        self.assertEqual(report["inserted"], len(years))
        self.assertEqual(report["rejected"], 0)
        saved_years = [row[0] for row in self.connect().execute("SELECT published_year FROM books ORDER BY id")]
        self.assertEqual(saved_years, [None, None, None, None, None, None, 1, upper_year])

    def test_invalid_cover_urls_are_cleared_with_medium_then_small_fallback(self):
        self.write_csv([
            book_row(isbn="MEDIUM", **{"Image-URL-L": "javascript:alert(1)"}),
            book_row(isbn="SMALL", **{"Image-URL-L": "https:///missing-host", "Image-URL-M": "file:///tmp/cover.jpg"}),
            book_row(isbn="NO-COVER", **{"Image-URL-L": "", "Image-URL-M": "", "Image-URL-S": ""}),
        ])
        report = import_books(self.csv_path, self.db_path)
        self.assertEqual(report["inserted"], 3)
        self.assertEqual(report["urls_cleared"], 3)
        books = {row["isbn"]: row for row in self.connect().execute("SELECT * FROM books")}
        self.assertEqual(books["MEDIUM"]["cover_url"], "https://covers.example/m.jpg")
        self.assertEqual(books["SMALL"]["cover_url"], "https://covers.example/s.jpg")
        self.assertIsNone(books["SMALL"]["cover_url_medium"])
        self.assertIsNone(books["NO-COVER"]["cover_url"])
        self.assertIsNone(books["NO-COVER"]["cover_url_small"])

    def test_columns_are_mapped_by_header_name(self):
        headers = list(reversed(HEADERS))
        self.write_csv([list(reversed(book_row()))], headers=headers)
        report = import_books(self.csv_path, self.db_path)
        self.assertEqual(report["inserted"], 1)
        book = self.connect().execute("SELECT * FROM books").fetchone()
        self.assertEqual(book["isbn"], "001234567X")
        self.assertEqual(book["title"], "A Book")
        self.assertEqual(book["published_year"], 2001)

    def test_invalid_header_is_rejected_before_inserting_books(self):
        self.write_csv([book_row()], headers=["wrong-name"] + HEADERS[1:])
        with self.assertRaises(ValueError):
            import_books(self.csv_path, self.db_path)
        conn = self.connect()
        initialize_database(conn)
        self.assertEqual(conn.execute("SELECT COUNT(*) FROM books").fetchone()[0], 0)

    def test_csv_parse_error_rolls_back_preceding_valid_rows(self):
        self.write_csv([book_row()])
        with self.csv_path.open("a", encoding="utf-8", newline="") as handle:
            handle.write('"unterminated CSV field\n')
        with self.assertRaises((ValueError, csv.Error)):
            import_books(self.csv_path, self.db_path)
        conn = self.connect()
        initialize_database(conn)
        self.assertEqual(conn.execute("SELECT COUNT(*) FROM books").fetchone()[0], 0)

    def test_invalid_encoding_is_not_silently_replaced(self):
        self.write_csv([book_row()])
        with self.csv_path.open("ab") as handle:
            handle.write(b"bad-isbn,\xff,Author,2000,Publisher,,,\n")
        with self.assertRaises((ValueError, UnicodeError)):
            import_books(self.csv_path, self.db_path)
        conn = self.connect()
        initialize_database(conn)
        self.assertEqual(conn.execute("SELECT COUNT(*) FROM books").fetchone()[0], 0)

    def test_cli_report_cannot_overwrite_database_file(self):
        # A SQLite filename may legitimately have a suffix other than .db.
        self.db_path = self.root / "books.import-report.json"
        with closing(sqlite3.connect(self.db_path)) as conn:
            initialize_database(conn)
            conn.execute("INSERT INTO books (title, author) VALUES ('Keep me', 'Existing writer')")
            conn.commit()
        self.write_csv([book_row()])
        result = subprocess.run(
            [sys.executable, "-m", "backend.import_books", str(self.csv_path), "--db", str(self.db_path)],
            cwd=Path(__file__).resolve().parents[2], capture_output=True, text=True,
        )
        self.assertIn(result.returncode, (0, 1), result.stderr)
        with closing(sqlite3.connect(self.db_path)) as conn:
            self.assertEqual(conn.execute("PRAGMA integrity_check").fetchone()[0], "ok")
            self.assertEqual(conn.execute("SELECT COUNT(*) FROM books WHERE title = 'Keep me'").fetchone()[0], 1)

    def test_cli_report_cannot_overwrite_source_file(self):
        self.csv_path = self.root / "books.import-report.json"
        self.write_csv([book_row()])
        original = self.csv_path.read_bytes()
        result = subprocess.run(
            [sys.executable, "-m", "backend.import_books", str(self.csv_path), "--db", str(self.db_path)],
            cwd=Path(__file__).resolve().parents[2], capture_output=True, text=True,
        )
        self.assertIn(result.returncode, (0, 1), result.stderr)
        self.assertEqual(self.csv_path.read_bytes(), original)


if __name__ == "__main__":
    unittest.main()
