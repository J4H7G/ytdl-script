Run:
ytdl-cli.bat
ytdl-streamlit.bat

Run Tests:
python3 -m unittest tests/test_downloader.py -v


TODO:
> Add custom user defined download mode
> Sponsorblock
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
    }