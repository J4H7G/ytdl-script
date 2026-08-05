"""Streamlit web frontend for the YouTube downloader.

Provides a browser-based UI with quality selection, timeframe trimming,
URL batch input, and per-video progress bars. All download logic lives
in downloader.py.
"""

import os
import threading
import time
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor

import streamlit as st

from downloader import (
    CANCEL_MESSAGE,
    DEFAULT_DOWNLOAD_DIR,
    DEFAULT_FFMPEG_PATH,
    MAX_WORKERS,
    MODES,
    LogCollector,
    check_for_updates,
    download_one,
    validate_ffmpeg,
)


def _render_status(url: str, status: tuple[str, float, str]) -> None:
    """Render one video's progress bar / status line from a status tuple."""
    state, pct, detail = status
    if state == "done":
        st.markdown("✅ Done" + (f" — {detail}" if detail else ""))
    elif state == "error":
        st.markdown(f"❌ Failed: {detail}")
    elif state == "cancelled":
        st.markdown(f"🛑 Cancelled: {url}")
    elif state == "downloading":
        st.progress(pct)
        st.markdown(f"⬇️ Downloading... {pct * 100:.1f}%")
    else:
        st.markdown(f"⏳ {url}")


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
        div[data-testid="stExpander"] pre { font-size: 0.85em; }
        </style>
    """, unsafe_allow_html=True)

    st.title("⬇️ YouTube Downloader")

    # Persistent download session (survives reruns) — None when idle
    if "dl_session" not in st.session_state:
        st.session_state["dl_session"] = None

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

    custom_format = None
    if mode == "custom":
        custom_format = st.text_input(
            "Custom format string (yt-dlp --format)",
            placeholder="bestvideo[height<=1440]+bestaudio/best[height<=1440]",
        )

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

    session = st.session_state["dl_session"]
    session_active = session is not None and not session.get("done", False)

    col1, col2, col3 = st.columns([1, 1, 5])

    with col1:
        btn_download = st.button("Download", type="primary", disabled=session_active)

    with col2:
        btn_cancel = st.button("Cancel", type="secondary", disabled=not session_active)

    with col3:
        btn_overwrite = st.checkbox("Overwrite existing files", value=False)

    # Cancel an in-flight download session
    if btn_cancel and session is not None:
        session["cancel_event"].set()

    # --- Start a download session ---
    if btn_download:
        os.makedirs(download_dir, exist_ok=True)

        urls = [u.strip() for u in urls_text.strip().splitlines() if u.strip()]
        if not urls:
            st.warning("Enter at least one URL.")
            return

        if mode == "custom" and not (custom_format or "").strip():
            st.warning("Enter a format string for the custom mode.")
            return

        cancel_event = threading.Event()
        status_dict: dict[int, tuple[str, float, str]] = {
            i: ("pending", 0.0, url) for i, url in enumerate(urls)
        }

        new_session = {
            "urls": urls,
            "mode": mode,
            "mode_label": mode_label,
            "custom_format": (custom_format or "").strip() or None,
            "start": txt_start_time.strip() or None,
            "end": txt_end_time.strip() or None,
            "ffmpeg_path": ffmpeg_path,
            "download_dir": download_dir,
            "overwrite": btn_overwrite,
            "cancel_event": cancel_event,
            "status_dict": status_dict,
            "logger": LogCollector(),
            "done": False,
        }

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

        def run_one(url: str, idx: int) -> None:
            """Download a single URL and update status_dict on failure/cancel."""
            _, ok, err = download_one(
                url, new_session["mode"], progress_hook=make_hook(idx),
                start_time=new_session["start"], end_time=new_session["end"],
                ffmpeg_path=new_session["ffmpeg_path"], download_dir=new_session["download_dir"],
                logger=new_session["logger"], overwrite=new_session["overwrite"],
                cancel_event=cancel_event, custom_format=new_session["custom_format"],
            )
            if not ok:
                state = "cancelled" if err == CANCEL_MESSAGE else "error"
                status_dict[idx] = (state, 0.0, err or "Unknown error")

        def worker() -> None:
            """Run downloads in the background so the UI can stay responsive."""
            try:
                if len(urls) == 1:
                    run_one(urls[0], 0)
                else:
                    with ThreadPoolExecutor(max_workers=MAX_WORKERS) as pool:
                        futures = {
                            pool.submit(run_one, url, i): url
                            for i, url in enumerate(urls)
                        }
                        for f in futures:
                            f.result()
            except Exception as e:
                for i in status_dict:
                    if status_dict[i][0] in ("pending", "downloading"):
                        status_dict[i] = ("error", 0.0, str(e))
            finally:
                new_session["done"] = True

        threading.Thread(target=worker, daemon=True).start()
        st.session_state["dl_session"] = new_session

    # --- Poll / render active session ---
    session = st.session_state["dl_session"]
    if session is not None:
        urls = session["urls"]
        status_dict = session["status_dict"]
        cancel_event = session["cancel_event"]
        logger = session["logger"]
        active = not session.get("done", False)

        # Always render the same element structure while a session exists so
        # Streamlit can reconcile in place instead of duplicating content.
        if active and cancel_event.is_set():
            st.info("🛑 Cancelling downloads...")
        elif active:
            st.info(f"Downloading {len(urls)} video(s) in **{session['mode_label']}** mode...")
        else:
            st.info(f"Finished {len(urls)} video(s) in **{session['mode_label']}** mode.")

        with st.expander("Download logs", expanded=active or bool(logger.entries),
                         key="dl_log_expander"):
            for i, url in enumerate(urls):
                _render_status(url, status_dict.get(i, ("pending", 0.0, url)))
            if logger.entries:
                st.code("\n".join(logger.entries), language=None)
            else:
                st.caption("No log output.")

        if active:
            time.sleep(0.2)
            st.rerun()
        else:
            states = [s[0] for s in status_dict.values()]
            done = states.count("done")
            cancelled = states.count("cancelled")
            failed = states.count("error")
            if cancelled and done:
                st.warning(f"{cancelled} download(s) cancelled; {done} completed.")
            elif cancelled:
                st.warning(f"{cancelled} download(s) cancelled.")
            if failed:
                st.error(f"{failed} download(s) failed.")
            if done and not cancelled and not failed:
                st.success("All done.")


if __name__ == "__main__":
    main()
