"""Shared SQLite connection and non-destructive schema initialization."""

import sqlite3
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parent
DEFAULT_DB_PATH = BACKEND_DIR / "books.db"
SCHEMA_PATH = BACKEND_DIR.parent / "docs" / "schema.sql"
SEED_PATH = BACKEND_DIR.parent / "docs" / "seed.sql"
TABLES = ("books", "users", "reading_history", "llm_analysis")

# ALTER TABLE is needed for databases created with the original schema.
BOOK_COLUMNS = {
    "isbn": "TEXT COLLATE NOCASE",
    "published_year": "INTEGER CHECK (published_year BETWEEN 1 AND 9999)",
    "publisher": "TEXT",
    "cover_url_small": "TEXT",
    "cover_url_medium": "TEXT",
}
ANALYSIS_COLUMNS = {
    "summary": "TEXT",
}


def connect_db(path=DEFAULT_DB_PATH):
    conn = sqlite3.connect(path)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    return conn


def initialize_database(conn):
    """Create or upgrade the four roadmap tables without replacing any rows."""
    if conn.in_transaction:
        raise ValueError("Şema kurulumu açık bir işlem içinde çalıştırılamaz.")
    book_columns = {row[1] for row in conn.execute("PRAGMA table_info(books)")}
    analysis_columns = {row[1] for row in conn.execute("PRAGMA table_info(llm_analysis)")}
    migrations = [
        f"ALTER TABLE books ADD COLUMN {name} {definition};"
        for name, definition in BOOK_COLUMNS.items()
        if book_columns and name not in book_columns
    ]
    migrations.extend(
        f"ALTER TABLE llm_analysis ADD COLUMN {name} {definition};"
        for name, definition in ANALYSIS_COLUMNS.items()
        if analysis_columns and name not in analysis_columns
    )
    script = "\n".join(migrations) + "\n" + SCHEMA_PATH.read_text(encoding="utf-8")
    try:
        conn.executescript("BEGIN IMMEDIATE;\n" + script + "\nCOMMIT;")
    except sqlite3.Error:
        conn.rollback()
        raise


def table_counts(conn):
    return {
        table: conn.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0]
        for table in TABLES
    }


def seed_database(conn):
    """Only seed an empty database: demo IDs must never refer to real imports."""
    if conn.in_transaction:
        raise ValueError("Örnek veri açık bir işlem içinde yüklenemez.")
    with conn:
        conn.execute("BEGIN IMMEDIATE")
        if any(table_counts(conn).values()):
            raise ValueError("Örnek veri yalnızca boş veritabanına yüklenebilir.")
        # Execute whole SQL statements without executescript's implicit COMMIT.
        statement = ""
        for line in SEED_PATH.read_text(encoding="utf-8").splitlines(keepends=True):
            statement += line
            if sqlite3.complete_statement(statement):
                conn.execute(statement)
                statement = ""
