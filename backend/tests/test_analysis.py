import json
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from io import StringIO
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, call, patch

from google.genai.errors import ClientError, ServerError
from httpx import ReadTimeout
from backend.analyze_all import main, pending_books, run_analysis, with_retries

from backend.analysis_service import (
    AnalysisValidationError,
    GeminiAnalyzer,
    analysis_from_row,
    normalize_analysis,
    save_analysis,
)
from backend.database import connect_db, initialize_database
from backend.export_analyses import export_analyses


def detailed_analysis():
    return {
        "themes": ["Identity", "Power"],
        "theme_analysis": [
            {
                "theme": "Identity",
                "description": "Kahramanın benlik algısı yaşadığı baskıyla sürekli dönüşür.",
                "evidence": "Toplumsal rolü ile kişisel seçimleri arasındaki çatışma.",
            },
            {
                "theme": "Power",
                "description": "Kurumsal güç bireysel kararların sınırlarını belirler.",
                "evidence": "Yetki sahiplerinin kahramanın seçeneklerini daraltması.",
            },
        ],
        "tone": "Gerilimli ve düşünsel",
        "characters": [
            {
                "name": "Ada",
                "role": "Baş karakter",
                "traits": ["meraklı", "dirençli"],
                "development": "Edilgen bir gözlemciden karar alan bir özneye dönüşür.",
                "relationships": "Ailesi ve yöneticilerle çatışmalı bağlar kurar.",
            }
        ],
        "summary": "Ada, kendisine biçilen toplumsal rolle kişisel amaçları arasında seçim yapmak zorunda kalır. Bu süreçte iktidarın gündelik hayat üzerindeki etkisini keşfeder.",
    }


class FakeModels:
    def list(self):
        return [SimpleNamespace(name="models/gemini-test")]

    def generate_content(self, **kwargs):
        self.last = kwargs
        if "response_json_schema" in kwargs["config"]:
            return SimpleNamespace(text=json.dumps(detailed_analysis(), ensure_ascii=False))
        return SimpleNamespace(text="OK")


class AnalysisPipelineTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.db_path = Path(self.temp.name) / "books.db"
        self.conn = connect_db(self.db_path)
        self.addCleanup(self.conn.close)
        initialize_database(self.conn)
        self.book_id = self.conn.execute(
            "INSERT INTO books (title, author) VALUES ('Test Kitabı', 'Test Yazarı')"
        ).lastrowid
        self.conn.commit()

    def test_gemini_connection_and_structured_response_are_verified(self):
        client = SimpleNamespace(models=FakeModels())
        analyzer = GeminiAnalyzer(model="gemini-test", client=client)
        self.assertEqual(analyzer.verify_connection(), "gemini-test")
        analysis, raw = analyzer.analyze({
            "title": "Test Kitabı", "author": "Test Yazarı",
            "genre": "Roman", "description": "Bir dönüşüm hikâyesi.",
        })
        self.assertEqual(analysis["characters"][0]["name"], "Ada")
        self.assertEqual(json.loads(raw)["themes"], ["Identity", "Power"])
        config = client.models.last["config"]
        self.assertEqual(config["response_mime_type"], "application/json")
        self.assertEqual(config["response_json_schema"]["type"], "object")

    def test_repeated_key_assignment_is_rejected_before_connecting(self):
        with patch.dict("os.environ", {"GEMINI_API_KEY": "GEMINI_API_KEY=hidden"}):
            with self.assertRaisesRegex(RuntimeError, "iki kez"):
                GeminiAnalyzer()

    def test_invalid_api_key_is_reported_without_provider_details(self):
        err = ClientError(400, {"error": {
            "message": "hidden", "details": [{"reason": "API_KEY_INVALID"}],
        }})
        output = StringIO()
        with patch("backend.analyze_all.GeminiAnalyzer") as analyzer, redirect_stderr(output):
            analyzer.return_value.verify_connection.side_effect = err
            self.assertEqual(main(["--verify-connection"]), 1)
        self.assertIn("API_KEY_INVALID", output.getvalue())
        self.assertNotIn("hidden", output.getvalue())

    def test_invalid_or_shallow_analysis_is_rejected(self):
        bad = detailed_analysis()
        bad["theme_analysis"] = []
        with self.assertRaises(AnalysisValidationError):
            normalize_analysis(bad)

    @patch("backend.analyze_all.time.sleep")
    def test_transient_failure_retries_same_book_and_saves_once(self, sleep):
        data = detailed_analysis()
        analyzer = Mock(model="test")
        analyzer.analyze.side_effect = [
            ServerError(503, {}), ReadTimeout("timeout"), (data, json.dumps(data)),
        ]
        with redirect_stderr(StringIO()), redirect_stdout(StringIO()):
            self.assertEqual(run_analysis(self.conn, analyzer), (1, 0))
            self.assertEqual(run_analysis(self.conn, analyzer), (0, 0))
        self.assertEqual(sleep.call_args_list, [call(5), call(15)])
        self.assertEqual(analyzer.analyze.call_count, 3)
        self.assertEqual(self.conn.execute("SELECT COUNT(*) FROM llm_analysis").fetchone()[0], 1)

    @patch("backend.analyze_all.time.sleep")
    def test_failed_book_remains_pending_while_next_book_succeeds(self, sleep):
        self.conn.execute("INSERT INTO books (title, author) VALUES ('Yeni', 'Yazar')")
        self.conn.commit()
        data = detailed_analysis()
        analyzer = Mock(model="test")
        analyzer.analyze.side_effect = [ServerError(503, {})] * 4 + [(data, json.dumps(data))]
        with redirect_stderr(StringIO()), redirect_stdout(StringIO()):
            self.assertEqual(run_analysis(self.conn, analyzer, delay=0), (1, 1))
        self.assertEqual(sleep.call_args_list, [call(5), call(15), call(30)])
        self.assertEqual([b["id"] for b in pending_books(self.conn)], [self.book_id])

    @patch("backend.analyze_all.time.sleep")
    def test_sustained_outage_stops_after_three_books(self, sleep):
        self.conn.executemany("INSERT INTO books (title, author) VALUES (?, 'Yazar')",
                              [("A",), ("B",), ("C",)])
        self.conn.commit()
        analyzer = Mock(model="test")
        analyzer.analyze.side_effect = ServerError(503, {})
        with redirect_stderr(StringIO()), redirect_stdout(StringIO()):
            self.assertEqual(run_analysis(self.conn, analyzer, delay=0), (0, 3))
        self.assertEqual(analyzer.analyze.call_count, 12)
        self.assertEqual(len(pending_books(self.conn)), 4)

    @patch("backend.analyze_all.time.sleep")
    def test_quota_and_auth_errors_stop_without_retry(self, sleep):
        for code in (400, 401, 403, 429):
            analyzer = Mock(model="test")
            analyzer.analyze.side_effect = ClientError(code, {})
            with self.subTest(code=code), self.assertRaises(ClientError), redirect_stdout(StringIO()):
                run_analysis(self.conn, analyzer)
            analyzer.analyze.assert_called_once()
        sleep.assert_not_called()

    @patch("backend.analyze_all.time.sleep")
    def test_daily_limit_stops_and_reports_retry_time_without_disclosing_error(self, sleep):
        error = ClientError(429, {"error": {"message": "hidden", "details": [
            {"violations": [{"quotaId": "GenerateRequestsPerDayPerProjectPerModel-FreeTier",
                             "quotaValue": "500"}]},
            {"retryDelay": "36954s"},
        ]}})
        output = StringIO()
        with patch("backend.analyze_all.GeminiAnalyzer") as analyzer, redirect_stderr(output):
            analyzer.return_value.verify_connection.side_effect = error
            self.assertEqual(main(["--verify-connection"]), 1)
            analyzer.return_value.verify_connection.assert_called_once()
        sleep.assert_not_called()
        self.assertIn("günlük", output.getvalue())
        self.assertIn("500", output.getvalue())
        self.assertIn("tekrar zamanı", output.getvalue())
        self.assertNotIn("hidden", output.getvalue())

    @patch("backend.analyze_all.time.sleep")
    def test_minute_quota_honors_retry_delay_and_caps_attempts(self, sleep):
        error = ClientError(429, {"error": {"details": [
            {"violations": [{"quotaId": "GenerateRequestsPerMinutePerProjectPerModel"}]},
            {"retryDelay": "23.2s"},
        ]}})
        operation = Mock(side_effect=error)
        with redirect_stderr(StringIO()), self.assertRaises(ClientError):
            with_retries(operation)
        self.assertEqual(operation.call_count, 4)
        self.assertEqual(sleep.call_args_list, [call(24), call(24), call(30)])

    @patch("backend.analyze_all.time.sleep")
    def test_daily_limit_takes_priority_over_minute_limit(self, sleep):
        error = ClientError(429, {"error": {"details": [
            {"violations": [{"quotaId": "GenerateRequestsPerDay"},
                            {"quotaId": "GenerateRequestsPerMinute"}]},
            {"retryDelay": "10s"},
        ]}})
        with self.assertRaises(ClientError):
            with_retries(Mock(side_effect=error))
        sleep.assert_not_called()

    def test_valid_analysis_is_saved_read_and_exported(self):
        analysis = detailed_analysis()
        raw = json.dumps(analysis, ensure_ascii=False)
        with self.conn:
            save_analysis(self.conn, self.book_id, analysis, raw, "gemini-test")
        row = self.conn.execute(
            "SELECT * FROM llm_analysis WHERE book_id = ?", (self.book_id,)
        ).fetchone()
        parsed = analysis_from_row(row)
        self.assertEqual(parsed["themes"], ["Identity", "Power"])
        self.assertEqual(parsed["character_analysis"][0]["traits"], ["meraklı", "dirençli"])

        output = Path(self.temp.name) / "team" / "analyses.jsonl"
        self.assertEqual(export_analyses(self.db_path, output), 1)
        exported = json.loads(output.read_text(encoding="utf-8"))
        self.assertEqual(exported["book_id"], self.book_id)
        self.assertEqual(exported["model"], "gemini-test")
        self.assertNotIn("password_hash", exported)


if __name__ == "__main__":
    unittest.main()
