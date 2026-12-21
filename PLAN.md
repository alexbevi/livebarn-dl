# Remaining work

macOS is the current target. Package and test Windows and Linux after the macOS workflow is stable.

- Verify a full live export across several blocks. Compare the first and last frames and the audio at each join with LiveBarn playback. Include a partial block.
- Compare livebarn-dl with the original downloader on the same authorized playlist. Measure chunk transfer and MP4 writing separately. Keep an optimization only if the output stays correct and the timings improve.
- Check that session expiry during an export allows sign-in and retry without discarding verified blocks.

Useful code entry points are `livebarn.py` for sign-in, `playback.py` for preview, `playlist_download.py` for HLS extraction, and `export.py` for writing the MP4. Keep signed playlist URLs out of logs and command arguments.
