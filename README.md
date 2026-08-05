# YouTube Downloader

A personal YouTube downloader built on [yt-dlp](https://github.com/yt-dlp/yt-dlp), with both a
terminal (CLI) and a browser-based (Streamlit) interface. Downloads can be run one at a time or
in a batch, trimmed to a specific time range, converted to MP3, and cancelled while in flight.

## Features

- Multiple download quality modes: best available, 1080p, 720p, 480p, audio-only MP3, or a
  custom yt-dlp format string pasted by the user.
- Batch downloading of many URLs with a 4-worker thread pool.
- Timeframe trimming: download only a portion of a video (for example `01:23` to `05:00`).
- Graceful cancellation:
  - CLI: press `Ctrl+C` at any time during a download.
  - Web UI: a persistent Cancel button next to the Download button.
- Live progress reporting (terminal output or per-video progress bars).
- Automatic `yt-dlp` self-update check on startup.
- Configurable FFmpeg path and download directory via environment variables, UI inputs, or CLI
  prompts.
- FFmpeg validation on startup with a clear warning if the binary is missing or broken.

## Requirements

- **Python 3.10+**
- **yt-dlp** and **streamlit** (see `requirements.txt`)
- **FFmpeg** — bundled as `ffmpeg/ffmpeg.exe` for Windows. Override with the `YTDL_FFMPEG_PATH`
  environment variable or via the UI/CLI prompts.
- **Deno** — required by yt-dlp for YouTube JavaScript extraction. The launch scripts install it
  automatically. To install it manually:

  ```bash
  # Windows (PowerShell)
  irm https://deno.land/install.ps1 | iex

  # Linux / macOS
  curl -fsSL https://deno.land/install.sh | sh
  ```

## Installation and Running

### Windows

```bat
run-ytdl-cli.bat          :: Terminal interface
run-ytdl-streamlit.bat    :: Browser interface (Streamlit)
```

### Linux / macOS

```bash
./run-ytdl-cli.sh
./run-ytdl-streamlit.sh
```

## Usage

### Terminal (CLI)

`python ytdl.py` CLI Interface:

1. **URLs** — paste one URL per line; an empty line finishes the list.
2. **Download mode** — choose 1-6 (see [Download Modes](README.md#download-modes)).
   For option 6, paste a custom format string when prompted.
3. **Timeframe (optional)** — a start and end time in `HH:MM:SS`, `MM:SS`, or seconds format.
   Leave blank to skip trimming.
4. **Paths** — FFmpeg directory and download directory; press Enter to accept the defaults.
5. **Overwrite** — whether to overwrite files that already exist.

During the download, press `Ctrl+C` at any time to cancel. Cancelled and failed downloads are
reported separately at the end.

### Web UI (Streamlit)

`streamlit run ytdl-streamlit.py` opens the app in your browser.

## Download Modes

| CLI option | Label | Behavior |
| --- | --- | --- |
| 1 | Best quality (video+audio) | Highest available video + best audio, muxed together. |
| 2 | 1080p | Best video at or below 1080p + best audio. |
| 3 | 720p | Best video at or below 720p + best audio. |
| 4 | 480p | Best video at or below 480p + best audio. |
| 5 | Audio only (MP3) | Best audio, converted to MP3 via FFmpeg. |
| 6 | Custom (paste format string) | Uses the format string you provide, passed straight to yt-dlp's `--format`. |

The same modes are available in the web UI through the mode selector. Selecting the custom mode
reveals a text field; the pasted string is the value of yt-dlp's `--format` option. Examples:

```
bestvideo[height<=1440]+bestaudio/best[height<=1440]     # up to 1440p
bestvideo[ext=mp4][height<=1080]+bestaudio/best          # MP4-only 1080p
bestvideo[vcodec^=av01]+bestaudio[acodec=opus]/best      # AV1 + Opus
```

The format string is not parsed or modified; yt-dlp validates it. If nothing is entered, the
custom mode falls back to the best-quality string.

## Cancelling a Download

Cancellation is implemented with a shared `threading.Event`. When it is set, the yt-dlp progress
hook raises `yt_dlp.utils.DownloadCancelled`, which aborts the in-flight download. Pending items
in a batch return immediately as cancelled. Because cancellation is detected on yt-dlp progress
ticks, a partially downloaded file may still take a moment to stop, and post-processing (such as
MP3 conversion) is interrupted between stages.

In the CLI, `Ctrl+C` is handled by a `SIGINT` handler that sets the cancel event instead of
raising `KeyboardInterrupt`, so downloads abort cleanly and the script exits normally. In the web
UI, the Cancel button sets the same event.

## Configuration

### Environment variables

| Variable | Default | Description |
| --- | --- | --- |
| `YTDL_FFMPEG_PATH` | `<repo>/ffmpeg` | Directory containing the FFmpeg binary. |
| `YTDL_DOWNLOAD_DIR` | `<repo>/downloads` | Folder where downloads are saved. |

The defaults can also be overridden per session in the UI (Paths expander) or via the CLI
prompts. Downloads save to a `downloads/` folder in the project by default.

### Constants in `downloader.py`

- `MAX_WORKERS = 4` — maximum concurrent downloads in a batch.
- `CANCEL_MESSAGE` — result message returned for downloads aborted by the user.

## Architecture

`downloader.py` owns all download logic and both frontends import from it:

- `get_format_string(mode, custom_format=None)` and `get_postprocessors(mode)` — map a mode to
  yt-dlp format strings and postprocessors. The `custom` mode returns the user-provided
  `custom_format`.
- `build_opts(...)` — build the yt-dlp options dict (output template, FFmpeg location, progress
  hooks, postprocessor hooks, cancellation hook, timeframe trimming, custom format).
- `download_one(...)` — download a single URL; accepts an optional `progress_hook` callback,
  an optional `cancel_event`, and an optional `custom_format`.
- `download_batch(...)` — dispatch one or many URLs through `download_one`, using a
  `ThreadPoolExecutor` with `MAX_WORKERS` threads for multiple URLs.
- `check_for_updates()` — attempts a `pip install --upgrade yt-dlp`.
- `validate_ffmpeg(path)` — verifies the FFmpeg directory exists and the binary runs.
- `LogCollector` — collects yt-dlp messages for display in the UI.

The CLI passes a print-based progress hook; the web UI passes hooks that update per-video status
dicts rendered by the frontend.

## Testing

```bash
python -m unittest discover -s tests -v
# or
python -m unittest tests/test_downloader.py -v
```

## Troubleshooting

- **"FFmpeg directory not found"** — ensure the `ffmpeg/` folder exists with an `ffmpeg`
  (or `ffmpeg.exe`) binary, or point `YTDL_FFMPEG_PATH` at a valid FFmpeg directory.
- **"ffmpeg exists but failed to run"** — the bundled `ffmpeg.exe` is a Windows binary; on
  Linux/macOS install FFmpeg via your package manager and set `YTDL_FFMPEG_PATH`.
- **Extraction errors on YouTube** — make sure Deno is installed and on `PATH`, then run the app
  again; it updates yt-dlp to the latest version on startup.
