"""Tests for downloader.py — all core download logic."""

import os
import sys
import tempfile
import threading
import unittest
from unittest.mock import MagicMock, patch
import downloader

# Add repo root to path so we can import downloader
_REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, _REPO)

# We need a stub for yt_dlp before importing downloader, since it does
# `import yt_dlp` at module level.  If yt_dlp is installed this is a no-op.
if "yt_dlp" not in sys.modules:
    sys.modules["yt_dlp"] = MagicMock()
    sys.modules["yt_dlp.utils"] = MagicMock()


class _FakeCancelled(Exception):
    """Real exception used to stand in for yt_dlp.utils.DownloadCancelled."""


class TestGetFormatString(unittest.TestCase):
    """Tests for get_format_string()."""

    def test_audio(self):
        self.assertEqual(downloader.get_format_string("audio"), "bestaudio/best")

    def test_best(self):
        self.assertEqual(downloader.get_format_string("best"), "bestvideo+bestaudio/best")

    def test_1080p(self):
        self.assertEqual(downloader.get_format_string("1080p"),
                         "bestvideo[height<=1080]+bestaudio/best[height<=1080]")

    def test_720p(self):
        self.assertEqual(downloader.get_format_string("720p"),
                         "bestvideo[height<=720]+bestaudio/best[height<=720]")

    def test_480p(self):
        self.assertEqual(downloader.get_format_string("480p"),
                         "bestvideo[height<=480]+bestaudio/best[height<=480]")

    def test_unknown_falls_back_to_best(self):
        self.assertEqual(downloader.get_format_string("garbage"),
                         "bestvideo+bestaudio/best")

    def test_custom_uses_provided_format(self):
        self.assertEqual(downloader.get_format_string("custom", "bestvideo+bestaudio"),
                         "bestvideo+bestaudio")

    def test_custom_empty_falls_back_to_best(self):
        self.assertEqual(downloader.get_format_string("custom"),
                         "bestvideo+bestaudio/best")
        self.assertEqual(downloader.get_format_string("custom", "   "),
                         "bestvideo+bestaudio/best")

    def test_custom_strips_whitespace(self):
        self.assertEqual(downloader.get_format_string("custom", "  best  "),
                         "best")


class TestGetPostprocessors(unittest.TestCase):
    """Tests for get_postprocessors()."""

    def test_audio_returns_mp3_converter(self):
        pp = downloader.get_postprocessors("audio")
        self.assertEqual(len(pp), 1)
        self.assertEqual(pp[0]["key"], "FFmpegVideoConvertor")
        self.assertEqual(pp[0]["preferedformat"], "mp3")

    def test_non_audio_returns_empty(self):
        for mode in ("best", "1080p", "720p", "480p", "custom"):
            self.assertEqual(downloader.get_postprocessors(mode), [])


class TestParseTime(unittest.TestCase):
    """Tests for parse_time()."""

    def test_hhmmss(self):
        self.assertAlmostEqual(downloader.parse_time("01:23:45"), 5025.0)

    def test_mmss(self):
        self.assertAlmostEqual(downloader.parse_time("05:00"), 300.0)

    def test_empty_returns_none(self):
        self.assertIsNone(downloader.parse_time(""))
        self.assertIsNone(downloader.parse_time("   "))

    def test_invalid_returns_none(self):
        self.assertIsNone(downloader.parse_time("not-a-time"))
        self.assertIsNone(downloader.parse_time("1:2:3:4"))

    def test_strips_whitespace(self):
        self.assertAlmostEqual(downloader.parse_time("  01:00  "), 60.0)

    def test_float_seconds(self):
        self.assertAlmostEqual(downloader.parse_time("00:00:1.5"), 1.5)


