"""Regression checks for feature calls after the package split, without a GUI."""

import queue
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from toolbox.app import ToolboxApp
from toolbox.constants import COMPRESS_PRESETS
from toolbox.dependencies import PYMUPDF_AVAILABLE, fitz


def value(item):
    return SimpleNamespace(get=lambda: item)


class FeatureTests(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.addCleanup(self.temporary.cleanup)
        self.folder = Path(self.temporary.name)
        self.app = ToolboxApp.__new__(ToolboxApp)
        self.app.config_path = self.folder / "settings.json"
        self.app.ffmpeg_path = None
        self.app.output_dir_var = value(str(self.folder))
        self.app.ui_queue = queue.Queue()
        self.app.queue_event_log = []

    def test_configuration_round_trip_preserves_other_keys(self):
        self.app.set_config_value("output_dir", str(self.folder))
        self.app.set_config_value("compress_preset", "Quality")
        self.assertEqual(self.app.get_config_value("compress_preset"), "Quality")
        self.assertEqual(self.app.get_config_value("output_dir"), str(self.folder))

    def test_video_target_and_preset_fallback(self):
        self.app.extreme_mode_var = value(True)
        self.app.target_size_mb_var = value("2,5")
        self.app.compress_preset_var = value("unknown")
        self.assertEqual(self.app.get_compression_target_bytes(), (2621440, None))
        self.assertEqual(self.app.get_selected_compress_preset(), COMPRESS_PRESETS["Balanced"])
        self.app.target_size_mb_var = value("invalid")
        size, error = self.app.get_compression_target_bytes()
        self.assertIsNone(size)
        self.assertTrue(error)

    def test_output_collision_keeps_existing_file(self):
        existing = self.folder / "sample_compressed.mp4"
        existing.write_bytes(b"existing video")
        destination = self.app.unique_output_path(self.folder, "sample")
        self.assertNotEqual(destination, existing)
        self.assertFalse(destination.exists())
        self.assertEqual(existing.read_bytes(), b"existing video")

    def test_playlist_url_and_thumbnail_selection(self):
        self.assertEqual(
            self.app.normalize_channel_playlists_url("https://www.youtube.com/@sample/"),
            "https://www.youtube.com/@sample/playlists",
        )
        self.assertEqual(
            self.app.choose_thumbnail_url({}, "https://www.youtube.com/watch?v=abc", ""),
            "https://i.ytimg.com/vi/abc/hqdefault.jpg",
        )

    def test_download_worker_reports_success_and_progress_without_network(self):
        with (
            patch("toolbox.features.youtube.YTDLP_AVAILABLE", True),
            patch("toolbox.features.youtube.yt_dlp") as backend,
            patch.object(self.app, "resolve_ffmpeg", return_value="ffmpeg.exe"),
        ):
            download = backend.YoutubeDL.return_value.__enter__.return_value
            self.app.youtube_download_worker("https://example.invalid/video", "Video", "720p")
            options = backend.YoutubeDL.call_args.args[0]
            self.assertIn("height<=720", options["format"])
            self.assertEqual(options["merge_output_format"], "mp4")
            download.download.assert_called_once_with(["https://example.invalid/video"])
            options["progress_hooks"][0](
                {"status": "downloading", "downloaded_bytes": 5, "total_bytes": 10}
            )
        events = []
        while not self.app.ui_queue.empty():
            events.append(self.app.ui_queue.get_nowait())
        self.assertIn(("yt_progress", 50.0), events)
        self.assertTrue(any(event[0] == "yt_done" for event in events))
        self.assertEqual(self.app.queue_event_log[-1]["status"], "Done")

    @unittest.skipUnless(PYMUPDF_AVAILABLE, "PyMuPDF is required")
    def test_pdf_compression_preserves_source_and_creates_readable_output(self):
        source = self.folder / "source.pdf"
        with fitz.open() as document:
            page = document.new_page()
            page.insert_text((40, 60), "Sample document")
            document.save(source)
        original = source.read_bytes()
        output = self.app.unique_pdf_output_path(self.folder, "source")
        result = self.app.compress_pdf_with_target(source, output, 1024 * 1024)
        self.assertTrue(result["met_target"])
        self.assertEqual(source.read_bytes(), original)
        with fitz.open(output) as document:
            self.assertIn("Sample document", document[0].get_text())
