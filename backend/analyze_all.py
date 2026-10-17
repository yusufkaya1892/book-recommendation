"""
Online Book Recommendation - LLM Kitap Analiz Scripti (Gemini API)
===================================================================
Geliştirici: Hamza (Backend Sorumlusu)
Proje: Online Book Recommendation (Üniversite Projesi)

Bu script veritabanındaki TÜM kitapları Google Gemini API ile analiz eder.
Her kitap için temalar, ton, karakterler ve özet çıkarır.
Sonuçları 'llm_analysis' tablosuna kaydeder.

Kullanım:
  1. https://aistudio.google.com/apikey adresinden ücretsiz API key alın
  2. .env dosyasına GEMINI_API_KEY=... yazın
  3. Terminal: cd backend && python analyze_all.py

Model: gemini-1.5-flash (ücretsiz, hızlı, yeterli doğrulukta)

Sabit Tema Listesi:
  Gemini bu 20 temadan seçim yapmaya zorlanır.
  Bu sayede tüm kitaplar aynı tema seti üzerinden karşılaştırılabilir
  ve tavsiye motoru tutarlı çalışır.
"""

import os
import json
import sqlite3
import sys
import time
from datetime import datetime

import google.generativeai as genai
from dotenv import load_dotenv

# ─────────────────────────────────────────────
#  YAPILANDIRMA
# ─────────────────────────────────────────────
load_dotenv()

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DB_PATH = os.path.join(BASE_DIR, '..', 'books.db')

# Gemini API anahtarı (.env dosyasından veya ortam değişkeninden)
GEMINI_API_KEY = os.environ.get('GEMINI_API_KEY')

if not GEMINI_API_KEY:
    print("=" * 60)
    print("❌ HATA: GEMINI_API_KEY bulunamadı!")
    print()
    print("Ücretsiz API anahtarı almak için:")
    print("  https://aistudio.google.com/apikey")
    print()
    print("Çözüm: Proje kök dizininde '.env' dosyası oluşturun:")
    print("  GEMINI_API_KEY=AIzaSy...")
    print()
    print("Veya ortam değişkeni olarak tanımlayın:")
    print("  set GEMINI_API_KEY=AIzaSy...")
    print("=" * 60)
    sys.exit(1)

# Gemini API yapılandırması
genai.configure(api_key=GEMINI_API_KEY)

# Kullanılacak model (ücretsiz ve hızlı)
GEMINI_MODEL = "gemini-1.5-flash"

# ─────────────────────────────────────────────
#  SABİT TEMA LİSTESİ (20 tema)
# ─────────────────────────────────────────────
# Gemini bu listeden seçim yapmaya zorlanır.
# Böylece tüm kitaplar tutarlı bir tema seti üzerinden
# karşılaştırılabilir ve tavsiye motoru doğru çalışır.

FIXED_THEMES = [
    "Surveillance",       # Gözetim (1984, vb.)
    "Love",               # Aşk / Romantizm
    "War",                # Savaş / Çatışma
    "Freedom",            # Özgürlük
    "Justice",            # Adalet / Hukuk
    "Friendship",         # Dostluk
    "Betrayal",           # İhanet / Aldatma
    "Loneliness",         # Yalnızlık / İzolasyon
    "Family",             # Aile / Akrabalık
    "Identity",           # Kimlik / Benlik Arayışı
    "Power",              # Güç / İktidar
    "Science",            # Bilim / Keşif
    "Religion",           # Din / Maneviyat
    "Nature",             # Doğa / Çevre
    "Social Criticism",   # Toplumsal Eleştiri
    "Coming of Age",      # Büyüme / Olgunlaşma
    "Death",              # Ölüm / Kayıp
    "Hope",               # Umut / İyimserlik
    "Adventure",          # Macera / Yolculuk
    "Technology",         # Teknoloji / Yapay Zeka
]

# Gemini model nesnesi (generation config ile birlikte)
model = genai.GenerativeModel(
    model_name=GEMINI_MODEL,
    generation_config=genai.types.GenerationConfig(
        response_mime_type="application/json",   # JSON çıktı zorla
        temperature=0.3,                         # Düşük sıcaklık → tutarlı sonuç
        max_output_tokens=1024,
    ),
)