class TestValidateFfmpeg(unittest.TestCase):
    """Tests for validate_ffmpeg()."""

    def test_missing_directory(self):
        result = downloader.validate_ffmpeg("/nonexistent/path")
        self.assertIn("not found", result)

    def test_empty_directory(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            result = downloader.validate_ffmpeg(tmpdir)
            self.assertIn("binary not found", result)

    def test_directory_with_ffmpeg(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            ff = os.path.join(tmpdir, "ffmpeg")
            with open(ff, "w") as f:
                f.write("#!/bin/sh\necho ffmpeg version 6.0")
            os.chmod(ff, 0o755)

            with patch("subprocess.run") as mock_run:
                mock_run.return_value = MagicMock(returncode=0, stdout="ffmpeg version 6.0")
                result = downloader.validate_ffmpeg(tmpdir)
                self.assertEqual(result, "")

    def test_directory_with_ffmpeg_exe(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            ff = os.path.join(tmpdir, "ffmpeg.exe")
            with open(ff, "w") as f:
                f.write("fake ffmpeg exe")

            with patch("subprocess.run") as mock_run:
                mock_run.return_value = MagicMock(returncode=0)
                result = downloader.validate_ffmpeg(tmpdir)
                self.assertEqual(result, "")

    def test_ffmpeg_nonzero_exit(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            ff = os.path.join(tmpdir, "ffmpeg")
            with open(ff, "w") as f:
                f.write("#!/bin/sh\nexit 1")
            os.chmod(ff, 0o755)

            with patch("subprocess.run") as mock_run:
                mock_run.return_value = MagicMock(returncode=1, stderr="segfault")
                result = downloader.validate_ffmpeg(tmpdir)
                self.assertIn("failed to run", result)


class TestLogCollector(unittest.TestCase):
    """Tests for LogCollector."""

    def test_info_message_collected(self):
        logger = downloader.LogCollector()
        logger.info("hello")
        self.assertEqual(logger.entries, ["hello"])

    def test_warning_prefixed(self):
        logger = downloader.LogCollector()
        logger.warning("oops")
        self.assertEqual(logger.entries, ["WARNING: oops"])

    def test_error_prefixed(self):
        logger = downloader.LogCollector()
        logger.error("boom")
        self.assertEqual(logger.entries, ["ERROR: boom"])

    def test_debug_download_messages_collected(self):
        logger = downloader.LogCollector()
        logger.debug("[download] 50% of 10MB")
        self.assertEqual(len(logger.entries), 1)

    def test_debug_non_download_ignored(self):
        logger = downloader.LogCollector()
        logger.debug("[youtube] some info")
        self.assertEqual(logger.entries, [])


class TestBuildOpts(unittest.TestCase):
    """Tests for build_opts()."""

    def test_basic_opts_structure(self):
        opts = downloader.build_opts("best")
        self.assertIn("format", opts)
        self.assertIn("outtmpl", opts)
        self.assertIn("ffmpeg_location", opts)
        self.assertTrue(opts["ignoreconfig"])
        self.assertTrue(opts["noplaylist"])

    def test_mode_applied(self):
        opts = downloader.build_opts("audio")
        self.assertEqual(opts["format"], "bestaudio/best")
        self.assertEqual(opts["postprocessors"][0]["key"], "FFmpegVideoConvertor")

    def test_custom_format_applied(self):
        opts = downloader.build_opts("custom", custom_format="bestvideo[height<=1440]+bestaudio")
        self.assertEqual(opts["format"], "bestvideo[height<=1440]+bestaudio")
        self.assertNotIn("postprocessors", opts)

    # def test_custom_paths(self):
    #     opts = downloader.build_opts("best", ffmpeg_path="/custom/ff", download_dir="/custom/dl")
    #     self.assertEqual(opts["ffmpeg_location"], "/custom/ff")
    #     self.assertIn("/custom/dl", opts["outtmpl"])

    def test_progress_hook_added(self):
        hook = lambda d: None
        opts = downloader.build_opts("best", progress_hook=hook)
        self.assertIn(hook, opts["progress_hooks"])

    def test_logger_added(self):
        logger = downloader.LogCollector()
        opts = downloader.build_opts("best", logger=logger)
        self.assertIs(opts["logger"], logger)

    def test_timeframe_sets_download_ranges(self):
        opts = downloader.build_opts("best", start_time="01:00", end_time="02:00")
        self.assertIn("download_ranges", opts)
        self.assertTrue(opts["force_keyframes_at_cuts"])

    def test_no_timeframe_no_ranges(self):
        opts = downloader.build_opts("best")
        self.assertNotIn("download_ranges", opts)

    def test_overwrite_default_false(self):
        opts = downloader.build_opts("best")
        self.assertFalse(opts["overwrites"])

    def test_overwrite_enabled(self):
        opts = downloader.build_opts("best", overwrite=True)
        self.assertTrue(opts["overwrites"])

    def test_invalid_start_time_ignores_ranges(self):
        opts = downloader.build_opts("best", start_time="not-a-time")
        self.assertNotIn("download_ranges", opts)

    def test_cancel_event_adds_cancel_and_postprocessor_hooks(self):
        ev = threading.Event()
        opts = downloader.build_opts("best", cancel_event=ev)
        self.assertIn("progress_hooks", opts)
        self.assertIn("postprocessor_hooks", opts)
        self.assertIs(opts["progress_hooks"][0], opts["postprocessor_hooks"][0])

    def test_cancel_event_wraps_user_progress_hook(self):
        ev = threading.Event()
        calls = []
        opts = downloader.build_opts(
            "best", progress_hook=lambda d: calls.append(d), cancel_event=ev
        )
        opts["progress_hooks"][0]({"status": "downloading"})
        self.assertEqual(len(calls), 1)

    def test_cancel_hook_raises_when_event_set(self):
        ev = threading.Event()
        ev.set()
        with patch("yt_dlp.utils.DownloadCancelled", _FakeCancelled):
            opts = downloader.build_opts("best", cancel_event=ev)
        with self.assertRaises(_FakeCancelled):
            opts["progress_hooks"][0]({"status": "downloading"})

    def test_cancel_hook_does_not_raise_when_event_unset(self):
        ev = threading.Event()
        with patch("yt_dlp.utils.DownloadCancelled", _FakeCancelled):
            opts = downloader.build_opts("best", cancel_event=ev)
        opts["progress_hooks"][0]({"status": "downloading"})


class TestCancelMessage(unittest.TestCase):
    """Tests for the cancellation message constant."""

    def test_cancel_message_defined(self):
        self.assertEqual(downloader.CANCEL_MESSAGE, "Download cancelled by user.")


class TestDownloadOne(unittest.TestCase):
    """Tests for download_one()."""

    @patch.object(downloader, "build_opts")
    @patch("yt_dlp.YoutubeDL")
    def test_successful_download(self, MockYDL, mock_build):
        mock_build.return_value = {"format": "best"}
        instance = MockYDL.return_value.__enter__.return_value

        url, ok, err = downloader.download_one("https://example.com/video", "best")
        self.assertTrue(ok)
        self.assertIsNone(err)
        instance.download.assert_called_once_with(["https://example.com/video"])

    @patch.object(downloader, "build_opts")
    @patch("yt_dlp.YoutubeDL")
    def test_failed_download(self, MockYDL, mock_build):
        mock_build.return_value = {"format": "best"}
        instance = MockYDL.return_value.__enter__.return_value
        instance.download.side_effect = RuntimeError("network error")

        url, ok, err = downloader.download_one("https://example.com/video", "best")
        self.assertFalse(ok)
        self.assertIn("network error", err)

    @patch.object(downloader, "build_opts")
    @patch("yt_dlp.YoutubeDL")
    def test_passes_params_through(self, MockYDL, mock_build):
        mock_build.return_value = {}
        instance = MockYDL.return_value.__enter__.return_value

        downloader.download_one("url", "1080p", start_time="01:00", end_time="02:00",
                                ffmpeg_path="/ff", download_dir="/dl")
        mock_build.assert_called_once_with(
            "1080p", progress_hook=None, start_time="01:00", end_time="02:00",
            ffmpeg_path="/ff", download_dir="/dl", logger=None, overwrite=False,
            cancel_event=None, custom_format=None,
        )

    @patch.object(downloader, "build_opts")
    @patch("yt_dlp.YoutubeDL")
    def test_custom_format_forwarded_to_build_opts(self, MockYDL, mock_build):
        mock_build.return_value = {}
        downloader.download_one("url", "custom", custom_format="bestvideo+bestaudio")
        _, kwargs = mock_build.call_args
        self.assertEqual(kwargs["custom_format"], "bestvideo+bestaudio")

    def test_cancel_event_set_before_start_returns_cancelled(self):
        ev = threading.Event()
        ev.set()
        url, ok, err = downloader.download_one("url", "best", cancel_event=ev)
        self.assertFalse(ok)
        self.assertEqual(err, downloader.CANCEL_MESSAGE)

    @patch.object(downloader, "build_opts")
    @patch("yt_dlp.YoutubeDL")
    def test_cancel_during_download_classified_as_cancelled(self, MockYDL, mock_build):
        ev = threading.Event()
        mock_build.return_value = {"format": "best"}
        instance = MockYDL.return_value.__enter__.return_value

        def abort_download(*args):
            ev.set()
            raise RuntimeError("hook cancelled")

        instance.download.side_effect = abort_download
        url, ok, err = downloader.download_one("url", "best", cancel_event=ev)
        self.assertFalse(ok)
        self.assertEqual(err, downloader.CANCEL_MESSAGE)

    @patch.object(downloader, "build_opts")
    @patch("yt_dlp.YoutubeDL")
    def test_cancel_event_forwarded_to_build_opts(self, MockYDL, mock_build):
        mock_build.return_value = {}
        ev = threading.Event()
        downloader.download_one("url", "best", cancel_event=ev)
        _, kwargs = mock_build.call_args
        self.assertIs(kwargs["cancel_event"], ev)


class TestDownloadBatch(unittest.TestCase):
    """Tests for download_batch()."""

    @patch.object(downloader, "download_one")
    def test_single_url_delegates_to_download_one(self, mock_dl):
        mock_dl.return_value = ("url1", True, None)
        results = downloader.download_batch(["url1"], "best")
        mock_dl.assert_called_once()
        self.assertEqual(len(results), 1)
        self.assertTrue(results[0][1])

    @patch.object(downloader, "download_one")
    def test_multiple_urls_parallel(self, mock_dl):
        mock_dl.side_effect = [
            ("url1", True, None),
            ("url2", True, None),
        ]
        results = downloader.download_batch(["url1", "url2"], "best")
        self.assertEqual(len(results), 2)
        self.assertTrue(all(r[1] for r in results))

    @patch.object(downloader, "download_one")
    def test_single_url_forwards_cancel_event(self, mock_dl):
        mock_dl.return_value = ("u", True, None)
        ev = threading.Event()
        downloader.download_batch(["u"], "best", cancel_event=ev)
        _, kwargs = mock_dl.call_args
        self.assertIs(kwargs["cancel_event"], ev)

    @patch.object(downloader, "download_one")
    def test_multiple_urls_forward_cancel_event(self, mock_dl):
        mock_dl.side_effect = [("u1", True, None), ("u2", True, None)]
        ev = threading.Event()
        downloader.download_batch(["u1", "u2"], "best", cancel_event=ev)
        for call in mock_dl.call_args_list:
            self.assertIs(call.kwargs["cancel_event"], ev)

    @patch.object(downloader, "download_one")
    def test_single_url_forwards_custom_format(self, mock_dl):
        mock_dl.return_value = ("u", True, None)
        downloader.download_batch(["u"], "custom", custom_format="bestvideo+bestaudio")
        _, kwargs = mock_dl.call_args
        self.assertEqual(kwargs["custom_format"], "bestvideo+bestaudio")


class TestCheckForUpdates(unittest.TestCase):
    """Tests for check_for_updates()."""

    @patch("subprocess.run")
    def test_already_up_to_date(self, mock_run):
        mock_run.return_value = MagicMock(
            returncode=0, stdout="Requirement already satisfied"
        )
        result = downloader.check_for_updates()
        self.assertIn("up to date", result)

    @patch("subprocess.run")
    def test_successfully_installed(self, mock_run):
        mock_run.return_value = MagicMock(
            returncode=0, stdout="Successfully installed yt-dlp-999.0.0"
        )
        result = downloader.check_for_updates()
        self.assertIn("Updated", result)

    @patch("subprocess.run")
    def test_exception_caught(self, mock_run):
        mock_run.side_effect = OSError("network down")
        result = downloader.check_for_updates()
        self.assertIn("failed", result)


class TestConstants(unittest.TestCase):
    """Tests for module-level constants."""

    def test_modes_dict(self):
        self.assertIn("best", downloader.MODES.values())
        self.assertIn("audio", downloader.MODES.values())
        self.assertIn("custom", downloader.MODES.values())
        self.assertEqual(len(downloader.MODES), 6)

    def test_max_workers_positive(self):
        self.assertGreater(downloader.MAX_WORKERS, 0)

    def test_default_paths_are_absolute(self):
        self.assertTrue(os.path.isabs(downloader.DEFAULT_FFMPEG_PATH))
        self.assertTrue(os.path.isabs(downloader.DEFAULT_DOWNLOAD_DIR))


if __name__ == "__main__":
    unittest.main()
