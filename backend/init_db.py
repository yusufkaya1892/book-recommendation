import os
import sqlite3

base = os.path.dirname(os.path.abspath(__file__))
schema_path = os.path.join(base, "..", "docs", "schema.sql")
seed_path = os.path.join(base, "..", "docs", "seed.sql")
db_path = os.path.join(base, "books.db")


def run_sql_file(conn, path):
    with open(path, encoding="utf-8") as f:
        conn.executescript(f.read())


conn = sqlite3.connect(db_path)
conn.execute("PRAGMA foreign_keys = ON")

# 1) Tablolari olustur
run_sql_file(conn, schema_path)

# 2) Ornek veriyi yukle (dosya varsa)
if os.path.exists(seed_path):
    run_sql_file(conn, seed_path)
    print("seed.sql yuklendi.")
else:
    print("seed.sql bulunamadi, sadece tablolar olusturuldu.")

# 3) Kontrol: her tabloda kac satir var
for table in ("books", "users", "reading_history", "llm_analysis"):
    count = conn.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0]
    print(f"{table}: {count} satir")

conn.close()
