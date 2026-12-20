# LiveBarn desktop clipper

A returning user picks a recent rink, date and rough game time, finds the opening faceoff and final whistle in streaming preview, then saves one playable MP4. No playlist URLs, offset arithmetic, intermediate filenames or manual joins.

## UX decisions for review

Open [the interactive study](review.html). The top strip jumps between mock screens and would disappear in the app. Rinkcut is a working name. The sample still comes from [LiveBarn’s Features page](https://www.livebarn.com/features). Replace it with authorized footage for development.

- **A · Side panel** is my starting choice. Keep the venue clock, range, cut method and output visible on a laptop. Preserve video aspect ratio.
- **B · Wide player** moves the inspector below the timeline. Prefer this if spotting the puck or reading jersey numbers matters more than vertical space. Use the whole frame in production even though the sample still is cropped.
- **Review exercise** — Choose Auto or Panoramic. Select block 1, scrub to 05:00 and press I. Jump straight to block 4, scrub to 25:00 and press O. Selection plays the whole range. The two middle blocks are included even if never previewed. Switch layouts without losing the marks. The demo starts with these marks set and simulates playback and export.
- **First use** — Sign in through LiveBarn. Return to the last venue, surface and camera when available. Search by venue or city, choose surface, date and approximate start in venue time. Load nearby availability first. The study fixes a two-hour window. The app should let it extend across midnight.
- **Picking the cut** — Clicking the track seeks without changing the range. Dragging a handle previews that boundary. Add five-second skips, keyboard nudging and a shortcut to play the final five seconds. Keep source playback independent of selection playback. Use one continuous time axis across files. Shade gaps and identify the missing local interval before export. Never silently shorten a game.
- **Saving** — Suggest Videos / venue - surface - date - start - camera.mp4 with a native Save dialog. Fast copy warns that endpoints may move. Precise re-encodes. Keep the selection after cancel, sign-in expiry or failure. Show the failing interval and a useful retry action. On success open the local file at zero with duration, Show in folder and Edit selection.

## LiveBarn access

[LiveBarn](https://www.livebarn.com/features) describes 30-day VOD access, auto and panoramic views, and 30-second or 30-minute downloads. Those product options do not establish recording boundaries, programmatic access, or permission for arbitrary exports. Check the [terms](https://www.livebarn.com/terms-of-use) and the account’s available download controls. Scope this to authorized personal use. No publishing, access-control workarounds or automatic purchases.

### macOS checkpoint · 2026-12-20

- **Local playback** on macOS 26.7.3 with Qt 6.10.3 and its FFmpeg backend. In one run of the [sync fixture](demo_sync.py), first frame and seek took 293 ms and 158 ms for MP4, 318 ms and 149 ms for local HLS.
- **Live preview** uses the surface ID, venue-local date and half-hour, and selected camera. The venue ID identifies a recent rink. Two adjacent Auto recordings each played at 1080p for a reported 1,800 seconds. Decoded timestamps matched seeks to 05:00 and 25:00. Session restore and sign-out worked across restarts.
- **Export** uses LiveBarn’s download menu. The test account showed Premium only. Checking the open block first reduced that response from 5.0 s to 0.3 s in one comparison. The four-block 110-minute export used simulated downloads.

With enabled downloads, compare a visible play on either side of a join against the official player and exported MP4, and repeat after session expiry. Keep credentials and signed URLs out of reports.

## Desktop architecture

Use **Python and PySide6** on macOS, Windows and Linux. Run from a Python virtual environment during development. Use the HTML study as the visual reference for the Qt Quick interface.

- **Qt Quick and QML** render the player, block navigation, in/out marks and export progress. Use Qt Multimedia’s MediaPlayer, AudioOutput and VideoOutput for streaming preview and saved MP4 playback.
- **Python** resolves recording metadata, checks coverage and camera consistency, and computes one ordered list of cuts for preview and export. Expose the selection and duration to QML through Qt properties and signals. Freeze the list when export starts.
- **QProcess** runs FFprobe and FFmpeg asynchronously. Read progress and errors through signals, handle cancellation and check the exit status before advancing. Keep network requests asynchronous and video decoding out of Python.
- **QSettings** stores recent venues, preferred camera and output directory. Keep credentials and signed media URLs out of preferences.

### First playback checkpoint

Play a short timecoded HLS fixture and local MP4 through [Qt Multimedia](https://doc.qt.io/qtforpython-6/PySide6/QtMultimedia/index.html) on each target. Check seeking, audio sync and the transition between adjacent blocks. Record the OS, Qt version, media backend, time to first frame, seek latency and failures. Track untested platforms explicitly.

Investigate LiveBarn’s supported sign-in flow before adding Qt WebEngine. Prefer the system browser if LiveBarn supports handing the session back to the app. Evaluate Qt WebEngine only if an embedded sign-in is needed and supported. Keep remote content isolated from local file and process controls. Persist supported session data in secure platform storage and clear it on sign-out.

Verify authorized access independently for Qt Multimedia preview and the download worker. Try one known recording in both camera modes, seek to the same play, and switch to the adjacent block. Distinguish authorization errors from playlist loading and codec failures. Resolve short-lived inputs just before use and keep sensitive URLs out of logs, saved jobs and command lines.

### Reuse the Python downloader

Extract the reusable parts of the [reviewed Python gist](https://gist.github.com/alexbevi/c4148c907d662792fe9307189458d802/8745ec8a123276eddb1e1ed2ef2b6e0d14c2fe73) into a Python module. Reuse finite-duration checks, stream copy, precise H.264/AAC encoding and no-overwrite finalization. Separate command construction from blocking CLI execution so QProcess can run each step.

Replace the single leading or trailing trim with explicit start and duration per block. Pass the ordered parts directly to the join step instead of sorting filenames. Initially use installed FFmpeg and FFprobe executables. Check their availability separately from Qt playback. Before packaging, verify codec support, licensing, signing and clean-machine launch on each platform.

### Block selection and camera consistency

Treat each source as a 30-minute block identified by venue, surface, absolute start and camera. Fetch the availability list first. Load video only on demand. Selecting a block moves the playhead without changing either mark. Show its local offset and venue clock simultaneously. I sets the inclusive start and O sets the exclusive end. In a new selection allow either mark first and disable export until both are valid. Keep marks across block jumps, reset them on venue or surface changes, and allow scrolling beyond four blocks. Preview Selection advances automatically, with the next block buffered near each transition.

**One camera per export.** Choose Auto or Panoramic once for preview and output. A switch keeps venue times, cancels old requests and reloads the current preview. Discard stale responses and recheck every selected block. If Panoramic is missing at 19:00, identify that interval and disable export. Offer changing the entire selection to Auto or adjusting the range. Never substitute another camera for one block. Freeze the chosen mode in the job and validate it against each source before downloading and joining. Include mode in cache keys, retries, saved names and progress. Matching codecs alone cannot establish camera identity.

Store absolute instants with the venue timezone. Use actual source timestamps and verify coverage. Resolve ambiguous local times and reject gaps. Intersect [start, end) with each block. Subtract the block start to get local offsets. Ignore empty intersections, including a block starting exactly at the end mark.

| Block (EST) | Local range | Keep |
| --- | --- | ---: |
| 1 · 18:00–18:30 | 05:00–30:00 | 25 min |
| 2 · 18:30–19:00 | Entire block | 30 min |
| 3 · 19:00–19:30 | Entire block | 30 min |
| 4 · 19:30–20:00 | 00:00–25:00 | 25 min |

18:05–19:55 gives 110 minutes (6,600 seconds). Download four authorized blocks, trim only the outer edges and join in time order. For one block apply both cuts to that source. A 110-minute selection beginning at 18:25 needs five blocks. Determine count from intersections, never duration alone.

### Export and speed

- Queue only the preview item and its next neighbor. Cancel stale seeks, coalesce drag updates and release old players. Preview necessarily fetches media. Delay export work until requested.
- Start with one worker. Copy compatible streams without decoding, use a private job directory for parts, and concatenate in timestamp order. Check stream layout, codec configuration and timestamps first. Offer a single normalized encode when incompatible or precise cuts are requested. Avoid repeated encoding.
- Parse FFmpeg machine-readable progress off the UI thread. Show processed duration versus planned duration, current part, then separate joining and checking stages. Use an indeterminate indicator when totals are unknown. Report completion only after validating streams, duration and readability and publishing without overwrite on the destination volume.
- On cancel stop the child and clean only job-owned scratch files. On retry reuse verified parts if still valid. Reauthorize expired sources and resume at the failed part. Never include session details in error output.
- Measure cold launch, time to first frame, seek latency, CPU, peak memory, bytes transferred and export wall time. Compare the gist and app on identical media, including join time. Separate local processing from network time. Try two concurrent transfers only if permitted and measured faster without hurting scrubbing. Check audio sync and boundary frames before accepting a speedup.

## Narrow delivery slices

Each row ends in a runnable checkpoint. Keep the same editor throughout.

| # | User-visible increment | Evidence to move on |
| --- | --- | --- |
| 1 | Sign in and preview one known rink recording in each camera mode | Reopen the session, seek to a known play, confirm download eligibility and sign out. Record the playback checkpoint results per platform. |
| 2 | Set both ends and save one single-camera clip | A local timecoded fixture works offline. Repeat on one authorized source. Cancel safely, export again and play the saved MP4. |
| 3 | Find a recording without a known ID | Search, select surface, date, approximate time and view. Reopen a recent rink. Handle unavailable footage. |
| 4 | Select across a boundary and export one file | Jump from block 1 to 4, mark both ends and verify 110 minutes and three joins. Check exact-boundary ends, a missing middle camera and switching modes during loading. |
| 5 | Choose precise cuts and recover failures | Compare keyframe and precise output. Exercise incompatible parts, expired session, existing output and disk failure without losing selection. |
| 6 | Tune and package | Record baseline and candidate timings, choose worker count, then launch and export on clean macOS, Windows and Linux systems. |

**Iteration support only.** Generate short local HLS fixtures with visible clocks, boundary markers and audio ticks. Keep a repeatable launch path into the editor and a probe command for output inspection. Add a small automated check for interval math if useful. No broad UI suite. Fixtures cannot validate LiveBarn access, real timestamps or network performance.
