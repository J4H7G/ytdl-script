"""Streamlit web frontend for the YouTube downloader.

Provides a browser-based UI with quality selection, timeframe trimming,
URL batch input, and per-video progress bars. All download logic lives
in downloader.py.
"""

import os
import time
from concurrent.futures import ThreadPoolExecutor
from typing import Any, Callable
import streamlit as st

from downloader import (
    MODES, MAX_WORKERS,
    DEFAULT_FFMPEG_PATH, DEFAULT_DOWNLOAD_DIR,
    LogCollector, validate_ffmpeg, check_for_updates, download_one,
)


def main() -> None:
    """Entry point: renders the Streamlit UI and orchestrates downloads."""

    st.set_page_config(page_title="YouTube Downloader", page_icon="⬇️")

    # Hide Streamlit branding / ads
    st.markdown("""
        <style>
        #MainMenu {visibility: hidden;}
        footer {visibility: hidden;}
        header {visibility: hidden;}
        .block-container {padding-top: 1rem;}
        </style>
    """, unsafe_allow_html=True)

    st.title("⬇️ YouTube Downloader")

    # Auto-update yt-dlp on first load, then cache the result
    if "update_msg" not in st.session_state:
        with st.spinner("Checking for yt-dlp updates..."):
            st.session_state["update_msg"] = check_for_updates()
    st.caption(st.session_state["update_msg"])

    # --- Paths (collapsible advanced section) ---
    with st.expander("Paths", expanded=False):
        ffmpeg_path = st.text_input("FFmpeg directory", value=DEFAULT_FFMPEG_PATH)
        download_dir = st.text_input("Download directory", value=DEFAULT_DOWNLOAD_DIR)

    # Validate ffmpeg on load
    ffmpeg_warn = validate_ffmpeg(ffmpeg_path)
    if ffmpeg_warn:
        st.warning(ffmpeg_warn)

    # --- Input widgets ---
    mode_label = st.radio("Download mode", list(MODES.keys()), horizontal=True)
    mode = MODES[mode_label]

    time_col1, time_col2 = st.columns(2)
    with time_col1:
        txt_start_time = st.text_input("Start time (HH:MM:SS)", placeholder="00:00:00")
    with time_col2:
        txt_end_time = st.text_input("End time (HH:MM:SS)", placeholder="leave empty for end")

    urls_text = st.text_area(
        "Video URLs (one per line)",
        placeholder="https://www.youtube.com/watch?v=...\nhttps://www.youtube.com/watch?v=...",
        height=100,
    )
    
    col1, col2 = st.columns([1, 6])

    with col1:
        btn_download = st.button("Download", type="primary")

    with col2:
        btn_overwrite = st.checkbox("Overwrite existing files", value=False)

    if btn_download:
        os.makedirs(download_dir, exist_ok=True)

        urls = [u.strip() for u in urls_text.strip().splitlines() if u.strip()]
        if not urls:
            st.warning("Enter at least one URL.")
            return

        st.info(f"Downloading {len(urls)} video(s) in **{mode_label}** mode...")
        if ffmpeg_warn:
            st.warning(f"FFmpeg issue (muxing/trimming may fail): {ffmpeg_warn}")

        logger = LogCollector()

        # Convert empty strings to None for timeframe params
        st_start = txt_start_time.strip() or None
        st_end = txt_end_time.strip() or None

        # Per-video state: idx -> (status, progress_float, detail)
        status_dict: dict[int, tuple[str, float, str]] = {}
        for i, url in enumerate(urls):
            status_dict[i] = ("pending", 0.0, url)

        progress_bars: dict[int, Any] = {}
        status_texts: dict[int, Any] = {}
        for i, url in enumerate(urls):
            progress_bars[i] = st.progress(0.0)
            status_texts[i] = st.empty()
            status_texts[i].markdown(f"⏳ `{url}`")

        def make_hook(idx: int) -> Callable[[dict], None]:
            """Create a progress hook closure bound to a specific video index."""
            def hook(d: dict) -> None:
                if d["status"] == "downloading":
                    pct = (d.get("_percent_str") or "").strip().replace("%", "")
                    try:
                        status_dict[idx] = ("downloading", float(pct) / 100, "")
                    except ValueError:
                        status_dict[idx] = ("downloading", 0.0, "")
                elif d["status"] == "finished":
                    status_dict[idx] = ("done", 1.0, os.path.basename(d.get("filename", "")))
            return hook

        def update_ui() -> None:
            """Refresh all Streamlit progress bars and status labels from status_dict."""
            for i in range(len(urls)):
                state, pct, detail = status_dict.get(i, ("pending", 0.0, ""))
                progress_bars[i].progress(pct)
                if state == "done":
                    status_texts[i].markdown("✅ Done" + (f" — {detail}" if detail else ""))
                elif state == "error":
                    status_texts[i].markdown(f"❌ Failed: {detail}")
                elif state == "downloading":
                    status_texts[i].markdown(f"⬇️ Downloading... {pct*100:.1f}%")

        def run_download(url: str, idx: int) -> None:
            """Download a single URL and update status_dict on failure."""
            _, ok, err = download_one(
                url, mode, progress_hook=make_hook(idx),
                start_time=st_start, end_time=st_end,
                ffmpeg_path=ffmpeg_path, download_dir=download_dir,
                logger=logger, overwrite=btn_overwrite,
            )
            if not ok:
                status_dict[idx] = ("error", 0.0, err or "Unknown error")

        # Run downloads — single synchronously, multiple via thread pool
        if len(urls) == 1:
            run_download(urls[0], 0)
            update_ui()
        else:
            with ThreadPoolExecutor(max_workers=MAX_WORKERS) as pool:
                futures = {
                    pool.submit(run_download, url, i): url
                    for i, url in enumerate(urls)
                }
                while not all(f.done() for f in futures):
                    update_ui()
                    time.sleep(0.3)
                update_ui()
                failed = [status_dict[i] for i in range(len(urls))
                          if status_dict[i][0] == "error"]
                if failed:
                    st.error(f"{len(failed)} download(s) failed.")

        st.success("All done.")

        # Show download logs
        with st.expander("Download logs", expanded=bool(logger.entries)):
            if logger.entries:
                st.code("\n".join(logger.entries), language=None)
            else:
                st.caption("No log output.")


if __name__ == "__main__":
    main()
