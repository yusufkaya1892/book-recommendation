import os
import json
import sqlite3
from datetime import datetime

from flask import Flask, request, jsonify
from flask_cors import CORS
from dotenv import load_dotenv
from werkzeug.security import generate_password_hash, check_password_hash

from backend.analysis_service import analysis_from_row

load_dotenv()

app = Flask(__name__)
CORS(app)

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DB_PATH = os.path.join(BASE_DIR, 'books.db')


def get_db():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    return conn


def row_to_dict(row):
    if row is None:
        return None
    return dict(row)


def safe_json_list(value):
    """Bozuk eski analiz kaydı öneri endpoint'ini çökertmesin."""
    try:
        parsed = json.loads(value or "[]")
    except (json.JSONDecodeError, TypeError):
        return []
    return parsed if isinstance(parsed, list) else []


@app.route('/register', methods=['POST'])
def register():
    conn = None
    try:
        data = request.get_json()
        if not data:
            return jsonify({"success": False, "error": "Request body boş veya geçersiz JSON."}), 400

        username = str(data.get('username', '')).strip()
        password = str(data.get('password', ''))

        if not username or not password:
            return jsonify({"success": False, "error": "Kullanıcı adı ve şifre zorunludur."}), 400

        if len(password) < 4:
            return jsonify({"success": False, "error": "Şifre en az 4 karakter olmalıdır."}), 400

        password_hash = generate_password_hash(password)
        conn = get_db()
        cursor = conn.execute(
            "INSERT INTO users (username, password_hash) VALUES (?, ?)",
            (username, password_hash)
        )
        conn.commit()
        user_id = cursor.lastrowid

        return jsonify({
            "success": True,
            "message": "Kayıt başarılı.",
            "user": {"id": user_id, "username": username}
        }), 201
    except sqlite3.IntegrityError:
        return jsonify({"success": False, "error": "Bu kullanıcı adı zaten alınmış."}), 409
    except Exception as e:
        return jsonify({"success": False, "error": str(e)}), 500
    finally:
        if conn:
            conn.close()


@app.route('/login', methods=['POST'])
def login():
    conn = None
    try:
        data = request.get_json()
        if not data:
            return jsonify({"success": False, "error": "Request body boş veya geçersiz JSON."}), 400

        username = str(data.get('username', '')).strip()
        password = str(data.get('password', ''))

        if not username or not password:
            return jsonify({"success": False, "error": "Kullanıcı adı ve şifre zorunludur."}), 400

        conn = get_db()
        user = conn.execute(
            "SELECT id, username, password_hash FROM users WHERE username = ?",
            (username,)
        ).fetchone()

        if not user or not user['password_hash'] or not check_password_hash(user['password_hash'], password):
            return jsonify({"success": False, "error": "Geçersiz kullanıcı adı veya şifre."}), 401

        return jsonify({
            "success": True,
            "message": "Giriş başarılı.",
            "user": {"id": user['id'], "username": user['username']}
        }), 200
    except Exception as e:
        return jsonify({"success": False, "error": str(e)}), 500
    finally:
        if conn:
            conn.close()


@app.route('/books', methods=['GET'])
def get_books():
    conn = None
    try:
        conn = get_db()
        query = "SELECT * FROM books"
        params = []
        conditions = []

        genre = request.args.get('genre')
        author = request.args.get('author')
        search = request.args.get('search')
        limit = request.args.get('limit', type=int)
        offset = request.args.get('offset', default=0, type=int)

        if genre:
            conditions.append("genre LIKE ?")
            params.append(f"%{genre}%")
        if author:
            conditions.append("author LIKE ?")
            params.append(f"%{author}%")
        if search:
            conditions.append("(title LIKE ? OR author LIKE ?)")
            params.extend([f"%{search}%", f"%{search}%"])

        if conditions:
            query += " WHERE " + " AND ".join(conditions)

        query += " ORDER BY title ASC"

        if limit is not None and limit > 0:
            query += " LIMIT ? OFFSET ?"
            params.extend([limit, max(offset, 0)])

        cursor = conn.execute(query, params)
        books = [row_to_dict(row) for row in cursor.fetchall()]

        return jsonify({
            "success": True,
            "data": books,
            "count": len(books)
        }), 200
    except Exception as e:
        return jsonify({"success": False, "error": str(e)}), 500
    finally:
        if conn:
            conn.close()


