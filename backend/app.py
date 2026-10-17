"""
Online Book Recommendation - Flask Backend API
================================================
Geliştirici: Hamza (Backend Sorumlusu)
Proje: Online Book Recommendation (Üniversite Projesi)

Bu dosya tüm REST API endpointlerini ve tavsiye motorunu içerir.
Veritabanı olarak SQLite (books.db) kullanılır.

Endpointler:
  GET    /books                      → Tüm kitapları listele
  POST   /books                      → Yeni kitap ekle
  GET    /books/<id>                  → Tek kitap detayı (LLM analizi dahil)
  POST   /reading-history             → Okuma geçmişi ekle/güncelle
  GET    /recommendations/<user_id>   → Kişiselleştirilmiş kitap tavsiyeleri
"""

import os
import json
import sqlite3
from datetime import datetime

from flask import Flask, request, jsonify
from flask_cors import CORS
from dotenv import load_dotenv

# ─────────────────────────────────────────────
#  YAPILANDIRMA (Configuration)
# ─────────────────────────────────────────────
load_dotenv()  # .env dosyasından ortam değişkenlerini yükle

app = Flask(__name__)
CORS(app)  # Frontend'den gelen isteklere izin ver (Cross-Origin)

# Veritabanı yolu: backend/ klasörünün bir üst dizinindeki books.db
BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DB_PATH = os.path.join(BASE_DIR, '..', 'books.db')


# ─────────────────────────────────────────────
#  VERİTABANI YARDIMCI FONKSİYONLARI
# ─────────────────────────────────────────────
def get_db():
    """
    Veritabanı bağlantısı oluştur ve döndür.
    - row_factory = sqlite3.Row  → Satırları dict gibi erişilebilir yapar.
    - PRAGMA foreign_keys = ON   → Foreign key kısıtlamalarını aktif eder.
    """
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    return conn


def row_to_dict(row):
    """SQLite Row nesnesini Python dict'e çevir."""
    if row is None:
        return None
    return dict(row)


# ─────────────────────────────────────────────
#  ENDPOINT 1: GET /books
#  Tüm kitapları listele
# ─────────────────────────────────────────────
@app.route('/books', methods=['GET'])
def get_books():
    """
    Veritabanındaki tüm kitapları döndürür.

    Query Parametreleri (opsiyonel):
      ?genre=Fiction    → Türe göre filtrele
      ?author=Orwell    → Yazara göre filtrele
      ?search=1984      → Başlıkta arama yap

    Başarılı Yanıt (200):
      { "success": true, "data": [...], "count": 5 }
    """
    try:
        conn = get_db()

        # Temel sorgu
        query = "SELECT * FROM books"
        params = []
        conditions = []

        # Opsiyonel filtreler
        genre = request.args.get('genre')
        author = request.args.get('author')
        search = request.args.get('search')

        if genre:
            conditions.append("genre LIKE ?")
            params.append(f"%{genre}%")
        if author:
            conditions.append("author LIKE ?")
            params.append(f"%{author}%")
        if search:
            conditions.append("title LIKE ?")
            params.append(f"%{search}%")

        if conditions:
            query += " WHERE " + " AND ".join(conditions)

        query += " ORDER BY title ASC"

        cursor = conn.execute(query, params)
        books = [row_to_dict(row) for row in cursor.fetchall()]
        conn.close()

        return jsonify({
            "success": True,
            "data": books,
            "count": len(books)
        }), 200

    except Exception as e:
        return jsonify({"success": False, "error": str(e)}), 500


