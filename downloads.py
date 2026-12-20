"""Collect authorized half-hour files before running one local export."""
from pathlib import Path
from tempfile import TemporaryDirectory

from PySide6.QtCore import QObject, QProcess, QTimer, QUrl, Signal
from PySide6.QtWebEngineCore import QWebEngineDownloadRequest

from export import block_streams, probe_block
from playback import download_menu, video_url
from recordings import BLOCK_MS


class BlockDownloads(QObject):
    status = Signal(str)
    retryAvailable = Signal(bool)

    def __init__(self, browser, exporter):
        super().__init__(browser)
        self.browser = browser
        self.exporter = exporter
        self.temp = None
        self.paused = False
        self.request = None
        self.waiting = False
        self.probe = QProcess(self)
        self.probe.finished.connect(self.checked)
        self.probe.errorOccurred.connect(self.probe_error)
        self.timeout = QTimer(self, singleShot=True)
        self.timeout.timeout.connect(lambda: self.pause("No download received. Check LiveBarn and retry."))
        exporter.finished.connect(self.cleanup)

    def start(self, slots, camera, target, start, stop, precise):
        path = Path(target.toLocalFile())
        if not target.isLocalFile() or path.exists():
            self.exporter.finished.emit(QUrl(), "Choose a new local MP4 filename.")
            return
        if camera not in ("Auto", "Panoramic") or not 0 <= start < stop <= len(slots) * BLOCK_MS:
            self.exporter.finished.emit(QUrl(), "Invalid recording selection.")
            return
        first = start // BLOCK_MS
        selected = slots[first:(stop - 1) // BLOCK_MS + 1]
        for index, slot in enumerate(selected):
            if slot["instant"] is None or slot["instant"] != selected[0]["instant"] + index * (BLOCK_MS // 1000):
                self.exporter.finished.emit(QUrl(), f"Clock change at {slot['time']}. Adjust the selection.")
                return
        self.preview = self.browser.recording
        self.queue = [dict(self.preview, **slot, camera=camera) for slot in selected]
        self.cut = (target, start % BLOCK_MS, stop - start, precise)
        self.paths = []
        self.cancelled = False
        try:
            self.temp = TemporaryDirectory(dir=path.parent)
        except OSError:
            self.exporter.finished.emit(QUrl(), "Cannot write to that folder.")
            return
        self.next_block()

    def next_block(self):
        if not self.temp:
            return
        index = len(self.paths)
        if index == len(self.queue):
            self.timeout.stop()
            self.status.emit("Checking recordings and exporting MP4…")
            self.exporter.run(self.paths, *self.cut, full_blocks=True)
            return
        # A retry must ignore callbacks from the previous page for this same interval.
        choice = self.queue[index] = self.queue[index].copy()
        self.label = f"{choice['time']} {choice['camera']} · Block {index + 1} of {len(self.queue)}"
        self.status.emit(self.label)
        self.timeout.start(60000)
        self.browser.set_recording(choice)

    def player_ready(self):
        if not self.temp or self.paused or self.waiting or self.request or self.probe.state() != QProcess.NotRunning:
            return
        if len(self.paths) == len(self.queue):
            return
        choice = self.queue[len(self.paths)]
        if self.browser.recording is not choice:
            self.fail("Recording changed. Retry the selection.")
            return
        self.waiting = True

        def selected(result):
            if not self.waiting or self.browser.recording is not choice:
                return
            if result == "premium":
                self.fail("LiveBarn requires Premium for full blocks.")
            elif result != "requested":
                self.fail("Full block unavailable for this camera.")

        download_menu(self.browser.view, choice, selected, submit=True,
                      active=lambda: self.waiting and self.browser.recording is choice)

    def accept(self, request):
        if not self.waiting or self.request or request.page() != self.browser.view.page():
            return
        choice = self.queue[len(self.paths)]
        if (self.browser.recording is not choice or self.browser.view.url() != video_url(choice)
                or not request.suggestedFileName().lower().endswith(".mp4")):
            self.fail("Unexpected download. Check LiveBarn and retry.")
            return
        self.waiting = False
        self.request = request
        request.setDownloadDirectory(self.temp.name)
        request.setDownloadFileName(f"{len(self.paths)}-{request.id()}.mp4")
        request.receivedBytesChanged.connect(self.progress)
        request.isFinishedChanged.connect(self.received)
        request.accept()

    def progress(self):
        self.timeout.start(60000)
        total = self.request.totalBytes()
        received = self.request.receivedBytes()
        count = f"{received * 100 // total}%" if total > 0 else f"{received / 1e6:.1f} MB"
        self.status.emit(f"{self.label} · {count}")

    def received(self):
        request = self.request
        self.request = None
        if request.state() != QWebEngineDownloadRequest.DownloadCompleted:
            self.pause("Download interrupted.")
            return
        self.timeout.stop()
        self.status.emit(f"{self.label} · Checking video…")
        self.pending = Path(request.downloadDirectory()) / request.downloadFileName()
        probe_block(self.probe, self.pending)

    def probe_error(self, error):
        if error == QProcess.FailedToStart:
            self.fail("Could not start ffprobe. Check PATH.")

    def checked(self, code, status):
        if self.cancelled:
            self.fail("Export cancelled.")
            return
        try:
            if code or status != QProcess.NormalExit:
                raise ValueError("Cannot read the downloaded recording.")
            block_streams(bytes(self.probe.readAllStandardOutput()))
        except ValueError as error:
            try:
                self.pending.unlink(missing_ok=True)
            except OSError:
                self.fail("Cannot remove the incomplete recording.")
                return
            self.pause(str(error))
            return
        self.paths.append(self.pending)
        QTimer.singleShot(0, self, self.next_block)

    def cancel(self):
        if self.probe.state() != QProcess.NotRunning:
            self.cancelled = True
            self.probe.kill()
        else:
            self.fail("Export cancelled.")

    def fail(self, message):
        self.exporter.finished.emit(QUrl(), f"{self.label} · {message}")

    def stop_request(self):
        self.timeout.stop()
        self.browser.playback.stop()
        self.waiting = False
        if self.request:
            self.request.isFinishedChanged.disconnect(self.received)
            self.request.receivedBytesChanged.disconnect(self.progress)
            self.request.cancel()
            self.request = None

    def pause(self, message):
        self.stop_request()
        self.paused = True
        self.status.emit(f"{self.label} · {message}")
        self.retryAvailable.emit(True)

    def retry(self):
        if not self.paused:
            return
        self.paused = False
        self.retryAvailable.emit(False)
        self.next_block()

    def cleanup(self):
        if not self.temp:
            return
        self.stop_request()
        self.paused = False
        self.retryAvailable.emit(False)
        if self.browser.recording != self.preview:
            self.browser.set_recording(self.preview, load=False)
            self.browser.downloadStatus.emit("reload")
        self.temp.cleanup()
        self.temp = None
