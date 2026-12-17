import os
import json
import sqlite3
import sys
import time
from datetime import datetime

import google.generativeai as genai
from dotenv import load_dotenv

load_dotenv()

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DB_PATH = os.path.join(BASE_DIR, 'books.db')

GEMINI_API_KEY = os.environ.get('GEMINI_API_KEY')
if not GEMINI_API_KEY:
    print("HATA: GEMINI_API_KEY bulunamadi. .env dosyasina ekleyin.")
    sys.exit(1)

genai.configure(api_key=GEMINI_API_KEY)
GEMINI_MODEL = "gemini-2.0-flash-lite"

FIXED_THEMES = [
    "Surveillance", "Love", "War", "Freedom", "Justice",
    "Friendship", "Betrayal", "Loneliness", "Family", "Identity",
    "Power", "Science", "Religion", "Nature", "Social Criticism",
    "Coming of Age", "Death", "Hope", "Adventure", "Technology",
]

model = genai.GenerativeModel(
    model_name=GEMINI_MODEL,
    generation_config=genai.types.GenerationConfig(
        response_mime_type="application/json",
        temperature=0.3,
        max_output_tokens=1024,
    ),
)

def get_db():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    return conn

def parse_and_validate(result_text):
    result_text = result_text.strip()
    if result_text.startswith("```"):
        lines = result_text.split("\n")[1:]
        result_text = "\n".join(lines)
        if result_text.rstrip().endswith("```"):
            result_text = result_text.rstrip()[:-3].rstrip()

    analysis = json.loads(result_text)
    raw_themes = analysis.get('themes', [])
    valid_themes = [t for t in raw_themes if t in FIXED_THEMES]

    if not valid_themes:
        theme_lookup = {t.lower(): t for t in FIXED_THEMES}
        for raw_theme in raw_themes:
            normalized = raw_theme.strip().lower()
            if normalized in theme_lookup:
                valid_themes.append(theme_lookup[normalized])

    if not valid_themes:
        valid_themes = ["Adventure"]

    analysis['themes'] = valid_themes
    if not isinstance(analysis.get('characters'), list):
        analysis['characters'] = []
    return analysis, result_text

def analyze_book(title, author, description, genre):
    theme_list = ", ".join(FIXED_THEMES)
    prompt = f"""You are a literary analysis expert. Analyze the following book.

Book Information:
- Title: {title}
- Author: {author}
- Genre: {genre}
- Description: {description}

Return a JSON object with exactly these keys:
{{
  "themes": ["theme1", "theme2"],
  "tone": "tone description",
  "characters": ["character1", "character2"],
  "summary": "book summary"
}}

STRICT RULES:
1. "themes": Select ONLY from: [{theme_list}]. Choose 2-5 themes.
2. "tone": Describe the overall tone in 2-5 words.
3. "characters": List up to 5 main characters, or [].
4. "summary": Write a 2-3 sentence summary."""

    for attempt in range(2):
        try:
            response = model.generate_content(prompt)
            return parse_and_validate(response.text)
        except json.JSONDecodeError as e:
            print(f"  JSON parse hatasi: {e}")
            return None, None
        except Exception as e:
            error_msg = str(e)
            if attempt == 0 and ("429" in error_msg or "quota" in error_msg.lower()):
                print("  Rate limit asildi, 30 saniye bekleniyor...")
                time.sleep(30)
                continue
            print(f"  API hatasi: {e}")
            return None, None
    return None, None

def main():
    if not os.path.exists(DB_PATH):
        print(f"HATA: Veritabani bulunamadi: {DB_PATH}")
        sys.exit(1)

    conn = get_db()
    books = conn.execute(
        """SELECT b.* FROM books b
           LEFT JOIN llm_analysis l ON b.id = l.book_id
           WHERE l.id IS NULL"""
    ).fetchall()

    total = len(books)
    if total == 0:
        print("Tum kitaplar zaten analiz edilmis.")
        conn.close()
        return

    print(f"Analiz edilecek {total} kitap bulundu.")
    success_count = 0
    error_count = 0

    for i, book in enumerate(books, 1):
        print(f"[{i}/{total}] {book['title']} - {book['author']}")
        analysis, raw_text = analyze_book(
            title=book['title'],
            author=book['author'],
            description=book['description'] or '',
            genre=book['genre'] or ''
        )

        if analysis:
            try:
                conn.execute(
                    """INSERT INTO llm_analysis
                       (book_id, themes, tone, characters, summary, raw_json, model, created_at)
                       VALUES (?, ?, ?, ?, ?, ?, ?, ?)""",
                    (
                        book['id'],
                        json.dumps(analysis['themes']),
                        analysis.get('tone', ''),
                        json.dumps(analysis.get('characters', [])),
                        analysis.get('summary', ''),
                        raw_text,
                        GEMINI_MODEL,
                        datetime.now().isoformat()
                    )
                )
                conn.commit()
                print(f"  Kaydedildi: {analysis['themes']}")
                success_count += 1
            except sqlite3.Error as e:
                print(f"  Veritabani hatasi: {e}")
                error_count += 1
        else:
            error_count += 1

        if i < total:
            time.sleep(4)

    conn.close()
    print(f"Tamamlandi. Basarili: {success_count}, Hatali: {error_count}, Toplam: {total}")

if __name__ == '__main__':
    main()