"""Eksik kitap analizlerini gerçek Gemini API ile üretir.

Örnekler:
  python backend/analyze_all.py --verify-connection
  python backend/analyze_all.py --limit 10
  python backend/analyze_all.py --book-id 42 --force
"""

from __future__ import annotations

import argparse
import math
import re
import sqlite3
import sys
import time
from datetime import datetime
from pathlib import Path

from dotenv import load_dotenv
from google.genai.errors import APIError
from httpx import NetworkError, RequestError, TimeoutException

try:
    from backend.analysis_service import GeminiAnalyzer, save_analysis
    from backend.database import DEFAULT_DB_PATH, connect_db, initialize_database
except ModuleNotFoundError:  # ``python backend/analyze_all.py`` ile çalıştırma
    from analysis_service import GeminiAnalyzer, save_analysis
    from database import DEFAULT_DB_PATH, connect_db, initialize_database


load_dotenv(Path(__file__).with_name(".env"))
load_dotenv()

RETRY_DELAYS = (5, 15, 30)
TRANSIENT_CODES = {408, 500, 502, 503, 504}


class TemporaryGeminiError(RuntimeError):
    """Geçici hatanın tüm denemelerde sürmesi."""


def quota_info(exc):
    """Yalnızca kota türünü, sayısal sınırı ve Google'ın bekleme süresini kullan."""
    payload = exc.details if isinstance(exc.details, dict) else {}
    error = payload.get("error", payload)
    details = error.get("details", []) if isinstance(error, dict) else []
    period, limit, seconds = None, None, None
    for detail in details or []:
        if not isinstance(detail, dict):
            continue
        delay = re.fullmatch(r"(\d{1,10}(?:\.\d+)?)s", str(detail.get("retryDelay")))
        if delay:
            seconds = math.ceil(float(delay[1]))
        for violation in detail.get("violations") or []:
            if not isinstance(violation, dict):
                continue
            quota_id = str(violation.get("quotaId", ""))
            if "PerDay" in quota_id:
                period = "günlük"
            elif "PerMinute" in quota_id and period != "günlük":
                period = "dakikalık"
            else:
                continue
            value = str(violation.get("quotaValue", ""))
            limit = value if value.isdecimal() else None
    return period, limit, seconds


def quota_message(exc):
    period, limit, seconds = quota_info(exc)
    label = f"{period} " if period else ""
    message = f"Gemini {label}kota sınırına ulaşıldı (429)."
    if limit:
        message += f" Sınır: {limit}."
    if seconds:
        retry_at = datetime.fromtimestamp(time.time() + seconds).astimezone()
        message += f" Google'ın önerdiği tekrar zamanı: {retry_at:%d.%m.%Y %H:%M:%S %z}."
    return message + " Kayıtlar korundu. Daha sonra --force olmadan tekrar çalıştırın."


def with_retries(operation, *args):
    for attempt in range(len(RETRY_DELAYS) + 1):
        retry_after = 0
        try:
            return operation(*args)
        except APIError as exc:
            if exc.code == 429:
                period, _, seconds = quota_info(exc)
                if period != "dakikalık" or attempt == len(RETRY_DELAYS):
                    raise
                retry_after = seconds or 60
                if retry_after > 120:
                    raise
            elif exc.code not in TRANSIENT_CODES:
                raise
            reason = f"Gemini HTTP {exc.code}"
        except (NetworkError, TimeoutException):
            reason = "Gemini ağ bağlantısı veya zaman aşımı hatası"
        if attempt == len(RETRY_DELAYS):
            raise TemporaryGeminiError(f"{reason} {attempt + 1} denemede de sürdü.")
        wait = max(RETRY_DELAYS[attempt], retry_after)
        print(f"  {reason}. {wait} saniye sonra yeniden denenecek "
              f"({attempt + 1}/{len(RETRY_DELAYS)}).", file=sys.stderr)
        time.sleep(wait)


def pending_books(conn, book_id: int | None = None, force: bool = False, limit: int | None = None):
    where = []
    params: list[int] = []
    if book_id is not None:
        where.append("b.id = ?")
        params.append(book_id)
    if not force:
        where.append("la.id IS NULL")
    sql = """SELECT b.id, b.title, b.author, b.genre, b.description
             FROM books b LEFT JOIN llm_analysis la ON la.book_id = b.id"""
    if where:
        sql += " WHERE " + " AND ".join(where)
    sql += " ORDER BY b.id"
    if limit is not None:
        sql += " LIMIT ?"
        params.append(limit)
    return conn.execute(sql, params).fetchall()