# ─────────────────────────────────────────────
#  ENDPOINT 2: POST /books
#  Yeni kitap ekle
# ─────────────────────────────────────────────
@app.route('/books', methods=['POST'])
def add_book():
    """
    Veritabanına yeni bir kitap ekler.

    Request Body (JSON):
      {
        "title": "1984",               ← zorunlu
        "author": "George Orwell",     ← zorunlu
        "genre": "Dystopian Fiction",  ← opsiyonel
        "description": "...",          ← opsiyonel
        "published_year": 1949         ← opsiyonel
      }

    Başarılı Yanıt (201):
      { "success": true, "message": "...", "book_id": 1 }
    """
    try:
        data = request.get_json()

        # JSON body kontrolü
        if not data:
            return jsonify({
                "success": False,
                "error": "Request body boş veya geçersiz JSON."
            }), 400

        # Zorunlu alan kontrolü
        required_fields = ['title', 'author']
        for field in required_fields:
            if field not in data or not str(data[field]).strip():
                return jsonify({
                    "success": False,
                    "error": f"'{field}' alanı zorunludur ve boş bırakılamaz."
                }), 400

        conn = get_db()
        cursor = conn.execute(
            """INSERT INTO books (title, author, genre, description, published_year)
               VALUES (?, ?, ?, ?, ?)""",
            (
                data['title'].strip(),
                data['author'].strip(),
                data.get('genre', '').strip() if data.get('genre') else '',
                data.get('description', '').strip() if data.get('description') else '',
                data.get('published_year')
            )
        )
        conn.commit()
        book_id = cursor.lastrowid
        conn.close()

        return jsonify({
            "success": True,
            "message": "Kitap başarıyla eklendi.",
            "book_id": book_id
        }), 201

    except sqlite3.IntegrityError as e:
        return jsonify({
            "success": False,
            "error": f"Bu kitap zaten mevcut veya veri bütünlüğü hatası: {str(e)}"
        }), 409
    except Exception as e:
        return jsonify({"success": False, "error": str(e)}), 500


# ─────────────────────────────────────────────
#  ENDPOINT 3: GET /books/<id>
#  Tek kitap detayı (LLM analizi dahil)
# ─────────────────────────────────────────────
@app.route('/books/<int:book_id>', methods=['GET'])
def get_book(book_id):
    """
    Belirli bir kitabın detaylarını, varsa LLM analiz sonuçlarıyla
    birlikte döndürür.

    Başarılı Yanıt (200):
      {
        "success": true,
        "data": {
          "id": 1, "title": "1984", ...,
          "analysis": {
            "themes": ["Surveillance", "Freedom"],
            "tone": "Dark and dystopian",
            "characters": ["Winston Smith", "Big Brother"],
            "summary": "..."
          }
        }
      }

    Kitap Bulunamazsa (404):
      { "success": false, "error": "Kitap bulunamadı." }
    """
    try:
        conn = get_db()

        # Kitabı bul
        book = conn.execute(
            "SELECT * FROM books WHERE id = ?", (book_id,)
        ).fetchone()

        if not book:
            conn.close()
            return jsonify({
                "success": False,
                "error": "Kitap bulunamadı."
            }), 404

        book_data = row_to_dict(book)

        # LLM analizini ekle (varsa)
        analysis = conn.execute(
            "SELECT * FROM llm_analysis WHERE book_id = ?", (book_id,)
        ).fetchone()

        if analysis:
            analysis_data = row_to_dict(analysis)
            # JSON string alanlarını Python listelerine çevir
            for field in ['themes', 'characters']:
                if analysis_data.get(field):
                    try:
                        analysis_data[field] = json.loads(analysis_data[field])
                    except (json.JSONDecodeError, TypeError):
                        pass  # Parse edilemezse string olarak bırak
            book_data['analysis'] = analysis_data
        else:
            book_data['analysis'] = None

        conn.close()
        return jsonify({"success": True, "data": book_data}), 200

    except Exception as e:
        return jsonify({"success": False, "error": str(e)}), 500


