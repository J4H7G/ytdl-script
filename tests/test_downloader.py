"""Tests for downloader.py — all core download logic."""

import os
import sys
import tempfile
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


class TestGetPostprocessors(unittest.TestCase):
    """Tests for get_postprocessors()."""

    def test_audio_returns_mp3_converter(self):
        pp = downloader.get_postprocessors("audio")
        self.assertEqual(len(pp), 1)
        self.assertEqual(pp[0]["key"], "FFmpegVideoConvertor")
        self.assertEqual(pp[0]["preferedformat"], "mp3")

    def test_non_audio_returns_empty(self):
        for mode in ("best", "1080p", "720p", "480p"):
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
        )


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
        self.assertEqual(len(downloader.MODES), 5)

    def test_max_workers_positive(self):
        self.assertGreater(downloader.MAX_WORKERS, 0)

    def test_default_paths_are_absolute(self):
        self.assertTrue(os.path.isabs(downloader.DEFAULT_FFMPEG_PATH))
        self.assertTrue(os.path.isabs(downloader.DEFAULT_DOWNLOAD_DIR))


if __name__ == "__main__":
    unittest.main()