def run_analysis(conn, analyzer, book_id=None, force=False, limit=None, delay=1.0) -> tuple[int, int]:
    books = pending_books(conn, book_id=book_id, force=force, limit=limit)
    succeeded = failed = 0
    consecutive_outages = 0
    for index, row in enumerate(books, 1):
        book = dict(row)
        print(f"[{index}/{len(books)}] {book['title']} — {book['author']}", flush=True)
        try:
            analysis, raw_json = with_retries(analyzer.analyze, book)
            consecutive_outages = 0
            with conn:
                save_analysis(conn, book["id"], analysis, raw_json, analyzer.model)
            print(f"  kaydedildi: {', '.join(analysis['themes'])}")
            succeeded += 1
        except TemporaryGeminiError as exc:
            failed += 1
            consecutive_outages += 1
            print(f"  {exc} Kitap ID={book['id']} atlandı, mevcut kayıtlar korundu.", file=sys.stderr)
            if consecutive_outages >= 3:
                print("Üç kitapta üst üste bağlantı sorunu yaşandı. İşlem durduruldu.", file=sys.stderr)
                break
        except (ValueError, sqlite3.Error) as exc:
            consecutive_outages = 0
            print(f"  HATA: {exc}", file=sys.stderr)
            failed += 1
        if index < len(books) and delay:
            time.sleep(delay)
    return succeeded, failed


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Kitaplar için ayrıntılı Gemini analizi üret.")
    parser.add_argument("--db", type=Path, default=DEFAULT_DB_PATH, help="SQLite veritabanı")
    parser.add_argument("--model", help="GEMINI_MODEL yerine kullanılacak model")
    parser.add_argument("--book-id", type=int, help="Yalnızca bu kitap kimliğini analiz et")
    parser.add_argument("--limit", type=int, help="En fazla analiz edilecek kitap sayısı")
    parser.add_argument("--force", action="store_true", help="Mevcut analizi yeniden üret")
    parser.add_argument("--delay", type=float, default=1.0, help="İstekler arası saniye")
    parser.add_argument(
        "--verify-connection", action="store_true",
        help="Anahtar ve model erişimini doğrulayıp çık",
    )
    return parser


def main(argv=None) -> int:
    args = build_parser().parse_args(argv)
    if args.limit is not None and args.limit < 1:
        raise SystemExit("--limit en az 1 olmalıdır.")
    if args.book_id is not None and args.book_id < 1:
        raise SystemExit("--book-id en az 1 olmalıdır.")
    if args.delay < 0:
        raise SystemExit("--delay negatif olamaz.")
    try:
        analyzer = GeminiAnalyzer(model=args.model)
        if args.verify_connection:
            model = with_retries(analyzer.verify_connection)
            print(f"Gemini bağlantısı doğrulandı. Model: {model}")
            return 0
        conn = connect_db(args.db)
        try:
            initialize_database(conn)
            succeeded, failed = run_analysis(
                conn, analyzer, book_id=args.book_id, force=args.force,
                limit=args.limit, delay=args.delay,
            )
        finally:
            conn.close()
    except APIError as exc:
        if "API_KEY_INVALID" in str(exc.details) or "api key not valid" in (exc.message or "").lower():
            message = ("Google API anahtarını reddetti (API_KEY_INVALID). "
                       "backend/.env ve terminaldeki GEMINI_API_KEY değerini kontrol edin.")
        elif exc.code == 429:
            message = quota_message(exc)
        else:
            message = f"Gemini isteği başarısız (HTTP {exc.code}, {exc.status})."
        print(f"HATA: {message}", file=sys.stderr)
        return 1
    except RequestError:
        print("HATA: Gemini'ye ulaşılamadı. Ağ bağlantısını kontrol edin.", file=sys.stderr)
        return 1
    except (RuntimeError, sqlite3.Error, OSError) as exc:
        print(f"HATA: {exc}", file=sys.stderr)
        return 1
    print(f"Başarılı: {succeeded}, hatalı: {failed}")
    if failed:
        print("Eksik analizleri daha sonra --force olmadan yeniden deneyebilirsiniz.", file=sys.stderr)
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
