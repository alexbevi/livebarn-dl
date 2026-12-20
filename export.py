import os
import tempfile
from pathlib import Path

from PySide6.QtCore import QObject, QProcess, QUrl, Signal, Slot


def cut_args(source, start, length, precise):
    codec = (["-c:v", "libx264", "-crf", "18", "-preset", "medium",
              "-c:a", "aac", "-b:a", "192k"] if precise else ["-c", "copy"])
    return ["-ss", str(start / 1000), "-i", source, "-t", str(length / 1000),
            "-map", "0:v:0", "-map", "0:a:0?", *codec, "-movflags", "+faststart"]


class Export(QObject):
    finished = Signal(QUrl, str)

    def __init__(self, parent):
        super().__init__(parent)
        self.process = QProcess(self)
        self.process.finished.connect(self.complete)
        self.process.errorOccurred.connect(self.error)
        self.temp = None

    @Slot(QUrl, QUrl, int, int, bool)
    def save(self, source, target, start, stop, precise):
        if self.temp:
            return
        self.output = Path(target.toLocalFile())
        if not source.isLocalFile() or not target.isLocalFile() or stop <= start:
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
        args = cut_args(source.toLocalFile(), start, stop - start, precise)
        self.process.start("ffmpeg", ["-v", "error", "-nostdin", "-n", *args, str(self.partial)])

    def error(self, code):
        if code == QProcess.FailedToStart:
            self.finish("Could not start FFmpeg. Check PATH.")

    def complete(self, code, status):
        if code or status != QProcess.NormalExit:
            self.finish("FFmpeg could not export this recording.")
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
