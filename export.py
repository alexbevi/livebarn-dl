import json
import math
import os
import re
import shutil
import sys
import tempfile
from pathlib import Path

from PySide6.QtCore import QObject, QProcess, QSettings, QStandardPaths, QUrl, Signal, Slot

from recordings import BLOCK_MS, selection


def media_tool(name):
    # Finder launches do not normally inherit Homebrew's PATH entries.
    paths = os.environ.get("PATH", os.defpath)
    if sys.platform == "darwin":
        paths += ":/opt/homebrew/bin:/usr/local/bin"
    return shutil.which(name, path=paths) or name


def probe_block(process, path):
    fields = "codec_type,codec_name,width,height,pix_fmt,time_base,sample_rate,channels,duration"
    process.start(media_tool("ffprobe"), [
        "-v", "error", "-show_entries", f"stream={fields}", "-of", "json", str(path)])


def block_streams(output, expected=BLOCK_MS):
    try:
        streams = json.loads(output)["streams"]
        video = next(s for s in streams if s["codec_type"] == "video")
        duration = float(video["duration"])
    except (ValueError, KeyError, TypeError, StopIteration):
        raise ValueError("Cannot read video duration.") from None
    if not math.isfinite(duration) or abs(duration - expected / 1000) > 1:
        if expected != BLOCK_MS:
            raise ValueError("Incomplete video chunks.")
        raise ValueError("Video is not a full half-hour block.")
    # Durations can vary slightly between otherwise compatible recordings.
    for stream in streams:
        stream.pop("duration", None)
    return streams


def playlist(paths, start, durations):
    lines = []
    for path, duration in zip(paths, durations, strict=True):
        if "\n" in str(path) or "\r" in str(path):
            raise ValueError("Rename the folder to remove line breaks.")
        escaped = path.as_posix().replace("'", "'\\''")
        lines.append(f"file '{escaped}'\n")
        if start:
            lines.append(f"inpoint {start / 1000}\n")
        lines.append(f"duration {(duration - start) / 1000}\n")
        start = 0
    return "".join(lines)


def normalized_inputs(parts, start, length, durations):
    """Decode each selected interval independently, then encode the joined result once."""
    video = next(s for s in parts[0][1] if s["codec_type"] == "video")
    width, height = video["width"], video["height"]
    with_audio = any(s["codec_type"] == "audio" for _, streams in parts for s in streams)
    args, filters, labels = [], [], []
    for i, (path, streams) in enumerate(parts):
        keep = min(length, durations[i] - start)
        seconds = keep / 1000
        args.extend(["-ss", str(start / 1000), "-t", str(seconds), "-i", str(path)])
        filters.append(f"[{i}:v:0]setpts=PTS-STARTPTS,"
                       f"scale={width}:{height}:force_original_aspect_ratio=decrease,"
                       f"pad={width}:{height}:(ow-iw)/2:(oh-ih)/2,setsar=1,format=yuv420p[v{i}]")
        labels.append(f"[v{i}]")
        if with_audio:
            if any(s["codec_type"] == "audio" for s in streams):
                source = f"[{i}:a:0]aresample=48000:first_pts=0,aformat=channel_layouts=stereo,apad"
            else:
                source = "anullsrc=r=48000:cl=stereo"
            filters.append(f"{source},atrim=duration={seconds},asetpts=PTS-STARTPTS[a{i}]")
            labels.append(f"[a{i}]")
        length -= keep
        start = 0

    outputs = "[video][audio]" if with_audio else "[video]"
    filters.append(f"{''.join(labels)}concat=n={len(parts)}:v=1:a={int(with_audio)}{outputs}")
    args.extend(["-filter_complex", ";".join(filters), "-map", "[video]"])
    if with_audio:
        args.extend(["-map", "[audio]"])
    return args


def cut_args(source, length, precise):
    codec = (["-c:v", "libx264", "-crf", "18", "-preset", "medium",
              "-c:a", "aac", "-b:a", "192k"] if precise else ["-c", "copy"])
    return [*source, "-t", str(length / 1000),
            *codec, "-movflags", "+faststart"]


