-- schema.sql : Book Recommendation System (SQLite)
-- NOT: SQLite'ta foreign key'ler varsayilan olarak KAPALI.
-- Her baglantida (connection) su komut calistirilmali: PRAGMA foreign_keys = ON;

PRAGMA foreign_keys = ON;

-- 1) books: kitap bilgileri
CREATE TABLE IF NOT EXISTS books (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    title       TEXT NOT NULL,
    author      TEXT NOT NULL,
    genre       TEXT,
    description TEXT,
    cover_url   TEXT,
    isbn        TEXT COLLATE NOCASE,
    published_year INTEGER CHECK (published_year BETWEEN 1 AND 9999),
    publisher   TEXT,
    cover_url_small TEXT,
    cover_url_medium TEXT,
    created_at  TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);

-- 2) users: basit kullanici tablosu (login su an sart degil)
CREATE TABLE IF NOT EXISTS users (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    username    TEXT NOT NULL UNIQUE,
    created_at  TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);

-- 3) reading_history: hangi kullanici hangi kitabi okudu / puanladi
CREATE TABLE IF NOT EXISTS reading_history (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id     INTEGER NOT NULL,
    book_id     INTEGER NOT NULL,
    rating      INTEGER CHECK (rating BETWEEN 1 AND 5),
    read_at     TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE,
    FOREIGN KEY (book_id) REFERENCES books(id) ON DELETE CASCADE,
    UNIQUE (user_id, book_id)   -- ayni kitap ayni kullanici icin tek kayit
);

-- 4) llm_analysis: LLM'in urettigi analiz (her seferinde API'ye sormamak icin cache)
--    themes ve characters JSON string olarak saklanir, ornek: '["adalet","iktidar"]'
CREATE TABLE IF NOT EXISTS llm_analysis (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    book_id     INTEGER NOT NULL UNIQUE,
    themes      TEXT,
    tone        TEXT,
    characters  TEXT,
    raw_json    TEXT,
    model       TEXT,
    created_at  TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (book_id) REFERENCES books(id) ON DELETE CASCADE
);

-- Sik kullanilan sorgular icin index'ler
CREATE INDEX IF NOT EXISTS idx_history_user ON reading_history(user_id);
CREATE INDEX IF NOT EXISTS idx_history_book ON reading_history(book_id);
-- ISBN metindir: bastaki sifirlar korunur. Elle eklenen kitaplarda NULL olabilir.
CREATE UNIQUE INDEX IF NOT EXISTS idx_books_isbn ON books(isbn);
CREATE INDEX IF NOT EXISTS idx_books_title ON books(title COLLATE NOCASE);
CREATE INDEX IF NOT EXISTS idx_books_author ON books(author COLLATE NOCASE);
CREATE INDEX IF NOT EXISTS idx_books_genre ON books(genre);
