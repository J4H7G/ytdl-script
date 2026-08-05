"""CLI frontend for the YouTube downloader.

Interactive terminal interface that prompts for URLs, quality mode, and
timeframe, then delegates to downloader.py for the actual downloads.
"""

import os
import signal
import threading
from typing import Optional

from downloader import (
    CANCEL_MESSAGE,
    DEFAULT_DOWNLOAD_DIR,
    DEFAULT_FFMPEG_PATH,
    MAX_WORKERS,
    LogCollector,
    check_for_updates,
    download_batch,
    validate_ffmpeg,
)


def _install_cancel_handler(cancel_event: threading.Event) -> None:
    """Install a SIGINT handler that cancels downloads instead of aborting.

    Pressing Ctrl+C sets ``cancel_event`` so in-flight downloads stop cleanly
    and the script exits normally. Avoids a background console-read thread,
    which can stall subprocess launches (Deno/FFmpeg) on Windows.
    """
    def handler(signum: int, frame: object) -> None:
        cancel_event.set()

    signal.signal(signal.SIGINT, handler)


def progress_hook(d: dict) -> None:
    """yt-dlp progress hook that prints live status to the terminal.

    Args:
        d: yt-dlp status dict with keys like 'status', '_percent_str', etc.
    """
    if d['status'] == 'downloading':
        pct = d.get('_percent_str') or 'N/A'
        speed = d.get('_speed_str') or 'N/A'
        eta = d.get('_eta_str') or 'N/A'
        print(f"\r  {pct} at {speed} ETA {eta}   ", end="", flush=True)
    elif d['status'] == 'finished':
        print(f"\n  Done: {os.path.basename(d.get('filename', ''))}")


def prompt_mode() -> str:
    """Prompt user to select a download mode. Returns the mode key string."""
    print("\nDownload mode:")
    print("  1) Best quality (video+audio)")
    print("  2) 1080p")
    print("  3) 720p")
    print("  4) 480p")
    print("  5) Audio only (MP3)")
    print("  6) Custom (paste format string)")
    choice = input("Select [1-6] (default 1): ").strip() or "1"
    modes = {"1": "best", "2": "1080p", "3": "720p", "4": "480p", "5": "audio",
             "6": "custom"}
    return modes.get(choice, "best")


def prompt_custom_format() -> str:
    """Prompt user to paste a custom yt-dlp format string.

    Returns:
        The format string, or empty string if nothing was entered.
    """
    print("\nCustom format string (yt-dlp --format):")
    print("  Example: bestvideo[height<=1440]+bestaudio/best[height<=1440]")
    return input("  Format: ").strip()


def prompt_timeframe() -> tuple[Optional[str], Optional[str]]:
    """Prompt user for optional start/end trim times.

    Returns:
        Tuple of (start_time, end_time) as HH:MM:SS strings, or (None, None).
    """
    print("\nTimeframe (optional):")
    start = input("  Start time HH:MM:SS (Enter to skip): ").strip()
    end = input("  End time   HH:MM:SS (Enter for end): ").strip()
    return start or None, end or None


def prompt_paths() -> tuple[str, str]:
    """Prompt user for FFmpeg path and download directory.

    Defaults are shown in brackets. Press Enter to accept the default.

    Returns:
        Tuple of (ffmpeg_path, download_dir).
    """
    print("\nPaths (press Enter for default):")
    ffmpeg_input = input(f"  FFmpeg directory [{DEFAULT_FFMPEG_PATH}]: ").strip()
    download_input = input(f"  Download directory [{DEFAULT_DOWNLOAD_DIR}]: ").strip()
    return ffmpeg_input or DEFAULT_FFMPEG_PATH, download_input or DEFAULT_DOWNLOAD_DIR


def prompt_overwrite() -> bool:
    """Prompt user whether to overwrite existing files."""
    choice = input("\nOverwrite existing files? [y/N]: ").strip().lower()
    return choice in ("y", "yes")


def prompt_urls() -> list[str]:
    """Collect video URLs from stdin, one per line. Empty line ends input."""
    print("Enter video URLs (one per line, empty line to finish):")
    urls = []
    while True:
        url = input("  URL: ").strip()
        if not url:
            break
        urls.append(url)
    return urls


def main() -> None:
    """Entry point: prompt for input, check updates, then download."""

    print("YouTube Downloader")
    print("=" * 40)

    print("Checking for yt-dlp updates...")
    update_msg = check_for_updates()
    print(update_msg + "\n")

    urls = prompt_urls()
    if not urls:
        print("No URLs provided.")
        return

    mode = prompt_mode()
    custom_format = None
    if mode == "custom":
        custom_format = prompt_custom_format()
        if not custom_format:
            print("No format string provided.")
            return
    start_time, end_time = prompt_timeframe()
    ffmpeg_path, download_dir = prompt_paths()
    overwrite = prompt_overwrite()

    # Validate ffmpeg before attempting any downloads
    ffmpeg_warn = validate_ffmpeg(ffmpeg_path)
    if ffmpeg_warn:
        print(f"\nWARNING: {ffmpeg_warn}")
        print("Downloads that require ffmpeg (timeframe trim, muxing) may fail.")

    os.makedirs(download_dir, exist_ok=True)

    print(f"\nDownloading {len(urls)} video(s) in mode '{mode}' with {MAX_WORKERS} workers...")
    if custom_format:
        print(f"Using custom format: {custom_format}")
    print("Press Ctrl+C to cancel downloads.\n")

    cancel_event = threading.Event()
    _install_cancel_handler(cancel_event)

    logger = LogCollector()
    try:
        results = download_batch(urls, mode, progress_hook=progress_hook,
                                 start_time=start_time, end_time=end_time,
                                 ffmpeg_path=ffmpeg_path, download_dir=download_dir,
                                 logger=logger, overwrite=overwrite,
                                 cancel_event=cancel_event, custom_format=custom_format)
    finally:
        signal.signal(signal.SIGINT, signal.SIG_DFL)

    cancelled = [r for r in results if not r[1] and r[2] == CANCEL_MESSAGE]
    failed = [r for r in results if not r[1] and r[2] != CANCEL_MESSAGE]
    if cancelled:
        print(f"\n{len(cancelled)} download(s) cancelled:")
        for url, _, _ in cancelled:
            print(f"  {url}")
    if failed:
        print(f"\n{len(failed)} download(s) failed:")
        for url, _, err in failed:
            print(f"  {url}: {err}")

    if logger.entries:
        print("\n--- Download log ---")
        for line in logger.entries:
            print(line)

    print("\nAll done.")


if __name__ == "__main__":
    main()