@app.route('/books', methods=['POST'])
def add_book():
    conn = None
    try:
        data = request.get_json()
        if not data:
            return jsonify({"success": False, "error": "Request body boş veya geçersiz JSON."}), 400

        for field in ['title', 'author']:
            if field not in data or not str(data[field]).strip():
                return jsonify({"success": False, "error": f"'{field}' alanı zorunludur ve boş bırakılamaz."}), 400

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

        return jsonify({
            "success": True,
            "message": "Kitap başarıyla eklendi.",
            "book_id": book_id
        }), 201
    except sqlite3.IntegrityError as e:
        return jsonify({"success": False, "error": f"Bu kitap zaten mevcut veya veri bütünlüğü hatası: {str(e)}"}), 409
    except Exception as e:
        return jsonify({"success": False, "error": str(e)}), 500
    finally:
        if conn:
            conn.close()


@app.route('/books/<int:book_id>', methods=['GET'])
def get_book(book_id):
    conn = None
    try:
        conn = get_db()
        book = conn.execute("SELECT * FROM books WHERE id = ?", (book_id,)).fetchone()

        if not book:
            return jsonify({"success": False, "error": "Kitap bulunamadı."}), 404

        book_data = row_to_dict(book)
        analysis = conn.execute("SELECT * FROM llm_analysis WHERE book_id = ?", (book_id,)).fetchone()

        book_data['analysis'] = analysis_from_row(analysis)

        return jsonify({"success": True, "data": book_data}), 200
    except Exception as e:
        return jsonify({"success": False, "error": str(e)}), 500
    finally:
        if conn:
            conn.close()


@app.route('/reading-history', methods=['POST'])
def add_reading_history():
    conn = None
    try:
        data = request.get_json()
        if not data:
            return jsonify({"success": False, "error": "Request body boş veya geçersiz JSON."}), 400

        for field in ['user_id', 'book_id', 'rating']:
            if field not in data:
                return jsonify({"success": False, "error": f"'{field}' alanı zorunludur."}), 400

        rating = data['rating']
        if isinstance(rating, bool) or not isinstance(rating, int) or not 1 <= rating <= 5:
            return jsonify({"success": False, "error": "Puan (rating) 1 ile 5 arasında tam sayı olmalıdır."}), 400

        conn = get_db()
        user = conn.execute("SELECT id FROM users WHERE id = ?", (data['user_id'],)).fetchone()
        if not user:
            return jsonify({"success": False, "error": f"ID={data['user_id']} olan kullanıcı bulunamadı."}), 404

        book = conn.execute("SELECT id FROM books WHERE id = ?", (data['book_id'],)).fetchone()
        if not book:
            return jsonify({"success": False, "error": f"ID={data['book_id']} olan kitap bulunamadı."}), 404

        existing = conn.execute(
            "SELECT id FROM reading_history WHERE user_id = ? AND book_id = ?",
            (data['user_id'], data['book_id'])
        ).fetchone()

        now = datetime.now().isoformat()

        if existing:
            conn.execute(
                """UPDATE reading_history
                   SET rating = ?, read_at = ?
                   WHERE user_id = ? AND book_id = ?""",
                (int(rating), now, data['user_id'], data['book_id'])
            )
            conn.commit()
            return jsonify({"success": True, "message": "Okuma geçmişi güncellendi."}), 200

        conn.execute(
            """INSERT INTO reading_history (user_id, book_id, rating, read_at)
               VALUES (?, ?, ?, ?)""",
            (data['user_id'], data['book_id'], int(rating), now)
        )
        conn.commit()

        return jsonify({"success": True, "message": "Okuma geçmişi başarıyla eklendi."}), 201
    except sqlite3.IntegrityError as e:
        return jsonify({"success": False, "error": f"Veritabanı bütünlüğü hatası: {str(e)}"}), 409
    except Exception as e:
        return jsonify({"success": False, "error": str(e)}), 500
    finally:
        if conn:
            conn.close()


