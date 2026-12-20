"""Generate matching MP4 and HLS clips with a flash and beep 300 ms into each second."""
import subprocess
from pathlib import Path

folder = Path(".demo/sync")
folder.mkdir(parents=True, exist_ok=True)
subprocess.run([
    "ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i",
    "testsrc=size=480x270:rate=30:duration=8:decimals=2",
    # A late first audio packet exposes joins that discard the initial silence.
    "-itsoffset", "0.3", "-f", "lavfi", "-i",
    r"aevalsrc=0.25*sin(2*PI*880*t)*lt(mod(t\,1)\,0.08):s=48000:d=7.7",
    "-vf", "drawbox=0:0:80:80:white:fill:enable='between(mod(t,1),0.29,0.38)'",
    "-c:v", "libx264", "-pix_fmt", "yuv420p", "-g", "60", "-c:a", "aac", folder / "sync.mp4",
], check=True)
subprocess.run([
    "ffmpeg", "-v", "error", "-y", "-i", folder / "sync.mp4", "-c", "copy",
    "-hls_time", "2", "-hls_playlist_type", "vod", folder / "sync.m3u8",
], check=True)
