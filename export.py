import json
import math
import os
import tempfile
from pathlib import Path

from PySide6.QtCore import QObject, QProcess, QUrl, Signal, Slot

from recordings import selection


def playlist(paths):
    lines = []
    for path in paths:
        if "\n" in str(path) or "\r" in str(path):
            raise ValueError("Rename the folder to remove line breaks.")
        escaped = path.as_posix().replace("'", "'\\''")
        lines.append(f"file '{escaped}'\nduration 1800\n")
    return "".join(lines)


def cut_args(source, length, precise):
    codec = (["-c:v", "libx264", "-crf", "18", "-preset", "medium",
              "-c:a", "aac", "-b:a", "192k"] if precise else ["-c", "copy"])
    return [*source, "-t", str(length / 1000),
            "-map", "0:v:0", "-map", "0:a:0?", *codec, "-movflags", "+faststart"]


class Export(QObject):
    progress = Signal(float)
    finished = Signal(QUrl, str)

    def __init__(self, parent, blocks=()):
        super().__init__(parent)
        self.blocks = blocks
        self.process = QProcess(self)
        self.process.finished.connect(self.complete)
        self.process.errorOccurred.connect(self.error)
        self.process.readyReadStandardOutput.connect(self.read_progress)
        self.temp = None

    @Slot(str, QUrl, int, int, bool)
    def saveBlocks(self, camera, target, start, stop, precise):
        try:
            paths, offset = selection(self.blocks, camera, start, stop)
        except ValueError as exc:
            self.finished.emit(QUrl(), str(exc))
            return
        self.run(paths, target, offset, stop - start, precise)

    @Slot(QUrl, QUrl, int, int, bool)
    def save(self, source, target, start, stop, precise):
        self.run([Path(source.toLocalFile())], target, start, stop - start, precise)

    def run(self, paths, target, start, length, precise):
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
        source = ["-ss", str(start / 1000)]
        if len(paths) == 1:
            source.extend(["-i", str(paths[0])])
        else:
            manifest = self.partial.with_suffix(".ffconcat")
            try:
                manifest.write_text(playlist(paths), encoding="utf8")
            except (OSError, ValueError):
                self.finish("Cannot prepare the recording list.")
                return
            source.extend(["-f", "concat", "-safe", "0", "-i", str(manifest)])
        self.args = cut_args(source, length, precise)
        self.cancelled = False
        self.pending = list(reversed(paths)) if len(paths) > 1 else []
        self.layout = None
        self.length = length
        self.next_input()

    def next_input(self):
        if self.pending:
            self.stage = "input"
            fields = "codec_type,codec_name,width,height,pix_fmt,time_base,sample_rate,channels"
            self.process.start("ffprobe", [
                "-v", "error", "-show_entries", f"stream={fields}:format=duration",
                "-of", "json", str(self.pending[-1])])
            return
        self.stage = "export"
        self.process.start("ffmpeg", [
            "-progress", "pipe:1", "-v", "error", "-nostdin", "-n", *self.args, str(self.partial)])

    def check_input(self):
        path = self.pending.pop()
        try:
            data = json.loads(bytes(self.process.readAllStandardOutput()))
            duration = float(data["format"]["duration"])
            streams = data["streams"]
            if not any(s["codec_type"] == "video" for s in streams):
                raise ValueError
        except (ValueError, KeyError, TypeError):
            self.finish(f"Cannot read {path.name}.")
            return
        if not math.isfinite(duration) or abs(duration - 1800) > 1:
            self.finish(f"{path.name} is not a full half-hour block.")
            return
        if self.layout is not None and self.layout != streams:
            self.finish(f"Incompatible audio or video in {path.name}.")
            return
        self.layout = streams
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
            self.process.start("ffprobe", ["-v", "error", "-select_streams", "v:0",
                                          "-show_entries", "stream=duration", "-of", "csv=p=0",
                                          str(self.partial)])
            return
        try:
            seconds = float(bytes(self.process.readAllStandardOutput()))
            if not math.isfinite(seconds) or seconds <= 0:
                raise ValueError
            if abs(seconds - self.length / 1000) > 3:
                self.finish("Unexpected export length. Check the blocks or use precise cuts.")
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
        self.finish("")

    def finish(self, message):
        self.temp.cleanup()
        self.temp = None
        self.finished.emit(QUrl() if message else QUrl.fromLocalFile(str(self.output)), message)
