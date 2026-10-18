"""Stream a Books.csv catalogue into the existing roadmap schema."""

import argparse
import csv
import html
import json
import sqlite3
from contextlib import closing
from datetime import date
from pathlib import Path
from urllib.parse import urlsplit

if __package__:
    from .database import DEFAULT_DB_PATH, connect_db, initialize_database
else:
    from database import DEFAULT_DB_PATH, connect_db, initialize_database

CSV_COLUMNS = (
    "ISBN", "Book-Title", "Book-Author", "Year-Of-Publication", "Publisher",
    "Image-URL-S", "Image-URL-M", "Image-URL-L",
)
INSERT_BOOK = """
INSERT INTO books
    (isbn, title, author, published_year, publisher,
     cover_url_small, cover_url_medium, cover_url)
VALUES (?, ?, ?, ?, ?, ?, ?, ?)
ON CONFLICT(isbn) DO NOTHING
"""


def clean_text(value):
    return html.unescape(value).strip() or None


def is_web_url(value):
    try:
        parts = urlsplit(value)
        return parts.scheme.lower() in ("http", "https") and bool(parts.netloc)
    except ValueError:
        return False


def import_books(csv_path, db_path=DEFAULT_DB_PATH, *, encoding="utf-8-sig"):
    """First accepted ISBN wins; existing books and linked records are preserved.

    Invalid records are reported. File/header/decoding/parser errors roll back
    all book inserts from this invocation. Schema upgrades are separate.
    """
    csv_path = Path(csv_path).expanduser().resolve()
    db_path = Path(db_path).expanduser().resolve()
    if csv_path == db_path:
        raise ValueError("CSV ve veritabanı aynı dosya olamaz.")
    report = {
        "source": str(csv_path), "database": str(db_path),
        "rows_read": 0, "inserted": 0, "duplicates": 0, "rejected": 0,
        "years_cleared": 0, "urls_cleared": 0, "rejected_rows": [],
    }
    max_year = date.today().year + 1
    with csv_path.open(encoding=encoding, newline="") as source:
        reader = csv.reader(source, strict=True)
        header = next(reader, None)
        if (not header or len(header) != len(set(header))
                or not set(CSV_COLUMNS).issubset(header)):
            raise ValueError("CSV başlıkları eksik veya yinelenmiş. Beklenen: " + ", ".join(CSV_COLUMNS))
        with closing(connect_db(db_path)) as conn:
            initialize_database(conn)
            with conn:
                conn.execute("BEGIN IMMEDIATE")
                for values in reader:
                    report["rows_read"] += 1
                    row_number = reader.line_num
                    reason = None
                    if len(values) != len(header):
                        reason = "Sütun sayısı başlıklarla uyuşmuyor."
                    else:
                        row = dict(zip(header, values))
                        isbn = row["ISBN"].strip().upper()
                        title = clean_text(row["Book-Title"])
                        author = clean_text(row["Book-Author"])
                        raw_year = row["Year-Of-Publication"].strip()
                        if not isbn or not title or not author:
                            reason = "ISBN, kitap adı veya yazar eksik."
                        elif (author.isdigit() and not raw_year.isdigit()
                              and is_web_url(row["Publisher"].strip())):
                            reason = "Alanlar kaymış: yazar alanında yıl, yayınevi alanında URL var."
                    if reason:
                        report["rejected"] += 1
                        report["rejected_rows"].append({
                            "row": row_number, "reason": reason, "values": values,
                        })
                        continue

                    year = (int(raw_year) if len(raw_year) <= 4
                            and raw_year.isascii() and raw_year.isdigit() else None)
                    if year is None or not 1 <= year <= max_year:
                        year = None
                        report["years_cleared"] += 1
                    urls = []
                    for field in ("Image-URL-S", "Image-URL-M", "Image-URL-L"):
                        url = row[field].strip()
                        if url and not is_web_url(url):
                            report["urls_cleared"] += 1
                            url = ""
                        urls.append(url or None)
                                                                                 
                    if conn.execute("SELECT 1 FROM books WHERE isbn = ?", (isbn,)).fetchone():
                        report["duplicates"] += 1
                        continue
                    conn.execute(INSERT_BOOK, (
                        isbn, title, author, year, clean_text(row["Publisher"]),
                        urls[0], urls[1], urls[2] or urls[1] or urls[0],
                    ))
                    report["inserted"] += 1
    return report


def main():
    parser = argparse.ArgumentParser(description="Books.csv dosyasını SQLite'a aktar.")
    parser.add_argument("csv_path", type=Path, help="Books.csv dosyasının yolu")
    parser.add_argument("--db", type=Path, default=DEFAULT_DB_PATH, help="Veritabanı dosyası")
    parser.add_argument("--encoding", default="utf-8-sig", help="CSV kodlaması (varsayılan: utf-8-sig)")
    args = parser.parse_args()
    report_path = args.db.expanduser().resolve().with_suffix(".import-report.json")
    protected_paths = (args.csv_path.expanduser().resolve(), args.db.expanduser().resolve())
    if any(report_path.resolve() == path or
           (report_path.exists() and path.exists() and report_path.samefile(path))
           for path in protected_paths):
        parser.exit(1, "Rapor yolu CSV veya veritabanı dosyasıyla aynı olamaz. Farklı bir --db yolu seçin.\n")
    try:
        report = import_books(args.csv_path, args.db, encoding=args.encoding)
    except (OSError, sqlite3.Error, ValueError, csv.Error, LookupError) as exc:
        parser.exit(1, f"İçe aktarma başarısız; bu çalıştırmadaki kitap eklemeleri geri alındı: {exc}\n")
    try:
        report_path.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    except OSError as exc:
        parser.exit(1, f"Veriler içe aktarıldı, fakat rapor yazılamadı: {exc}\n")
    print(f"Okunan: {report['rows_read']} | Eklenen: {report['inserted']} | "
          f"Tekrar: {report['duplicates']} | Reddedilen: {report['rejected']}")
    print(f"Boş bırakılan yıl: {report['years_cleared']} | Geçersiz URL: {report['urls_cleared']}")
    print(f"Veritabanı: {report['database']}")
    print(f"Rapor: {report_path}")


if __name__ == "__main__":
    main()
