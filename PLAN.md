# Remaining work

macOS is the current target. Package and test Windows and Linux after the macOS workflow is stable.

- Handle every media entry in a split half-hour. At Healthy Planet Arena on December 19, 2026, Auto had two entries in both the 18:00 and 18:30 slots. LiveBarn's media metadata puts roughly 5.5 seconds between the entries in each slot. The app currently opens the first playlist per half-hour, so preview and export can omit the later entry. Resolve each entry through the signed-in player and use its reported start and duration for selection and stitching.
- Verify a full live export across several blocks. Compare the first and last frames and the audio at each join with LiveBarn playback. Include a partial block.
- Compare livebarn-dl with the original downloader on the same authorized playlist. Measure chunk transfer and MP4 writing separately. Keep an optimization only if the output stays correct and the timings improve.
- Check that session expiry during an export allows sign-in and retry without discarding verified blocks.

Useful code entry points are `livebarn.py` for sign-in, `playback.py` for preview, `playlist_download.py` for HLS extraction, and `export.py` for writing the MP4. Keep signed playlist URLs out of logs and command arguments.
