"""Build four half-hour blocks in each view for offline editing."""
import subprocess
from pathlib import Path

folder = Path(".demo")
folder.mkdir(exist_ok=True)
for index, time in enumerate(["18-00", "18-30", "19-00", "19-30"]):
    for camera in ("Auto", "Panoramic"):
        target = folder / f"2026-12-19_{time}_{camera}.mp4"
        if target.exists():
            continue
        size = "320x180" if camera == "Auto" else "480x160"
        subprocess.run([
            "ffmpeg", "-loglevel", "error", "-n", "-f", "lavfi", "-i",
            f"testsrc=size={size}:rate=2:duration=1800", "-vf", f"hue=h={index * 75}",
            "-c:v", "libx264", "-threads", "2", "-pix_fmt", "yuv420p", "-g", "10",
            "-preset", "veryfast", str(target)
        ], check=True)
