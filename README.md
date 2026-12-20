# Rinkcut

Install Python 3.12, uv and FFmpeg (including ffprobe). From the project folder run

```sh
uv venv --python 3.12
uv pip install -r requirements.txt
.venv/bin/python app.py
```

On Windows use `.venv\Scripts\python.exe`. For a four-block demo run `.venv/bin/python demo.py`, then `.venv/bin/python app.py .demo`.

**Open blocks** reads half-hour MP4s named `2026-12-19_18-00_Auto.mp4` or `2026-12-19_18-00_Panoramic.mp4`. Use one folder per rink surface. Camera and venue times come from the filenames.

Pick a camera. Scrub inside a block or click the lower timeline to jump between blocks. Space pauses, Shift+Left/Right moves one second, and I/O mark the start and end. Choose **Precise cuts** for exact timing.

**LiveBarn** opens the official site. Sign in manually or copy [config.example.toml](config.example.toml) to `config.toml` and use **Fill sign-in field** on each screen. Keep the plaintext file private. Automatic recording discovery is still pending.
