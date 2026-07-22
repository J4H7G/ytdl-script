import yt_dlp

if __name__ == "__main__":
    video_str = input("Enter a youtube url: ")
    ydl_opts = {
        # 'postprocessors': [
        #     {
        #         'key': 'SponsorBlock', 
        #         'categories': ['sponsor','intro','outro','selfpromo','preview','filler','interaction','music_offtopic'], 'when': 'pre_process'
        #     },
        #     {
        #         'key': 'ModifyChapters', 
        #         'remove_sponsor_segments': ['sponsor','intro','outro','selfpromo','preview','filler','interaction','music_offtopic']
        #     }
        # ],
        'audioformat': "mp3",
        'ffmpeg_location': "D:\Programs\FFMPEG"
    }
    with yt_dlp.YoutubeDL(ydl_opts) as ydl:
        ydl.download([str(video_str)])