# ─────────────────────────────────────────────
#  ENDPOINT 4: POST /reading-history
#  Okuma geçmişi ekle veya güncelle
# ─────────────────────────────────────────────
@app.route('/reading-history', methods=['POST'])
def add_reading_history():
    """
    Kullanıcının okuma geçmişine bir kitap ekler.
    Aynı kullanıcı-kitap çifti zaten varsa puanı günceller.

    Request Body (JSON):
      {
        "user_id": 1,    ← zorunlu
        "book_id": 3,    ← zorunlu
        "rating": 5      ← zorunlu (1-5 arası)
      }

    Başarılı Yanıt (201 veya 200):
      { "success": true, "message": "..." }
    """
    try:
        data = request.get_json()

        if not data:
            return jsonify({
                "success": False,
                "error": "Request body boş veya geçersiz JSON."
            }), 400

        # Zorunlu alan kontrolü
        required_fields = ['user_id', 'book_id', 'rating']
        for field in required_fields:
            if field not in data:
                return jsonify({
                    "success": False,
                    "error": f"'{field}' alanı zorunludur."
                }), 400

        # Puan aralığı doğrulama
        rating = data['rating']
        if not isinstance(rating, (int, float)) or rating < 1 or rating > 5:
            return jsonify({
                "success": False,
                "error": "Puan (rating) 1 ile 5 arasında bir sayı olmalıdır."
            }), 400

        conn = get_db()

        # Kullanıcı var mı kontrol et
        user = conn.execute(
            "SELECT id FROM users WHERE id = ?", (data['user_id'],)
        ).fetchone()
        if not user:
            conn.close()
            return jsonify({
                "success": False,
                "error": f"ID={data['user_id']} olan kullanıcı bulunamadı."
            }), 404

        # Kitap var mı kontrol et
        book = conn.execute(
            "SELECT id FROM books WHERE id = ?", (data['book_id'],)
        ).fetchone()
        if not book:
            conn.close()
            return jsonify({
                "success": False,
                "error": f"ID={data['book_id']} olan kitap bulunamadı."
            }), 404

        # Aynı kayıt zaten var mı? (Kullanıcı + Kitap)
        existing = conn.execute(
            "SELECT id FROM reading_history WHERE user_id = ? AND book_id = ?",
            (data['user_id'], data['book_id'])
        ).fetchone()

        now = datetime.now().isoformat()

        if existing:
            # Zaten okunmuş → puanı güncelle
            conn.execute(
                """UPDATE reading_history
                   SET rating = ?, read_date = ?
                   WHERE user_id = ? AND book_id = ?""",
                (int(rating), now, data['user_id'], data['book_id'])
            )
            conn.commit()
            conn.close()
            return jsonify({
                "success": True,
                "message": "Okuma geçmişi güncellendi (puan değiştirildi)."
            }), 200

        # Yeni kayıt ekle
        conn.execute(
            """INSERT INTO reading_history (user_id, book_id, rating, read_date)
               VALUES (?, ?, ?, ?)""",
            (data['user_id'], data['book_id'], int(rating), now)
        )
        conn.commit()
        conn.close()

        return jsonify({
            "success": True,
            "message": "Okuma geçmişi başarıyla eklendi."
        }), 201

    except sqlite3.IntegrityError as e:
        return jsonify({
            "success": False,
            "error": f"Veritabanı bütünlüğü hatası: {str(e)}"
        }), 409
    except Exception as e:
        return jsonify({"success": False, "error": str(e)}), 500


