"""Initialize the roadmap's SQLite database, optionally with demo data."""

import argparse
import sqlite3
from contextlib import closing
from pathlib import Path

if __package__:
    from .database import DEFAULT_DB_PATH, connect_db, initialize_database, seed_database, table_counts
else:
    from database import DEFAULT_DB_PATH, connect_db, initialize_database, seed_database, table_counts


def main():
    parser = argparse.ArgumentParser(description="SQLite tablolarını oluştur veya güncelle.")
    parser.add_argument("--db", type=Path, default=DEFAULT_DB_PATH, help="Veritabanı dosyası")
    parser.add_argument("--no-seed", action="store_true", help="Örnek kitap ve kullanıcıları yükleme")
    args = parser.parse_args()
    try:
        with closing(connect_db(args.db)) as conn:
            initialize_database(conn)
            if not args.no_seed:
                if any(table_counts(conn).values()):
                    print("Mevcut kayıtlar korundu; örnek veri yüklenmedi.")
                else:
                    seed_database(conn)
                    print("20 örnek kitap, 3 kullanıcı ve 12 okuma kaydı yüklendi.")
            for table, count in table_counts(conn).items():
                print(f"{table}: {count} satır")
    except (OSError, sqlite3.Error, ValueError) as exc:
        parser.exit(1, f"Veritabanı oluşturulamadı: {exc}\n")
    print(f"Veritabanı: {args.db.resolve()}")


if __name__ == "__main__":
    main()