class Export(QObject):
    progress = Signal(float)
    status = Signal(str)
    finished = Signal(QUrl, str)

    def __init__(self, parent, blocks=()):
        super().__init__(parent)
        self.blocks = blocks
        self.process = QProcess(self)
        self.process.finished.connect(self.complete)
        self.process.errorOccurred.connect(self.error)
        self.process.readyReadStandardOutput.connect(self.read_progress)
        self.temp = None

    @Slot(str, result=QUrl)
    def suggest(self, name):
        folder = QSettings("Rinkcut", "Rinkcut").value("exportFolder", "", type=str)
        if not folder or not Path(folder).is_dir():
            folder = QStandardPaths.writableLocation(QStandardPaths.MoviesLocation)
        stem = re.sub(r'[<>:"/\\|?*\x00-\x1f]', "-", name)
        return QUrl.fromLocalFile(str(Path(folder or Path.home()) / f"{stem}.mp4"))

    @Slot(str, QUrl, int, int, bool)
    def saveBlocks(self, camera, target, start, stop, precise):
        try:
            paths, offset = selection(self.blocks, camera, start, stop)
        except ValueError as exc:
            self.finished.emit(QUrl(), str(exc))
            return
        self.run(paths, target, offset, stop - start, precise, full_blocks=True)

    @Slot(QUrl, QUrl, int, int, bool)
    def save(self, source, target, start, stop, precise):
        self.run([Path(source.toLocalFile())], target, start, stop - start, precise)

    def run(self, paths, target, start, length, precise, *, full_blocks=False, durations=None):
        if self.temp:
            return
        self.output = Path(target.toLocalFile())
        if not target.isLocalFile() or length <= 0 or not all(p.is_file() for p in paths):
            self.finished.emit(QUrl(), "Choose a local video and a valid selection.")
            return
        if self.output.exists():
            self.finished.emit(QUrl(), "Choose a new filename. Nothing was overwritten.")
            return
        try:
            self.temp = tempfile.TemporaryDirectory(dir=self.output.parent)
        except OSError:
            self.finished.emit(QUrl(), "Cannot write to that folder.")
            return
        self.partial = Path(self.temp.name) / "clip.mp4"
        self.parts = []
        self.start = start
        self.precise = precise
        self.paths = paths
        self.durations = durations or [BLOCK_MS] * len(paths)
        self.cancelled = False
        self.pending = list(reversed(paths)) if full_blocks or durations or len(paths) > 1 else []
        self.length = length
        if self.pending:
            self.status.emit(f"Checking {len(self.pending)} input files…")
        self.next_input()

    def next_input(self):
        if self.pending:
            self.stage = "input"
            probe_block(self.process, self.pending[-1])
            return
        if len(self.parts) > 1 and self.precise:
            source = normalized_inputs(self.parts, self.start, self.length, self.durations)
        else:
            source = []
            if len(self.paths) == 1:
                source.extend(["-ss", str(self.start / 1000), "-i", str(self.paths[0])])
            else:
                manifest = self.partial.with_suffix(".ffconcat")
                try:
                    manifest.write_text(playlist(self.paths, self.start, self.durations), encoding="utf8")
                except (OSError, ValueError):
                    self.finish("Cannot prepare the recording list.")
                    return
                source.extend(["-f", "concat", "-safe", "0", "-i", str(manifest)])
            source.extend(["-map", "0:v:0", "-map", "0:a:0?"])
        args = cut_args(source, self.length, self.precise)
        self.stage = "export"
        self.status.emit("Writing MP4…" if len(self.paths) == 1 else "Joining blocks and writing MP4…")
        self.process.start(media_tool("ffmpeg"), [
            "-progress", "pipe:1", "-v", "error", "-nostdin", "-n", *args, str(self.partial)])

    def check_input(self):
        path = self.pending.pop()
        try:
            streams = block_streams(bytes(self.process.readAllStandardOutput()), self.durations[len(self.parts)])
        except ValueError as error:
            self.finish(f"{path.name} · {error}")
            return
        if self.parts and self.parts[0][1] != streams and not self.precise:
            self.finish("Block formats differ and cannot be joined with stream copy.")
            return
        self.parts.append((path, streams))
        self.next_input()

    @Slot()
    def cancel(self):
        if self.temp:
            self.cancelled = True
            self.process.kill()

    def read_progress(self):
        if self.stage != "export":
            return
        while self.process.canReadLine():
            line = bytes(self.process.readLine())
            if line.startswith(b"out_time_us="):
                value = line.split(b"=")[1].strip()
                if value.isdigit():
                    self.progress.emit(min(.99, int(value) / 1000 / self.length))

    def error(self, code):
        if code == QProcess.FailedToStart:
            self.finish(f"Could not start {self.process.program()}. Check PATH.")

    def complete(self, code, status):
        if self.cancelled:
            self.finish("Export cancelled.")
            return
        if code or status != QProcess.NormalExit:
            self.finish(f"Cannot read {self.pending[-1].name}." if self.pending
                        else "Could not export this recording.")
            return
        if self.stage == "input":
            self.check_input()
            return
        if self.stage == "export":
            self.stage = "output"
            self.status.emit("Verifying the MP4…")
            self.process.start(media_tool("ffprobe"), ["-v", "error", "-select_streams", "v:0",
                                          "-show_entries", "stream=duration", "-of", "csv=p=0",
                                          str(self.partial)])
            return
        try:
            seconds = float(bytes(self.process.readAllStandardOutput()))
            if not math.isfinite(seconds) or seconds <= 0:
                raise ValueError
            if abs(seconds - self.length / 1000) > 3:
                self.finish("Unexpected export length. Try adjusting the selection.")
                return
        except ValueError:
            self.finish("No readable video in the exported MP4.")
            return
        try:
            if not self.partial.stat().st_size:
                self.finish("The export was empty.")
                return
            # Atomic publication without replacing an existing file.
            os.link(self.partial, self.output)
        except OSError:
            self.finish("Cannot publish the MP4. Try another folder or filename.")
            return
        QSettings("Rinkcut", "Rinkcut").setValue("exportFolder", str(self.output.parent))
        self.finish("")

    def finish(self, message):
        self.temp.cleanup()
        self.temp = None
        self.finished.emit(QUrl() if message else QUrl.fromLocalFile(str(self.output)), message)