# ─────────────────────────────────────────────
#  ENDPOINT 5: GET /recommendations/<user_id>
#  Kişiselleştirilmiş Kitap Tavsiye Motoru
# ─────────────────────────────────────────────
@app.route('/recommendations/<int:user_id>', methods=['GET'])
def get_recommendations(user_id):
    """
    Kullanıcının okuma geçmişine dayalı kişiselleştirilmiş kitap
    tavsiyeleri üretir.

    ALGORİTMA (Tema-Tabanlı Filtreleme):
    ─────────────────────────────────────
    1. Kullanıcının yüksek puan verdiği kitapları (rating >= 4) al.
    2. Bu kitapların LLM analizindeki temalarını çek.
    3. Her temanın ağırlıklı puanını hesapla:
         tema_skoru[tema] = Σ (o temayı içeren beğenilen kitabın puanı)
    4. Kullanıcının OKUMADIGI kitaplar için skor hesapla:
         kitap_skoru = Σ (kitabın teması ile eşleşen tema_skoru değerleri)
    5. Skorlara göre azalan sırada sırala ve döndür.

    Query Parametreleri (opsiyonel):
      ?limit=5   → Döndürülecek maksimum tavsiye sayısı (varsayılan: 10)

    Başarılı Yanıt (200):
      {
        "success": true,
        "data": [
          {
            "id": 7,
            "title": "Brave New World",
            "recommendation_score": 14,
            "matching_themes": ["Surveillance", "Freedom"],
            "analysis": { ... }
          },
          ...
        ],
        "count": 5,
        "user_theme_profile": { "Surveillance": 9, "Freedom": 5, ... }
      }
    """
    try:
        conn = get_db()

        # ── Kullanıcı kontrolü ──
        user = conn.execute(
            "SELECT id, username FROM users WHERE id = ?", (user_id,)
        ).fetchone()
        if not user:
            conn.close()
            return jsonify({
                "success": False,
                "error": "Kullanıcı bulunamadı."
            }), 404

        # ── ADIM 1: Kullanıcının beğendiği kitapları al (puan >= 4) ──
        liked_books = conn.execute(
            """SELECT rh.book_id, rh.rating, la.themes
               FROM reading_history rh
               LEFT JOIN llm_analysis la ON rh.book_id = la.book_id
               WHERE rh.user_id = ? AND rh.rating >= 4""",
            (user_id,)
        ).fetchall()

        if not liked_books:
            # Hiç yüksek puanlı kitap yoksa → 3 ve üstünü de dene
            liked_books = conn.execute(
                """SELECT rh.book_id, rh.rating, la.themes
                   FROM reading_history rh
                   LEFT JOIN llm_analysis la ON rh.book_id = la.book_id
                   WHERE rh.user_id = ? AND rh.rating >= 3""",
                (user_id,)
            ).fetchall()

        if not liked_books:
            conn.close()
            return jsonify({
                "success": True,
                "data": [],
                "count": 0,
                "message": "Henüz yeterli okuma geçmişi yok. "
                           "Lütfen kitaplara puan verin (en az 3)!"
            }), 200

        # ── ADIM 2: Tema tercih profili oluştur ──
        # Her temanın ağırlıklı puanı = o temayı içeren beğenilen kitapların puanları toplamı
        theme_scores = {}
        for book in liked_books:
            if book['themes']:
                try:
                    themes = json.loads(book['themes'])
                    for theme in themes:
                        theme = theme.strip()
                        if theme:
                            theme_scores[theme] = (
                                theme_scores.get(theme, 0) + book['rating']
                            )
                except (json.JSONDecodeError, TypeError):
                    continue

        if not theme_scores:
            conn.close()
            return jsonify({
                "success": True,
                "data": [],
                "count": 0,
                "message": "Kitap analizleri henüz yapılmamış. "
                           "Lütfen 'python analyze_all.py' komutunu çalıştırın."
            }), 200

        # ── ADIM 3: Kullanıcının okuduğu kitap ID'lerini topla ──
        read_rows = conn.execute(
            "SELECT book_id FROM reading_history WHERE user_id = ?",
            (user_id,)
        ).fetchall()
        read_ids = {row['book_id'] for row in read_rows}

        # ── ADIM 4: Okunmamış kitapları skorla ──
        if read_ids:
            placeholders = ','.join('?' * len(read_ids))
            unread_books = conn.execute(
                f"""SELECT b.*, la.themes, la.tone, la.characters, la.summary
                    FROM books b
                    LEFT JOIN llm_analysis la ON b.id = la.book_id
                    WHERE b.id NOT IN ({placeholders})""",
                tuple(read_ids)
            ).fetchall()
        else:
            unread_books = conn.execute(
                """SELECT b.*, la.themes, la.tone, la.characters, la.summary
                   FROM books b
                   LEFT JOIN llm_analysis la ON b.id = la.book_id"""
            ).fetchall()

        recommendations = []
        for book in unread_books:
            score = 0
            matching_themes = []

            if book['themes']:
                try:
                    book_themes = json.loads(book['themes'])
                    for theme in book_themes:
                        theme = theme.strip()
                        if theme in theme_scores:
                            score += theme_scores[theme]
                            matching_themes.append(theme)
                except (json.JSONDecodeError, TypeError):
                    continue

            if score > 0:
                # Analiz bilgilerini parse et
                analysis_data = None
                if book['themes']:
                    analysis_data = {
                        "themes": json.loads(book['themes']) if book['themes'] else [],
                        "tone": book['tone'],
                        "characters": (
                            json.loads(book['characters'])
                            if book['characters'] else []
                        ),
                        "summary": book['summary']
                    }

                recommendations.append({
                    "id": book['id'],
                    "title": book['title'],
                    "author": book['author'],
                    "genre": book['genre'],
                    "description": book['description'],
                    "published_year": book['published_year'],
                    "recommendation_score": score,
                    "matching_themes": matching_themes,
                    "analysis": analysis_data
                })

        # ── ADIM 5: Skorlara göre sırala ve limitle ──
        recommendations.sort(
            key=lambda x: x['recommendation_score'], reverse=True
        )
        limit = request.args.get('limit', 10, type=int)
        recommendations = recommendations[:limit]

        conn.close()

        return jsonify({
            "success": True,
            "data": recommendations,
            "count": len(recommendations),
            "user_theme_profile": theme_scores
        }), 200

    except Exception as e:
        return jsonify({"success": False, "error": str(e)}), 500