# ─────────────────────────────────────────────
#  VERİTABANI BAĞLANTISI
# ─────────────────────────────────────────────
def get_db():
    """Veritabanı bağlantısı oluştur."""
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn


# ─────────────────────────────────────────────
#  TEK KİTAP ANALİZİ (Gemini API)
# ─────────────────────────────────────────────
def analyze_book(title, author, description, genre):
    """
    Bir kitabı Gemini API ile analiz eder.

    Gemini'ye sabit tema listesi verilir ve YALNIZCA bu listeden
    seçim yapması istenir. response_mime_type="application/json"
    ile doğrudan JSON çıktı alınır (parse sorunu minimuma iner).

    Parametreler:
        title (str): Kitap başlığı
        author (str): Yazar adı
        description (str): Kitap açıklaması
        genre (str): Kitap türü

    Dönüş:
        dict: {themes, tone, characters, summary} veya hata durumunda None
    """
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
1. "themes": You MUST select ONLY from this fixed list: [{theme_list}]. Choose 2-5 themes that best represent this book. Do NOT invent new themes outside this list.
2. "tone": Describe the book's overall tone in 2-5 words (e.g., "Dark and dystopian", "Light and humorous").
3. "characters": List the main characters (maximum 5). If you don't know the characters, return an empty list [].
4. "summary": Write a concise 2-3 sentence summary of the book's plot or central idea."""

    try:
        response = model.generate_content(prompt)

        result_text = response.text.strip()

        # response_mime_type="application/json" sayesinde
        # Gemini genellikle temiz JSON döndürür.
        # Yine de markdown code block olasılığına karşı temizle.
        if result_text.startswith("```"):
            lines = result_text.split("\n")
            lines = lines[1:]  # İlk satırı at (```json)
            result_text = "\n".join(lines)
            if result_text.rstrip().endswith("```"):
                result_text = result_text.rstrip()[:-3].rstrip()

        # JSON parse et
        analysis = json.loads(result_text)

        # Temaları sabit listeye göre doğrula (geçersiz temaları filtrele)
        raw_themes = analysis.get('themes', [])
        valid_themes = [t for t in raw_themes if t in FIXED_THEMES]

        if not valid_themes:
            # Büyük/küçük harf farkı olabilir → normalleştirilmiş eşleşme
            theme_lookup = {t.lower(): t for t in FIXED_THEMES}
            for raw_theme in raw_themes:
                normalized = raw_theme.strip().lower()
                if normalized in theme_lookup:
                    valid_themes.append(theme_lookup[normalized])

        # Hâlâ boşsa varsayılan tema ata
        if not valid_themes:
            valid_themes = ["Adventure"]

        analysis['themes'] = valid_themes

        # characters alanını doğrula
        if not isinstance(analysis.get('characters'), list):
            analysis['characters'] = []

        return analysis

    except json.JSONDecodeError as e:
        print(f"  ⚠ JSON parse hatası: {e}")
        print(f"  Ham yanıt (ilk 300 karakter): {result_text[:300]}")
        return None
    except Exception as e:
        error_msg = str(e)
        if "429" in error_msg or "quota" in error_msg.lower():
            print(f"  ⚠ Rate limit aşıldı! 30 saniye bekleniyor...")
            time.sleep(30)
            # Bir kez daha dene
            try:
                response = model.generate_content(prompt)
                result_text = response.text.strip()
                if result_text.startswith("```"):
                    lines = result_text.split("\n")
                    lines = lines[1:]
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
                return analysis
            except Exception as retry_err:
                print(f"  ⚠ Yeniden deneme başarısız: {retry_err}")
                return None
        else:
            print(f"  ⚠ API hatası: {e}")
            return None


