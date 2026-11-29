import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from urllib.error import HTTPError
from email.message import Message

import transcribe_via_api as app


class TranscriptApiTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.old_output = app.OUTPUT_DIR
        self.old_limited = app._API_RATE_LIMITED
        app.OUTPUT_DIR = Path(self.tmp.name)
        app._API_RATE_LIMITED = False

    def tearDown(self):
        app.OUTPUT_DIR = self.old_output
        app._API_RATE_LIMITED = self.old_limited
        self.tmp.cleanup()

    def test_requests_russian_and_records_actual_language(self):
        class Response:
            def __enter__(self):
                return self
            def __exit__(self, *args):
                return False
            def read(self):
                return json.dumps({
                    "language": "ru",
                    "transcript": [{"text": "Проверка текста"}],
                }).encode()

        with patch.object(app.urllib.request, "urlopen", return_value=Response()) as mocked:
            text, language = app.fetch_transcript_api("abcdefghijk")
        self.assertEqual(text, "Проверка текста")
        self.assertEqual(language, "ru")
        request = mocked.call_args.args[0]
        self.assertIn("lang=ru", request.full_url)

    def test_rate_limit_is_persisted_for_next_batch_process(self):
        headers = Message()
        headers["X-RateLimit-Reset"] = str(__import__("time").time() + 1800)
        error = HTTPError("https://example.test", 429, "rate limited", headers, None)
        with patch.object(app.urllib.request, "urlopen", side_effect=error):
            with self.assertRaises(RuntimeError):
                app.fetch_transcript_api("abcdefghijk")
        state = json.loads((Path(self.tmp.name) / "api_rate_limit.json").read_text())
        self.assertGreater(state["reset_at"], __import__("time").time())
        app._API_RATE_LIMITED = False
        with patch.object(app.urllib.request, "urlopen") as mocked:
            with self.assertRaisesRegex(RuntimeError, "cooldown active"):
                app.fetch_transcript_api("lmnopqrstuv")
            mocked.assert_not_called()


if __name__ == "__main__":
    unittest.main()
