# livebarn-dl

<img src="assets/logo.png" alt="livebarn-dl filmstrip logo" width="96" height="96">

livebarn-dl previews LiveBarn recordings and joins the selected footage into one MP4.

## Run on macOS

Install Python 3.12, uv, and FFmpeg with ffprobe. From this folder, run

```sh
uv venv --python 3.12
uv pip install -r requirements.txt
.venv/bin/python app.py
```

Sign in through LiveBarn. livebarn-dl checks the saved session on startup. You can also choose **Sign in from config** and select a private `config.toml` based on [config.example.toml](config.example.toml). Use `remember_session = false` for a private session on future launches. To end the saved session, log out in LiveBarn.

## Cut a clip

Use **Find venue** to choose a rink, date, half-hour and camera. Click a block to switch recordings or use **+30 min** to extend the timeline.

- **I** and **O** set the start and end. Drag either mark to adjust it.
- **Space** plays or pauses. **Left/Right** skips ten seconds. Hold **Shift** for one-second steps.
- **Play selection** previews the marks. **Shift+O** starts five seconds before the end, or at the start if the clip is shorter.

If a playlist is shorter than its half-hour slot, marks use the playback clock. The app cannot infer where a gap falls from the playlist duration. Exports join the footage from the selected playlists in block order. livebarn-dl copies the video and audio streams, so cuts may land on nearby keyframes.

Choose **Export MP4** to save. **Show details** lists the chunks, block checks and final write. The transfer rate estimates throughput from bytes written to the temporary MP4. Overall progress weights the download by selected duration and reserves the last 10% for writing and checking the output. Retry keeps verified blocks. Cancel removes temporary files.

## Build and test

```sh
.venv/bin/python -m unittest
uv pip install pyinstaller==6.22.3
.venv/bin/python package.py
```

`dist/livebarn-dl.app` uses the installed FFmpeg tools. The default config path for the bundle is `~/.config/livebarn-dl/config.toml`.

To check one authorized, completed LiveBarn media playlist without opening the editor, run

```sh
.venv/bin/python -m playlist_download clip.mp4 --start 989 --end 1049 --precise
```

Paste the playlist URL at the hidden prompt. Start and end are offsets in seconds within the half-hour.
