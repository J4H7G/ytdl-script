@ECHO OFF
color 0A

SET _keepfmt=0
SET continue_do_not_ask=0
SET download_option=0
:init
CLS
ECHO Keep format?
SET /p keepfmt_confirm= "Confirm(y/n): "
IF NOT '%keepfmt_confirm%'=='' SET choice=%keepfmt_confirm:~0,1%
IF /I %keepfmt_confirm%==Y (
    SET _keepfmt=1
)
IF /I %keepfmt_confirm%==YES (
    SET _keepfmt=1
)
IF /I %keepfmt_confirm%==N GOTO start
IF /I %keepfmt_confirm%==NO GOTO start
ECHO "%keepfmt_confirm%" is not valid, aborting...

:start
CLS
ECHO ^|Download Option: %download_option%
ECHO ^|Type "!e" to exit.
ECHO.
ECHO ======================================================================================================================
ECHO.
SET /P URL="[Enter video URL] "
ECHO.
ECHO ======================================================================================================================
if "%URL%" == "!e" GOTO quit

if %_keepfmt%==1 (
    if DEFINED %video (
        if DEFINED %audio (
            if %download_option%==1 (GOTO ytdl_video)
        )
    )
)
if %_keepfmt%==1 (
    if DEFINED %fformat (
        if %download_option%==2 (GOTO ytdl_single)
    )
)

GOTO formatList

:formatList
ECHO.
yt-dlp -F %URL%
ECHO.
ECHO ======================================================================================================================
goto selection

:selection
ECHO.
ECHO 1) Video + Audio
ECHO 2) Single format (Audio only / Video only)
ECHO.
SET /P download_option="Select Download Option: "
if %download_option%==1 (GOTO download)
if %download_option%==2 (GOTO downloadSingle)
ECHO.
ECHO Unknown value
ECHO.
ECHO ======================================================================================================================
GOTO selection

:download
ECHO.
SET /P video="Select video format(EXT): "
SET /P audio="Select audio format(EXT): "
GOTO ytdl_video

:ytdl_video
ECHO.
ECHO ======================================================================================================================
ECHO.
yt-dlp -o Downloads/%%(title)s.%%(ext)s -f %video%+%audio% -i --ignore-config --hls-prefer-native %URL%
ECHO.
ECHO ======================================================================================================================
ECHO.
ECHO Done!
if %continue_do_not_ask%==1 (GOTO start)
GOTO continue

:downloadSingle
ECHO.
SET /P fformat="Select format: "
goto ytdl_single

:ytdl_single
ECHO.
ECHO ======================================================================================================================
ECHO.
yt-dlp -o Downloads/%%(title)s.%%(ext)s -f %fformat% -i --ignore-config --hls-prefer-native %URL%
ECHO.
ECHO ======================================================================================================================
ECHO.
ECHO Done!
if %continue_do_not_ask%==1 (
    GOTO start
)
GOTO continue

:continue
ECHO.
ECHO Convert Again?
ECHO.
ECHO [dna/d: Yes do not ask again]
SET /p continue_confirm= "Confirm(y/n/d): "
IF NOT '%continue_confirm%'=='' SET choice=%continue_confirm:~0,1%
IF /I %continue_confirm%==Y GOTO start
IF /I %continue_confirm%==YES GOTO start
IF /I %continue_confirm%==N GOTO exit
IF /I %continue_confirm%==NO GOTO exit
IF /I %continue_confirm%==DNA (
    SET continue_do_not_ask=1
    GOTO start
)
IF /I %continue_confirm%==D (
    SET continue_do_not_ask=1
    GOTO start
)
ECHO "%continue_confirm%" is not valid, aborting...

:quit
PAUSE
EXIT