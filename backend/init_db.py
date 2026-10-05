import os
import sqlite3

base = os.path.dirname(__file__)
schema_path = os.path.join(base, "..", "docs", "schema.sql")
db_path = os.path.join(base, "books.db")

conn = sqlite3.connect(db_path)
with open(schema_path, encoding="utf-8") as f:
    conn.executescript(f.read())

tables = conn.execute("SELECT name FROM sqlite_master WHERE type='table'")
print("Oluşan tablolar:", [t[0] for t in tables])
conn.close()