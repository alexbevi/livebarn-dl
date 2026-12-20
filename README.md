# Rinkcut

With Python 3.12 and FFmpeg on PATH, run `uv run --with-requirements requirements.txt python app.py`. Pass an MP4 path to open it directly. Space toggles playback.

**LiveBarn** opens the official site. Sign in manually or copy `config.example.toml` to `config.toml` and use **Fill sign-in field** on each screen. The local file stores plaintext credentials. Keep it private.

For a four-block demo, run `python demo.py` followed by `python app.py .demo` in the activated environment. To use your own half-hour MP4s, pass a folder for one rink surface with files named like `2026-12-19_18-00_Auto.mp4` or `2026-12-19_18-00_Panoramic.mp4`.
