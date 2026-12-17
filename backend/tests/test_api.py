import json
import tempfile
import unittest
from pathlib import Path

from backend import app as api_module
from backend.database import connect_db, initialize_database


class ApiEndpointTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.db_path = Path(self.temp.name) / "test_books.db"
        self.original_db_path = api_module.DB_PATH
        api_module.DB_PATH = str(self.db_path)
        self.addCleanup(self.restore_db_path)

        conn = connect_db(self.db_path)
        initialize_database(conn)
        conn.close()

        api_module.app.config["TESTING"] = True
        self.client = api_module.app.test_client()

    def restore_db_path(self):
        api_module.DB_PATH = self.original_db_path

    def register_user(self, username="hamza", password="secret"):
        return self.client.post(
            "/register",
            data=json.dumps({"username": username, "password": password}),
            content_type="application/json",
        )

    def add_book(self, title="1984", author="George Orwell", genre="Dystopian", description="Big Brother"):
        return self.client.post(
            "/books",
            data=json.dumps({
                "title": title,
                "author": author,
                "genre": genre,
                "description": description,
            }),
            content_type="application/json",
        )

    def test_register_and_login_flow(self):
        res = self.register_user("hamza", "123456")
        self.assertEqual(res.status_code, 201)
        data = res.get_json()
        self.assertTrue(data["success"])
        self.assertEqual(data["user"]["username"], "hamza")

        dup = self.register_user("hamza", "123456")
        self.assertEqual(dup.status_code, 409)

        login_ok = self.client.post(
            "/login",
            data=json.dumps({"username": "hamza", "password": "123456"}),
            content_type="application/json",
        )
        self.assertEqual(login_ok.status_code, 200)
        self.assertTrue(login_ok.get_json()["success"])

        login_bad = self.client.post(
            "/login",
            data=json.dumps({"username": "hamza", "password": "wrong"}),
            content_type="application/json",
        )
        self.assertEqual(login_bad.status_code, 401)

    def test_users_endpoint_hides_password_hash(self):
        self.register_user("reader", "pass123")
        res = self.client.get("/users")
        self.assertEqual(res.status_code, 200)
        users = res.get_json()["data"]
        self.assertEqual(len(users), 1)
        self.assertNotIn("password_hash", users[0])

    def test_books_crud_search_and_pagination(self):
        r1 = self.add_book("1984", "George Orwell", "Dystopian")
        r2 = self.add_book("Animal Farm", "George Orwell", "Satire")
        r3 = self.add_book("Dune", "Frank Herbert", "Sci-Fi")
        self.assertEqual(r1.status_code, 201)
        self.assertEqual(r2.status_code, 201)
        self.assertEqual(r3.status_code, 201)

        missing = self.client.get("/books/999")
        self.assertEqual(missing.status_code, 404)

        search_author = self.client.get("/books?search=Orwell")
        self.assertEqual(search_author.status_code, 200)
        self.assertEqual(search_author.get_json()["count"], 2)

        paged = self.client.get("/books?limit=2&offset=0")
        self.assertEqual(paged.status_code, 200)
        self.assertEqual(paged.get_json()["count"], 2)

        bad_book = self.client.post(
            "/books",
            data=json.dumps({"title": "No Author"}),
            content_type="application/json",
        )
        self.assertEqual(bad_book.status_code, 400)

    def test_reading_history_and_validation(self):
        user_id = self.register_user("ali", "pass123").get_json()["user"]["id"]
        book_id = self.add_book("1984", "George Orwell").get_json()["book_id"]

        bad_rating = self.client.post(
            "/reading-history",
            data=json.dumps({"user_id": user_id, "book_id": book_id, "rating": 6}),
            content_type="application/json",
        )
        self.assertEqual(bad_rating.status_code, 400)

        created = self.client.post(
            "/reading-history",
            data=json.dumps({"user_id": user_id, "book_id": book_id, "rating": 4}),
            content_type="application/json",
        )
        self.assertEqual(created.status_code, 201)

        updated = self.client.post(
            "/reading-history",
            data=json.dumps({"user_id": user_id, "book_id": book_id, "rating": 5}),
            content_type="application/json",
        )
        self.assertEqual(updated.status_code, 200)

        history = self.client.get(f"/reading-history/{user_id}")
        self.assertEqual(history.status_code, 200)
        self.assertEqual(history.get_json()["data"][0]["rating"], 5)

    def test_recommendations_cold_start_and_theme_matching(self):
        user_id = self.register_user("ayse", "pass123").get_json()["user"]["id"]
        b1 = self.add_book("1984", "George Orwell").get_json()["book_id"]
        b2 = self.add_book("Brave New World", "Aldous Huxley").get_json()["book_id"]

        cold = self.client.get(f"/recommendations/{user_id}")
        self.assertEqual(cold.status_code, 200)
        self.assertEqual(cold.get_json()["count"], 2)

        conn = connect_db(self.db_path)
        conn.execute(
            "INSERT INTO llm_analysis (book_id, themes, tone, characters, summary) VALUES (?, ?, ?, ?, ?)",
            (b1, json.dumps(["Surveillance", "Freedom"]), "Dark and dystopian", json.dumps(["Winston"]), "Summary 1"),
        )
        conn.execute(
            "INSERT INTO llm_analysis (book_id, themes, tone, characters, summary) VALUES (?, ?, ?, ?, ?)",
            (b2, json.dumps(["Surveillance", "Technology"]), "Dark and futuristic", json.dumps(["Bernard"]), "Summary 2"),
        )
        conn.commit()
        conn.close()

        self.client.post(
            "/reading-history",
            data=json.dumps({"user_id": user_id, "book_id": b1, "rating": 5}),
            content_type="application/json",
        )

        rec = self.client.get(f"/recommendations/{user_id}")
        self.assertEqual(rec.status_code, 200)
        recs = rec.get_json()["data"]
        self.assertEqual(len(recs), 1)
        self.assertEqual(recs[0]["id"], b2)
        self.assertIn("Surveillance", recs[0]["matching_themes"])
        self.assertTrue(recs[0]["reason"])


if __name__ == "__main__":
    unittest.main()