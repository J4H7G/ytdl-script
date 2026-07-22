# from pathlib import Path

# from yt_dlp import YoutubeDL
# from yt_dlp.postprocessor.ffmpeg import FFmpegPostProcessor

# # ------------------------------------------------------------------
# # Configure local ffmpeg
# # ------------------------------------------------------------------

# ROOT = Path(__file__).parent.resolve()
# FFMPEG_DIR = ROOT / "ffmpeg"

# FFMPEG = FFMPEG_DIR / "ffmpeg.exe"
# FFPROBE = FFMPEG_DIR / "ffprobe.exe"

# print("FFmpeg:", FFMPEG)
# print("Exists:", FFMPEG.exists())

# # ------------------------------------------------------------------
# # Monkey-patch FFmpegPostProcessor
# # ------------------------------------------------------------------

# _original_init = FFmpegPostProcessor.__init__

# def patched_init(self, downloader=None):
#     _original_init(self, downloader)

#     self._paths = {
#         "ffmpeg": str(FFMPEG),
#         "ffprobe": str(FFPROBE),
#     }

# FFmpegPostProcessor.__init__ = patched_init

# # ------------------------------------------------------------------
# # yt-dlp options
# # ------------------------------------------------------------------

# ydl_opts = {
#     "verbose": True,
#     "ffmpeg_location": str(FFMPEG_DIR),
#     "download_ranges": lambda info, ydl: [
#         {
#             "start_time": 3,
#             "end_time": 7,
#         }
#     ],
#     "force_keyframes_at_cuts": True,
#     "outtmpl": "clip.%(ext)s",
# }

# # ------------------------------------------------------------------
# # Download
# # ------------------------------------------------------------------

# with YoutubeDL(ydl_opts) as ydl:
#     ydl.download([
#         "https://www.youtube.com/watch?v=ceNgxBM8S3A"
#     ])




# def parse_time(time_str: str):
#     """Parse a HH:MM:SS, MM:SS, or SS string into seconds."""
#     print(time_str)

#     time_str = time_str.strip()
#     if not time_str:
#         return None

#     parts = time_str.split(":")

#     try:
#         if len(parts) == 3:
#             h, m, s = int(parts[0]), int(parts[1]), float(parts[2])
#         elif len(parts) == 2:
#             h, m, s = 0, int(parts[0]), float(parts[1])
#         elif len(parts) == 1:
#             h, m, s = 0, 0, float(parts[0])
#         else:
#             return None

#         return h * 3600 + m * 60 + s

#     except ValueError:
#         return None
# print(parse_time("3"))