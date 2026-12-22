# livebarn-dl

<img src="assets/logo.png" alt="livebarn-dl filmstrip logo" width="96" height="96">

livebarn-dl previews LiveBarn recordings and joins the selected footage into one MP4.

## Download a build

[Releases](https://github.com/alexbevi/livebarn-dl/releases) provide macOS builds for Apple Silicon and Intel, plus Windows x64 and Linux x64 builds. Extract the archive and keep the bundle together. Install FFmpeg with ffprobe and make both commands available on your PATH. The Linux build targets Ubuntu 24.04 and needs its graphics and Qt runtime libraries. On a minimal install, see the Linux dependency step in the [build workflow](.github/workflows/build.yml). The macOS bundle uses ad hoc signing and is not notarized.

GitHub Actions builds and checks each package on its own OS. Pushing a tag such as `v0.1.0` publishes the four archives once all checks pass.

## Run on macOS

Install Python 3.12, uv, and FFmpeg with ffprobe. From this folder, run

```sh
uv venv --python 3.12
uv pip install -r requirements.txt
.venv/bin/python app.py
```

Sign in through LiveBarn. livebarn-dl checks the saved session on startup. You can also choose **Sign in from config** and select a private `config.toml` based on [config.example.toml](config.example.toml). Use `remember_session = false` for a private session on future launches. To end the saved session, log out in LiveBarn.

## Cut a clip

Use **Find venue** to choose a rink, date, half-hour and camera. Click a time above the timeline to open that half-hour, click the track to seek, or use **+30 min** to extend the timeline.

- **I** and **O** set the start and end. Drag either mark to adjust it.
- **Space** plays or pauses. **Left/Right** skips ten seconds. Hold **Shift** for one-second steps.
- **Play selection** previews the marks. **Shift+O** starts five seconds before the end, or at the start if the clip is shorter.

A half-hour can contain several recording pieces. The timeline uses LiveBarn's reported start times, and preview and export skip gaps between pieces. livebarn-dl copies the video and audio streams, so cuts may land on nearby keyframes.

Choose **Export MP4** to save. **Show details** lists the chunks, block checks and final write. The transfer rate estimates throughput from bytes written to the temporary MP4. Overall progress weights the download by selected duration and reserves the last 10% for writing and checking the output. Retry keeps verified blocks. Cancel removes temporary files.

## Screenshots

### Find a venue

![Venue search for Barrie with Peggy Hill Centre, Rink 2, and the Auto camera selected](assets/venue-selection.png)

### Set the start and end

![Recording preview with half-hour buttons and start and end marks on the timeline](assets/clip-selection.png)

### Export the MP4

![Export in progress with overall progress, download speed, and the activity log visible](assets/export-progress.png)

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