# ─────────────────────────────────────────────
#  ANA FONKSİYON: TÜM KİTAPLARI ANALİZ ET
# ─────────────────────────────────────────────
def main():
    """
    Veritabanındaki tüm kitapları sırayla Gemini API ile analiz eder
    ve sonuçları llm_analysis tablosuna kaydeder.

    Zaten analiz edilmiş kitapları atlar (idempotent çalışır).
    API rate limiting için çağrılar arasında 2 saniye bekler
    (Gemini ücretsiz katman: 15 istek/dakika).
    """
    print("=" * 60)
    print("📚 KİTAP ANALİZ SİSTEMİ - Google Gemini API")
    print(f"   Model: {GEMINI_MODEL} (ücretsiz)")
    print(f"   Veritabanı: {DB_PATH}")
    print("=" * 60)

    # Veritabanı kontrol
    if not os.path.exists(DB_PATH):
        print(f"\n❌ HATA: Veritabanı bulunamadı: {DB_PATH}")
        print("  Lütfen önce 'python init_db.py' komutunu çalıştırın.")
        sys.exit(1)

    conn = get_db()

    # Tüm kitapları çek
    books = conn.execute("SELECT * FROM books").fetchall()
    total = len(books)

    if total == 0:
        print("\n❌ Veritabanında hiç kitap bulunamadı!")
        print("  Lütfen önce kitap ekleyin (POST /books veya init_db.py ile).")
        conn.close()
        return

    print(f"\n📖 Toplam {total} kitap bulundu. Analiz başlıyor...\n")
    print("-" * 60)

    # Sayaçlar
    success_count = 0
    skip_count = 0
    error_count = 0

    for i, book in enumerate(books, 1):
        book_title = book['title']
        book_author = book['author']

        print(f"\n[{i}/{total}] 📕 \"{book_title}\" — {book_author}")

        # Daha önce analiz edilmiş mi kontrol et
        existing = conn.execute(
            "SELECT id FROM llm_analysis WHERE book_id = ?", (book['id'],)
        ).fetchone()

        if existing:
            print(f"  ⏭ Zaten analiz edilmiş, atlanıyor.")
            skip_count += 1
            continue

        # Gemini API ile analiz et
        print(f"  🔄 Gemini API'ye gönderiliyor...")
        analysis = analyze_book(
            title=book_title,
            author=book_author,
            description=book['description'] if book['description'] else '',
            genre=book['genre'] if book['genre'] else ''
        )

        if analysis:
            try:
                conn.execute(
                    """INSERT INTO llm_analysis
                       (book_id, themes, tone, characters, summary, analyzed_at)
                       VALUES (?, ?, ?, ?, ?, ?)""",
                    (
                        book['id'],
                        json.dumps(analysis['themes']),
                        analysis.get('tone', ''),
                        json.dumps(analysis.get('characters', [])),
                        analysis.get('summary', ''),
                        datetime.now().isoformat()
                    )
                )
                conn.commit()

                print(f"  ✅ Analiz tamamlandı!")
                print(f"     Temalar : {analysis['themes']}")
                print(f"     Ton     : {analysis.get('tone', '-')}")
                print(f"     Karakter: {analysis.get('characters', [])}")
                success_count += 1

            except sqlite3.Error as e:
                print(f"  ❌ Veritabanına kayıt hatası: {e}")
                error_count += 1
        else:
            print(f"  ❌ Analiz başarısız oldu.")
            error_count += 1

        # Rate limiting: Gemini ücretsiz katman → 15 istek/dakika
        # Güvenli tarafta kalmak için 4 saniye bekle (60/15 = 4)
        if i < total:
            wait_seconds = 4
            print(f"  ⏳ Rate limiting - {wait_seconds} saniye bekleniyor...")
            time.sleep(wait_seconds)

    conn.close()

    # ── SONUÇ RAPORU ──
    print("\n" + "=" * 60)
    print("📊 ANALİZ SONUÇ RAPORU")
    print("=" * 60)
    print(f"  ✅ Başarıyla analiz edilen : {success_count}")
    print(f"  ⏭ Atlanan (zaten mevcut)  : {skip_count}")
    print(f"  ❌ Hatalı                  : {error_count}")
    print(f"  📚 Toplam kitap            : {total}")
    print("=" * 60)

    if error_count > 0:
        print("\n💡 İPUCU: Hatalı kitapları tekrar analiz etmek için")
        print("   scripti yeniden çalıştırın. Başarılı olanlar atlanacaktır.")

    print("\n✨ İşlem tamamlandı!")


# ─────────────────────────────────────────────
#  SCRIPT GİRİŞ NOKTASI
# ─────────────────────────────────────────────
if __name__ == '__main__':
    main()
