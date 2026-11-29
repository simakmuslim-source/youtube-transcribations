import importlib
import sys
import tempfile
import types
import unittest
from pathlib import Path


# main.py only needs yt_dlp for network operations; these tests exercise pure helpers.
sys.modules.setdefault("yt_dlp", types.SimpleNamespace())
main = importlib.import_module("main")


class CaptionProcessingTests(unittest.TestCase):
    def test_vtt_cleanup_removes_timing_but_keeps_repeated_spoken_lines(self):
        sample = """WEBVTT

00:00:00.000 --> 00:00:01.000
Привет, мир!

00:00:01.000 --> 00:00:02.000
Привет, мир!

3
00:00:02.000 --> 00:00:03.000
Это <b>важно</b> &amp; полезно.
"""
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "sample.vtt"
            path.write_text(sample, encoding="utf-8")
            actual = main.clean_caption_file(path)
        self.assertEqual(
            actual,
            "Привет, мир!\nПривет, мир!\nЭто важно & полезно.",
        )

    def test_caption_language_prefers_requested_russian_track(self):
        available = {
            "en": [{"ext": "vtt"}],
            "ru": [{"ext": "vtt"}],
            "ru-en": [{"ext": "vtt"}],
        }
        self.assertEqual(main.select_caption_language(available, "ru"), "ru")

    def test_caption_language_uses_russian_variant_before_english(self):
        available = {"en": [{}], "ru-legacy": [{}]}
        self.assertEqual(main.select_caption_language(available, "ru"), "ru-legacy")

    def test_caption_language_falls_back_to_first_track_only_when_no_preference(self):
        available = {"de": [{}], "fr": [{}]}
        self.assertEqual(main.select_caption_language(available, "ru"), "de")


if __name__ == "__main__":
    unittest.main()
