"""Shared download engine for YouTube downloader.

Provides format selection, yt-dlp option building, single/batch downloading,
and yt-dlp self-update. Both ytdl.py (CLI) and app.py (Streamlit) import
from this module.
"""
import yt_dlp
import os
import sys
import subprocess
from typing import Any, Callable, Optional
from concurrent.futures import ThreadPoolExecutor, as_completed
from yt_dlp.postprocessor.ffmpeg import FFmpegPostProcessor


_BASE_DIR = os.path.dirname(os.path.abspath(__file__))

DEFAULT_FFMPEG_PATH = os.path.abspath(
    os.environ.get("YTDL_FFMPEG_PATH", os.path.join(_BASE_DIR, "ffmpeg"))
)

#----------------------------------------------------#
# HACK: Workaround for ytdlp scuffed python lib
_original_ffmpeg_init = FFmpegPostProcessor.__init__

def _patched_ffmpeg_init(self, downloader=None):
    _original_ffmpeg_init(self, downloader)

    self._paths = {
        "ffmpeg": os.path.join(DEFAULT_FFMPEG_PATH, "ffmpeg.exe"),
        "ffprobe": os.path.join(DEFAULT_FFMPEG_PATH, "ffprobe.exe"),
    }

FFmpegPostProcessor.__init__ = _patched_ffmpeg_init
#----------------------------------------------------#
_BASE_DIR = os.path.dirname(os.path.abspath(__file__))

DEFAULT_FFMPEG_PATH = os.path.abspath(
    os.environ.get("YTDL_FFMPEG_PATH", os.path.join(_BASE_DIR, "ffmpeg"))
)
"""Default path to FFmpeg binary directory. Override via YTDL_FFMPEG_PATH env var."""

DEFAULT_DOWNLOAD_DIR = os.path.abspath(
    os.environ.get("YTDL_DOWNLOAD_DIR", os.path.join(_BASE_DIR, "downloads"))
)
"""Default output directory for downloads. Override via YTDL_DOWNLOAD_DIR env var."""

MAX_WORKERS = 4

MODES = {
    "Best quality (video+audio)": "best",
    "1080p": "1080p",
    "720p": "720p",
    "480p": "480p",
    "Audio only (MP3)": "audio",
}
"""Human-readable label -> internal mode key mapping used by both frontends."""


def validate_ffmpeg(ffmpeg_path: str) -> str:
    """Check that ffmpeg exists and is executable at the given directory.

    Verifies the directory exists, contains an ffmpeg binary, and that the
    binary can actually run (``ffmpeg -version``).

    Args:
        ffmpeg_path: Directory expected to contain ffmpeg/ffmpeg.exe.

    Returns:
        A warning message if ffmpeg is missing or broken, empty string if OK.
    """
    if not os.path.isdir(ffmpeg_path):
        return f"FFmpeg directory not found: {ffmpeg_path}"

    ff_bin = None
    for name in ("ffmpeg", "ffmpeg.exe"):
        candidate = os.path.join(ffmpeg_path, name)
        if os.path.isfile(candidate):
            ff_bin = candidate
            break

    if not ff_bin:
        return f"ffmpeg binary not found in: {ffmpeg_path}"

    # Verify it is actually executable lmao
    try:
        result = subprocess.run(
            [ff_bin, "-version"],
            capture_output=True, text=True, timeout=10,
        )
        if result.returncode != 0:
            return f"ffmpeg exists but failed to run: {result.stderr.strip()}"
    except Exception as e:
        return f"ffmpeg exists but could not be executed: {e}"

    return ""


class LogCollector:
    """Simple logger that collects yt-dlp messages into a list.

    Used by the Streamlit UI to display a download log after each run.
    Implements the interface yt-dlp expects (debug/info/warning/error methods).
    """

    def __init__(self) -> None:
        self.entries: list[str] = []

    def debug(self, msg: str) -> None:
        if msg.startswith("[download]"):
            self.entries.append(msg)

    def warning(self, msg: str) -> None:
        self.entries.append(f"WARNING: {msg}")

    def error(self, msg: str) -> None:
        self.entries.append(f"ERROR: {msg}")

    def info(self, msg: str) -> None:
        self.entries.append(msg)


def get_format_string(mode: str) -> str:
    """Return the yt-dlp format string for the given mode.

    Args:
        mode: One of 'best', '1080p', '720p', '480p', or 'audio'.
    """
    if mode == "audio":
        return "bestaudio/best"
    if mode == "best":
        return "bestvideo+bestaudio/best"
    if mode == "1080p":
        return "bestvideo[height<=1080]+bestaudio/best[height<=1080]"
    if mode == "720p":
        return "bestvideo[height<=720]+bestaudio/best[height<=720]"
    if mode == "480p":
        return "bestvideo[height<=480]+bestaudio/best[height<=480]"
    return "bestvideo+bestaudio/best"


def get_postprocessors(mode: str) -> list[dict[str, str]]:
    """Return yt-dlp postprocessor list. Currently only audio->MP3 conversion."""
    if mode == "audio":
        return [{"key": "FFmpegVideoConvertor", "preferedformat": "mp3"}]
    return []