# ─────────────────────────────────────────────
#  BONUS: GET /users
#  Kullanıcı listesi (test amaçlı)
# ─────────────────────────────────────────────
@app.route('/users', methods=['GET'])
def get_users():
    """Tüm kullanıcıları listele (test ve debug için)."""
    try:
        conn = get_db()
        users = [row_to_dict(row) for row in conn.execute("SELECT * FROM users").fetchall()]
        conn.close()
        return jsonify({"success": True, "data": users, "count": len(users)}), 200
    except Exception as e:
        return jsonify({"success": False, "error": str(e)}), 500


# ─────────────────────────────────────────────
#  BONUS: GET /reading-history/<user_id>
#  Kullanıcının okuma geçmişi
# ─────────────────────────────────────────────
@app.route('/reading-history/<int:user_id>', methods=['GET'])
def get_reading_history(user_id):
    """Belirli bir kullanıcının okuma geçmişini kitap detaylarıyla döndür."""
    try:
        conn = get_db()

        user = conn.execute("SELECT id FROM users WHERE id = ?", (user_id,)).fetchone()
        if not user:
            conn.close()
            return jsonify({"success": False, "error": "Kullanıcı bulunamadı."}), 404

        history = conn.execute(
            """SELECT rh.id, rh.rating, rh.read_date,
                      b.id AS book_id, b.title, b.author, b.genre
               FROM reading_history rh
               JOIN books b ON rh.book_id = b.id
               WHERE rh.user_id = ?
               ORDER BY rh.rating DESC""",
            (user_id,)
        ).fetchall()

        conn.close()
        return jsonify({
            "success": True,
            "data": [row_to_dict(row) for row in history],
            "count": len(history)
        }), 200

    except Exception as e:
        return jsonify({"success": False, "error": str(e)}), 500


# ─────────────────────────────────────────────
#  UYGULAMA BAŞLATMA
# ─────────────────────────────────────────────
if __name__ == '__main__':
    # Veritabanı dosyasının varlığını kontrol et
    if not os.path.exists(DB_PATH):
        print(f"⚠ UYARI: Veritabanı bulunamadı: {DB_PATH}")
        print("  Lütfen önce 'python init_db.py' komutunu çalıştırın.")
    else:
        print(f"✅ Veritabanı bulundu: {DB_PATH}")

    print("\n🚀 Flask sunucusu başlatılıyor...")
    print("   http://127.0.0.1:5000\n")
    app.run(debug=True, host='0.0.0.0', port=5000)
