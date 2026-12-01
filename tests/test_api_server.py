"""Unit tests for API key storage and admission control.

Run with: python -m unittest discover -s tests
"""
import hashlib
import sqlite3
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from assistant import api_server


class ApiKeyTests(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.db_path = Path(self.temp_dir.name) / "api_keys.sqlite3"
        self.db_patch = patch.object(api_server, "DB_PATH", self.db_path)
        self.db_patch.start()

    def tearDown(self):
        self.db_patch.stop()
        self.temp_dir.cleanup()

    def test_key_is_only_stored_as_hash_and_can_be_revoked(self):
        token = api_server.create_key("unit-test", rpm=7)
        digest = hashlib.sha256(token.encode("utf-8")).hexdigest()
        conn = sqlite3.connect(self.db_path)
        try:
            rows = conn.execute(
                "SELECT prefix, secret_hash, rpm FROM api_keys"
            ).fetchall()
        finally:
            # sqlite3.Connection as a context manager commits/rolls back,
            # but does not close the connection. Close it before TemporaryDirectory cleanup
            # because Windows does not allow deleting an open SQLite database.
            conn.close()
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0][1], digest)
        self.assertNotEqual(rows[0][1], token)
        self.assertEqual(rows[0][2], 7)
        self.assertTrue(api_server.revoke_key(rows[0][0]))
        self.assertFalse(api_server.revoke_key(rows[0][0]))

    def test_task_profile_is_saved_and_loaded(self):
        profile_path = Path(self.temp_dir.name) / "api_profile.json"
        with patch.object(api_server, "PROFILE_PATH", profile_path):
            api_server.save_profile("Reviews", "Analyze customer reviews", "You classify reviews.")
            self.assertEqual(api_server.load_profile(), {
                "task_prompt": "You classify reviews.", "name": "Reviews"
            })
            with self.assertRaises(ValueError):
                api_server.save_profile("bad", "purpose", "x" * 12001)

    def test_invalid_key_parameters_are_rejected(self):
        with self.assertRaises(ValueError):
            api_server.create_key(" ", rpm=10)
        with self.assertRaises(ValueError):
            api_server.create_key("valid", rpm=0)


class ModelDiscoveryTests(unittest.TestCase):
    def test_every_accepted_model_is_discoverable(self):
        listed = {item["id"] for item in api_server.AVAILABLE_MODELS}
        self.assertEqual(listed, set(api_server.MODEL_ALIASES))
        self.assertIn("auto", listed)


class CorsTests(unittest.TestCase):
    def test_only_local_crosshair_origins_are_allowed(self):
        handler = object.__new__(api_server.ApiHandler)
        handler.headers = {"Origin": "http://localhost:5500"}
        self.assertEqual(handler._cors_headers()["Access-Control-Allow-Origin"], "http://localhost:5500")
        handler.headers = {"Origin": "http://127.0.0.1:5500"}
        self.assertEqual(handler._cors_headers()["Access-Control-Allow-Origin"], "http://127.0.0.1:5500")
        for origin in ("null", "https://example.com", "http://localhost:8000"):
            handler.headers = {"Origin": origin}
            self.assertEqual(handler._cors_headers(), {})


class AdmissionControlTests(unittest.TestCase):
    def setUp(self):
        with api_server._rate_lock:
            api_server._rate_events.clear()

    def test_per_key_rate_limit(self):
        key = {"id": "test-key", "rpm": 2}
        self.assertTrue(api_server._allow_request(key))
        self.assertTrue(api_server._allow_request(key))
        self.assertFalse(api_server._allow_request(key))

    def test_model_slot_is_exclusive(self):
        self.assertTrue(api_server._inference_slot.acquire(blocking=False))
        try:
            self.assertFalse(api_server._inference_slot.acquire(blocking=False))
        finally:
            api_server._inference_slot.release()


if __name__ == "__main__":
    unittest.main()