def parse_time(time_str: str):
    """Parse a HH:MM:SS, MM:SS, or SS string into seconds."""

    time_str = time_str.strip()
    if not time_str:
        return None

    parts = time_str.split(":")

    try:
        if len(parts) == 3:
            h, m, s = int(parts[0]), int(parts[1]), float(parts[2])
        elif len(parts) == 2:
            h, m, s = 0, int(parts[0]), float(parts[1])
        elif len(parts) == 1:
            h, m, s = 0, 0, float(parts[0])
        else:
            return None

        return h * 3600 + m * 60 + s

    except ValueError:
        return None


def build_opts(
    mode: str,
    progress_hook: Optional[Callable] = None,
    start_time: Optional[str] = None,
    end_time: Optional[str] = None,
    ffmpeg_path: Optional[str] = None,
    download_dir: Optional[str] = None,
    logger: Optional[LogCollector] = None,
    overwrite: bool = False,
) -> dict[str, Any]:
    """Build the yt-dlp options dict for a single download.

    Args:
        mode: Download mode key (best/1080p/720p/480p/audio).
        progress_hook: Optional callback passed to yt-dlp progress_hooks.
        start_time: Trim start as HH:MM:SS. None = no trim.
        end_time: Trim end as HH:MM:SS. None = download to finish.
        ffmpeg_path: Override FFmpeg directory. None uses DEFAULT_FFMPEG_PATH.
        download_dir: Override download directory. None uses DEFAULT_DOWNLOAD_DIR.
        logger: Optional LogCollector to capture yt-dlp output.
        overwrite: If True, overwrite existing files.
    """
    out_dir = os.path.abspath(download_dir) if download_dir else DEFAULT_DOWNLOAD_DIR
    ff_path = os.path.abspath(ffmpeg_path) if ffmpeg_path else DEFAULT_FFMPEG_PATH

    opts = {
        "format": get_format_string(mode),
        "outtmpl": os.path.join(out_dir, "%(title)s.%(ext)s"),
        "ffmpeg_location": ff_path,
        "ignoreconfig": True,
        "noplaylist": True,
        "force_keyframes_at_cuts": True,
        "overwrites": overwrite,
    }
    postprocessors = get_postprocessors(mode)
    if postprocessors:
        opts["postprocessors"] = postprocessors
    if progress_hook:
        opts["progress_hooks"] = [progress_hook]
    if logger:
        opts["logger"] = logger

    start_sec = parse_time(start_time) if start_time else None
    end_sec = parse_time(end_time) if end_time else None
    if start_sec is not None:
        opts["download_ranges"] = lambda info, _: [
            {"start_time": start_sec, "end_time": end_sec if end_sec is not None else float("inf")}
        ]

    return opts


def download_one(
    url: str,
    mode: str,
    progress_hook: Optional[Callable] = None,
    start_time: Optional[str] = None,
    end_time: Optional[str] = None,
    ffmpeg_path: Optional[str] = None,
    download_dir: Optional[str] = None,
    logger: Optional[LogCollector] = None,
    overwrite: bool = False,
) -> tuple[str, bool, Optional[str]]:
    """Download a single URL.

    Returns:
        Tuple of (url, success, error_message). error_message is None on success.
    """
    opts = build_opts(mode, progress_hook=progress_hook, start_time=start_time,
                      end_time=end_time, ffmpeg_path=ffmpeg_path, download_dir=download_dir,
                      logger=logger, overwrite=overwrite)
    try:
        with yt_dlp.YoutubeDL(opts) as ydl:
            ydl.download([url])
        return (url, True, None)
    except Exception as e:
        return (url, False, str(e))


def download_batch(
    urls: list[str],
    mode: str,
    progress_hook: Optional[Callable] = None,
    start_time: Optional[str] = None,
    end_time: Optional[str] = None,
    ffmpeg_path: Optional[str] = None,
    download_dir: Optional[str] = None,
    logger: Optional[LogCollector] = None,
    overwrite: bool = False,
) -> list[tuple[str, bool, Optional[str]]]:
    """Download multiple URLs. Uses thread pool for concurrency when >1 URL.

    Returns:
        List of (url, success, error_message) tuples.
    """
    if len(urls) == 1:
        return [download_one(urls[0], mode, progress_hook, start_time, end_time,
                             ffmpeg_path=ffmpeg_path, download_dir=download_dir,
                             logger=logger, overwrite=overwrite)]

    with ThreadPoolExecutor(max_workers=MAX_WORKERS) as pool:
        futures = {
            pool.submit(download_one, url, mode, progress_hook, start_time, end_time,
                        ffmpeg_path=ffmpeg_path, download_dir=download_dir,
                        logger=logger, overwrite=overwrite): url
            for url in urls
        }
        return [f.result() for f in as_completed(futures)]

def check_for_updates() -> str:
    """Attempt to upgrade yt-dlp via pip. Returns a human-readable status string."""
    try:
        result = subprocess.run(
            [sys.executable, "-m", "pip", "install", "--upgrade", "yt-dlp"],
            capture_output=True, text=True
        )
        if "Successfully installed" in result.stdout:
            return "Updated yt-dlp to latest version."
        return "yt-dlp is up to date."
    except Exception as e:
        return f"Update check failed: {e}"
