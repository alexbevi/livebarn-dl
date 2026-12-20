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

Pick a camera. Scrub inside a block or click the lower timeline to jump between blocks. Space pauses, Shift+Left/Right moves one second, and I/O mark the start and end in either order. Drag either mark on the lower timeline to adjust the cut and release to preview it. Shift+O plays the last five seconds of the selection. Choose **Precise cuts** for exact timing.

**Find venue** opens a recording by rink, camera and venue-local half-hour. Use **+30 min** to extend the timeline. The last five venues appear first on an empty search. Short streams are flagged because their position within the half-hour is uncertain.

Rinkcut opens LiveBarn first. Sign in to unlock the editor, including local files. For **Sign in from config**, copy [config.example.toml](config.example.toml) to `config.toml` and fill in your credentials. If the default file is missing, choose your existing file when prompted. Rinkcut remembers its path. Keep this plaintext file private. Set `remember_session = true` under `[livebarn]` to let LiveBarn keep you signed in across launches. Use the account menu’s **Log out** before turning this off.

On LiveBarn’s single-stream prompt, Rinkcut stops the other stream once to resume here.

Use **Check downloads** for the current block. After marking a longer clip, **Check selection** checks each block without saving files, starting with the open preview if it’s in the selection. If LiveBarn enables 30-minute downloads, **Export MP4** fetches only the playlist chunks touching your selection, then trims and joins them locally. This supports completed, unencrypted MPEG-TS playlists. **Save current block** uses LiveBarn’s own file download. **Retry block** keeps completed blocks for the current export. Cancelling removes the temporary files. Chunk export has been verified with local HLS recordings. The test account showed Premium only.

To build a local desktop bundle, install `pyinstaller==6.22.3` in the same environment and run `python package.py`. The app in `dist` uses installed FFmpeg tools and reads optional credentials from `~/.config/rinkcut/config.toml`.