@app.route('/recommendations/<int:user_id>', methods=['GET'])
def get_recommendations(user_id):
    conn = None
    try:
        conn = get_db()
        limit = request.args.get('limit', 10, type=int)
        if limit is None or not 1 <= limit <= 100:
            return jsonify({"success": False, "error": "limit 1 ile 100 arasında olmalıdır."}), 400

        user = conn.execute("SELECT id, username FROM users WHERE id = ?", (user_id,)).fetchone()
        if not user:
            return jsonify({"success": False, "error": "Kullanıcı bulunamadı."}), 404

        read_ids = {
            row['book_id'] for row in conn.execute(
                "SELECT book_id FROM reading_history WHERE user_id = ?", (user_id,)
            ).fetchall()
        }

        liked_books = conn.execute(
            """SELECT rh.book_id, rh.rating, la.themes, la.tone
               FROM reading_history rh
               LEFT JOIN llm_analysis la ON rh.book_id = la.book_id
               WHERE rh.user_id = ? AND rh.rating >= 4""",
            (user_id,)
        ).fetchall()

        if not liked_books:
            liked_books = conn.execute(
                """SELECT rh.book_id, rh.rating, la.themes, la.tone
                   FROM reading_history rh
                   LEFT JOIN llm_analysis la ON rh.book_id = la.book_id
                   WHERE rh.user_id = ? AND rh.rating >= 3""",
                (user_id,)
            ).fetchall()

        if not liked_books:
            unread_clause = ""
            params = []
            if read_ids:
                placeholders = ','.join('?' * len(read_ids))
                unread_clause = f"WHERE b.id NOT IN ({placeholders})"
                params.extend(sorted(read_ids))
            fallback_books = conn.execute(
                f"""SELECT b.*, la.themes, la.tone, la.characters, la.summary,
                          AVG(rh.rating) AS avg_rating, COUNT(rh.id) AS rating_count
                   FROM books b
                   LEFT JOIN llm_analysis la ON b.id = la.book_id
                   LEFT JOIN reading_history rh ON b.id = rh.book_id
                   {unread_clause}
                   GROUP BY b.id
                   ORDER BY avg_rating DESC, rating_count DESC, b.id ASC
                   LIMIT ?""",
                (*params, limit)
            ).fetchall()
            data = []
            for book in fallback_books:
                analysis_data = None
                if book['themes']:
                    analysis_data = {
                        "themes": safe_json_list(book['themes']),
                        "tone": book['tone'],
                        "characters": safe_json_list(book['characters']),
                        "summary": book['summary']
                    }
                data.append({
                    "id": book['id'],
                    "title": book['title'],
                    "author": book['author'],
                    "genre": book['genre'],
                    "description": book['description'],
                    "published_year": book['published_year'],
                    "cover_url": book['cover_url'],
                    "cover_url_small": book['cover_url_small'],
                    "cover_url_medium": book['cover_url_medium'],
                    "recommendation_score": 0,
                    "matching_themes": [],
                    "reason": "Yeni kullanıcılar için popüler kitap önerisi",
                    "score_breakdown": {"themes": {}, "tone_bonus": 0},
                    "analysis": analysis_data
                })
            return jsonify({
                "success": True,
                "data": data,
                "count": len(data),
                "user_theme_profile": {},
                "message": "Henüz okuma geçmişi yok, popüler kitaplar listelendi."
            }), 200

        theme_scores = {}
        tone_keywords = set()
        for book in liked_books:
            weight = book['rating'] * 1.5 if book['rating'] == 5 else book['rating']
            for theme in safe_json_list(book['themes']):
                if isinstance(theme, str) and theme.strip():
                    theme = theme.strip()
                    theme_scores[theme] = theme_scores.get(theme, 0) + weight
            if book['tone']:
                for word in book['tone'].lower().split():
                    if len(word) > 3:
                        tone_keywords.add(word.strip(".,!?:;"))

        if not theme_scores:
            return jsonify({
                "success": True,
                "data": [],
                "count": 0,
                "message": "Kitap analizleri henüz yapılmamış."
            }), 200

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

            for theme in safe_json_list(book['themes']):
                if isinstance(theme, str):
                    theme = theme.strip()
                    if theme in theme_scores:
                        score += theme_scores[theme]
                        matching_themes.append(theme)

            tone_match = False
            if book['tone'] and tone_keywords:
                book_tone_words = {w.strip(".,!?:;") for w in book['tone'].lower().split()}
                if book_tone_words & tone_keywords:
                    score += 2
                    tone_match = True

            if score > 0:
                analysis_data = {
                    "themes": safe_json_list(book['themes']),
                    "tone": book['tone'],
                    "characters": safe_json_list(book['characters']),
                    "summary": book['summary']
                }
                reason_parts = []
                if matching_themes:
                    reason_parts.append("Ortak temalar: " + ", ".join(matching_themes))
                if tone_match:
                    reason_parts.append("Benzer anlatım tonu")
                recommendations.append({
                    "id": book['id'],
                    "title": book['title'],
                    "author": book['author'],
                    "genre": book['genre'],
                    "description": book['description'],
                    "published_year": book['published_year'],
                    "cover_url": book['cover_url'],
                    "cover_url_small": book['cover_url_small'],
                    "cover_url_medium": book['cover_url_medium'],
                    "recommendation_score": round(score, 2),
                    "matching_themes": matching_themes,
                    "reason": " | ".join(reason_parts),
                    "score_breakdown": {
                        "themes": {theme: round(theme_scores[theme], 2) for theme in matching_themes},
                        "tone_bonus": 2 if tone_match else 0,
                    },
                    "analysis": analysis_data
                })

        recommendations.sort(key=lambda x: (-x['recommendation_score'], x['title'].casefold(), x['id']))
        recommendations = recommendations[:limit]

        return jsonify({
            "success": True,
            "data": recommendations,
            "count": len(recommendations),
            "user_theme_profile": {k: round(v, 2) for k, v in theme_scores.items()}
        }), 200
    except Exception as e:
        return jsonify({"success": False, "error": str(e)}), 500
    finally:
        if conn:
            conn.close()


