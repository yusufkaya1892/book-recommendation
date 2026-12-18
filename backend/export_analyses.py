"""Ekip paylaşımı için analizleri taşınabilir JSONL dosyasına aktarır."""

from __future__ import annotations

import argparse
import json
from pathlib import Path

try:
    from backend.analysis_service import analysis_from_row
    from backend.database import DEFAULT_DB_PATH, connect_db
except ModuleNotFoundError:
    from analysis_service import analysis_from_row
    from database import DEFAULT_DB_PATH, connect_db


def export_analyses(db_path: Path, output_path: Path) -> int:
    """Gizli anahtar veya kullanıcı verisi içermeden analizleri dışa aktarır."""
    conn = connect_db(db_path)
    try:
        rows = conn.execute(
            """SELECT la.*, b.title, b.author, b.isbn
               FROM llm_analysis la JOIN books b ON b.id = la.book_id
               ORDER BY la.book_id"""
        ).fetchall()
    finally:
        conn.close()
    output_path.parent.mkdir(parents=True, exist_ok=True)
    with output_path.open("w", encoding="utf-8", newline="\n") as handle:
        for row in rows:
            item = analysis_from_row(row) or {}
            item.update({
                "book_id": row["book_id"], "title": row["title"],
                "author": row["author"], "isbn": row["isbn"],
            })
            item.pop("id", None)
            handle.write(json.dumps(item, ensure_ascii=False) + "\n")
    return len(rows)


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description="LLM analizlerini JSONL olarak dışa aktar.")
    parser.add_argument("output", type=Path, help="Oluşturulacak .jsonl dosyası")
    parser.add_argument("--db", type=Path, default=DEFAULT_DB_PATH, help="SQLite veritabanı")
    args = parser.parse_args(argv)
    if args.output.resolve() == args.db.resolve():
        parser.error("Çıktı veritabanı dosyasının üzerine yazılamaz.")
    count = export_analyses(args.db, args.output)
    print(f"{count} analiz aktarıldı: {args.output.resolve()}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
