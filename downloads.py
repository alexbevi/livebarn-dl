"""Collect selected chunks from authorized recordings before running one local export."""
from pathlib import Path
from tempfile import TemporaryDirectory

from PySide6.QtCore import QObject, QProcess, QTimer, QUrl, Signal
from PySide6.QtNetwork import QNetworkAccessManager, QNetworkRequest

from export import block_streams, media_tool, probe_block
from hls import clip_playlist, trusted
from playback import download_menu, video_url
from recordings import BLOCK_MS


class BlockDownloads(QObject):
    status = Signal(str)
    retryAvailable = Signal(bool)
    rangeChecked = Signal(str)

    def __init__(self, browser, exporter):
        super().__init__(browser)
        self.browser = browser
        self.exporter = exporter
        self.temp = None
        self.checking = False
        self.paused = False
        self.request = None
        self.network = QNetworkAccessManager(self)
        self.transfer = QProcess(self)
        self.transfer.setStandardErrorFile(QProcess.nullDevice())
        self.transfer.readyReadStandardOutput.connect(self.progress)
        self.transfer.finished.connect(self.received)
        self.transfer.errorOccurred.connect(self.transfer_error)
        self.waiting = False
        self.probe = QProcess(self)
        self.probe.finished.connect(self.checked)
        self.probe.errorOccurred.connect(self.probe_error)
        self.timeout = QTimer(self, singleShot=True)
        self.timeout.timeout.connect(lambda: self.pause("No download received. Check LiveBarn and retry."))
        exporter.finished.connect(self.cleanup)

    @property
    def active(self):
        return self.checking or self.temp is not None

    def check_range(self, slots, camera, first, last):
        if self.browser.download:
            self.rangeChecked.emit("Finish the current download first.")
            return
        self.checking = True
        self.preview = self.browser.recording
        self.queue = [dict(self.preview, **slot, camera=camera) for slot in slots[first:last + 1]]
        self.index = 0
        # Only the access check can visit the current preview out of order.
        if self.preview in self.queue and self.browser.view.url() == video_url(self.preview):
            self.queue.insert(0, self.queue.pop(self.queue.index(self.preview)))
            self.next_block(reuse_preview=True)
        else:
            self.next_block()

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
        self.start_ms = start % BLOCK_MS
        self.stop_ms = self.start_ms + stop - start
        self.target = target
        self.precise = precise
        self.durations = []
        self.paths = []
        self.index = 0
        self.cancelled = False
        try:
            self.temp = TemporaryDirectory(dir=path.parent)
        except OSError:
            self.exporter.finished.emit(QUrl(), "Cannot write to that folder.")
            return
        self.next_block()

    def next_block(self, *, reuse_preview=False):
        if not self.active:
            return
        index = self.index
        if index == len(self.queue):
            if self.checking:
                self.finish_check("")
                return
            self.timeout.stop()
            self.status.emit("Checking recordings and exporting MP4…")
            self.exporter.run(self.paths, self.target, self.offset, self.stop_ms - self.start_ms,
                              self.precise, durations=self.durations)
            return
        # A retry must ignore callbacks from the previous page for this same interval.
        choice = self.queue[index] = self.queue[index].copy()
        stage = "Check" if self.checking else "Block"
        self.label = f"{choice['time']} {choice['camera']} · {stage} {index + 1} of {len(self.queue)}"
        self.status.emit(self.label)
        self.timeout.start(60000)
        self.browser.set_recording(choice, load=not reuse_preview)
        if reuse_preview:
            self.player_ready()

    def player_ready(self, url=None):
        if not self.active or self.paused or self.waiting or self.request:
            return
        if self.probe.state() != QProcess.NotRunning:
            return
        if self.index == len(self.queue):
            return
        choice = self.queue[self.index]
        if self.browser.recording is not choice:
            self.fail("Recording changed. Retry the selection.")
            return
        self.waiting = True

        def selected(result):
            if not self.waiting or self.browser.recording is not choice:
                return
            if self.checking and result == "available":
                self.waiting = False
                self.index += 1
                self.next_block()
            elif result == "available" and url and trusted(url.toString()):
                self.waiting = False
                self.fetch(url)
            elif result == "premium":
                self.fail("LiveBarn requires Premium for full blocks.")
            else:
                self.fail("Full block unavailable for this camera.")

        download_menu(self.browser.view, choice, selected,
                      active=lambda: self.waiting and self.browser.recording is choice)

    def fetch(self, url):
        request = QNetworkRequest(url)
        request.setAttribute(QNetworkRequest.RedirectPolicyAttribute, QNetworkRequest.ManualRedirectPolicy)
        reply = self.request = self.network.get(request)
        reply.finished.connect(lambda: self.manifest(reply))

    def manifest(self, reply):
        reply.deleteLater()
        if reply is not self.request:
            return
        self.request = None
        if reply.attribute(QNetworkRequest.HttpStatusCodeAttribute) != 200:
            self.pause("Playlist unavailable. Reload the block and retry.")
            return
        base = self.index * BLOCK_MS
        try:
            data, offset, self.duration = clip_playlist(
                bytes(reply.readAll()), reply.url().toString(QUrl.FullyEncoded),
                max(0, self.start_ms - base), min(BLOCK_MS, self.stop_ms - base))
        except ValueError as error:
            self.pause(str(error))
            return
        if not self.index:
            self.offset = offset
        self.pending = Path(self.temp.name) / f"{self.index}.mp4"
        self.transfer.start(media_tool("ffmpeg"), [
            "-v", "error", "-xerror", "-nostdin", "-y", "-progress", "pipe:1",
            "-protocol_whitelist", "pipe,https,tls,tcp", "-f", "hls", "-i", "pipe:0",
            "-map", "0:v:0", "-map", "0:a:0?", "-c", "copy", str(self.pending)])
        self.transfer.write(data)
        self.transfer.closeWriteChannel()

    def progress(self):
        while self.transfer.canReadLine():
            line = bytes(self.transfer.readLine())
            if line.startswith(b"out_time_us="):
                value = line.partition(b"=")[2].strip()
                if value.isdigit():
                    self.timeout.start(60000)
                    percent = min(100, int(value) // (10 * self.duration))
                    self.status.emit(f"{self.label} · Downloading chunks {percent}%")

    def transfer_error(self, error):
        if error == QProcess.FailedToStart:
            self.fail("Could not start FFmpeg. Check PATH.")

    def received(self, code, status):
        if self.paused or not self.temp:
            return
        if code or status != QProcess.NormalExit:
            self.pause("Chunk download interrupted.")
            return
        self.timeout.stop()
        self.status.emit(f"{self.label} · Checking video…")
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
            block_streams(bytes(self.probe.readAllStandardOutput()), self.duration)
        except ValueError as error:
            try:
                self.pending.unlink(missing_ok=True)
            except OSError:
                self.fail("Cannot remove the incomplete recording.")
                return
            self.pause(str(error))
            return
        self.durations.append(self.duration)
        self.paths.append(self.pending)
        self.index += 1
        QTimer.singleShot(0, self, self.next_block)

    def finish_check(self, message):
        self.stop_request()
        self.checking = False
        self.restore_preview()
        self.rangeChecked.emit(message)

    def cancel(self):
        if self.checking:
            self.finish_check("Check cancelled.")
        elif self.probe.state() != QProcess.NotRunning:
            self.cancelled = True
            self.probe.kill()
        else:
            self.fail("Export cancelled.")

    def fail(self, message):
        error = f"{self.label} · {message}"
        if self.checking:
            self.finish_check(error)
        else:
            self.exporter.finished.emit(QUrl(), error)

    def stop_request(self):
        self.timeout.stop()
        self.browser.playback.stop()
        self.waiting = False
        if self.request:
            reply, self.request = self.request, None
            reply.abort()
        if self.transfer.state() != QProcess.NotRunning:
            self.transfer.kill()
            self.transfer.waitForFinished(2000)

    def pause(self, message):
        if self.checking:
            self.fail("Could not verify this block. Check LiveBarn.")
            return
        self.paused = True
        self.stop_request()
        self.status.emit(f"{self.label} · {message}")
        self.retryAvailable.emit(True)

    def retry(self):
        if not self.paused:
            return
        self.paused = False
        self.retryAvailable.emit(False)
        self.next_block()

    def restore_preview(self):
        if self.browser.recording != self.preview:
            self.browser.set_recording(self.preview, load=False)
            self.browser.downloadStatus.emit("reload")

    def cleanup(self):
        if not self.temp:
            return
        self.paused = True
        self.stop_request()
        self.paused = False
        self.retryAvailable.emit(False)
        self.restore_preview()
        self.temp.cleanup()
        self.temp = None