@app.route('/users', methods=['GET'])
def get_users():
    conn = None
    try:
        conn = get_db()
        users = [
            row_to_dict(row)
            for row in conn.execute("SELECT id, username, created_at FROM users").fetchall()
        ]
        return jsonify({"success": True, "data": users, "count": len(users)}), 200
    except Exception as e:
        return jsonify({"success": False, "error": str(e)}), 500
    finally:
        if conn:
            conn.close()


@app.route('/reading-history/<int:user_id>', methods=['GET'])
def get_reading_history(user_id):
    conn = None
    try:
        conn = get_db()
        user = conn.execute("SELECT id FROM users WHERE id = ?", (user_id,)).fetchone()
        if not user:
            return jsonify({"success": False, "error": "Kullanıcı bulunamadı."}), 404

        history = conn.execute(
            """SELECT rh.id, rh.rating, rh.read_at,
                      b.id AS book_id, b.title, b.author, b.genre
               FROM reading_history rh
               JOIN books b ON rh.book_id = b.id
               WHERE rh.user_id = ?
               ORDER BY rh.rating DESC""",
            (user_id,)
        ).fetchall()

        return jsonify({
            "success": True,
            "data": [row_to_dict(row) for row in history],
            "count": len(history)
        }), 200
    except Exception as e:
        return jsonify({"success": False, "error": str(e)}), 500
    finally:
        if conn:
            conn.close()


if __name__ == '__main__':
    app.run(debug=True, host='0.0.0.0', port=5000)
