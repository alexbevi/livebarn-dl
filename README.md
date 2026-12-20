# Rinkcut

Install Python 3.12, uv and FFmpeg (including ffprobe). From the project folder run

```sh
uv venv --python 3.12
uv pip install -r requirements.txt
.venv/bin/python app.py
```

Minimal Ubuntu 24.04 installs may also need `libxkbfile1 libxcb-cursor0 libxcb-icccm4 libxcb-keysyms1 libxkbcommon-x11-0` for Qt. Building with Ubuntu’s Python also needs `libpython3.12` and `binutils`.

On Windows use `.venv\Scripts\python.exe`. For a four-block demo run `.venv/bin/python demo.py`, then `.venv/bin/python app.py .demo`.

For a playback check, run `.venv/bin/python demo_sync.py` and open `.demo/sync/sync.mp4` or `sync.m3u8`. The upper-left square flashes with each beep.

**Open blocks** reads half-hour MP4s named `2026-12-19_18-00_Auto.mp4` or `2026-12-19_18-00_Panoramic.mp4`. Use one folder per rink surface. Camera and venue times come from the filenames.

Pick a camera. Scrub inside a block or click the lower timeline to jump between blocks. Space pauses playback. Left/Right skips ten seconds in preview or review. In the editor, hold Shift for one-second steps and use I/O to mark the start and end in either order. Drag either mark on the lower timeline to adjust the cut and release to preview it. Shift+O plays the last five seconds of the selection. Exports use stream copy for speed, so cuts may land on nearby keyframes.

**Find venue** opens a recording by rink, camera and venue-local half-hour. Use **+30 min** to extend the timeline. The last five venues appear first on an empty search. Short streams are flagged because their position within the half-hour is uncertain.

Rinkcut checks your saved session with LiveBarn on startup. If it has expired, sign in to unlock the editor. For **Sign in from config**, copy [config.example.toml](config.example.toml) to `config.toml` and fill in your credentials. If the default file is missing, choose your existing file when prompted. Rinkcut remembers its path. Keep this plaintext file private. For a shared computer, use **LiveBarn → Log out** and set `remember_session = false` under `[livebarn]` to use a private session on future launches.

On LiveBarn’s single-stream prompt, Rinkcut stops the other stream once to resume here.

Mark both ends and choose **Export MP4**. For each block, Rinkcut fetches only the playlist chunks touching your selection, then trims and joins them locally. This supports completed, unencrypted MPEG-TS playlists. Overall progress weights blocks by selected duration and reserves the final 10% for writing and verifying the MP4. During download, the rate is estimated from bytes written to the temporary MP4. **Show details** lists each block, chunk count, and verification step. **Retry block** keeps completed blocks for the current export. Cancelling removes the temporary files. Chunk export has been verified with local HLS recordings.

To build a local desktop bundle, install `pyinstaller==6.22.3` in the same environment and run `python package.py`. The app in `dist` uses installed FFmpeg tools and reads optional credentials from `~/.config/rinkcut/config.toml`.

To test extraction without the editor, run `.venv/bin/python -m playlist_download clip.mp4 --start 989 --end 1049 --precise`. Paste an authorized LiveBarn media playlist URL at the hidden prompt. The times are seconds within one half-hour block.
