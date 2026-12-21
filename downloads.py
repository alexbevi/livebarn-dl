"""Collect selected chunks from authorized recordings before running one local export."""
from pathlib import Path
from tempfile import TemporaryDirectory

from PySide6.QtCore import QObject, QTimer, QUrl, Signal

from playlist_download import PlaylistDownload
from recordings import BLOCK_MS


def selection_progress(start, stop, index, progress):
    """Weight each block by the part of the selection it contributes."""
    completed = max(0, index * BLOCK_MS - start)
    current = min(stop, (index + 1) * BLOCK_MS) - max(start, index * BLOCK_MS)
    return min(1, (completed + max(0, current) * max(0, progress)) / (stop - start))


class BlockDownloads(QObject):
    status = Signal(str)
    retryAvailable = Signal(bool)
    overallProgress = Signal(float)
    rate = Signal(float)
    previewMoved = Signal()

    def __init__(self, browser, exporter):
        super().__init__(browser)
        self.browser = browser
        self.exporter = exporter
        self.temp = None
        self.paused = False
        self.download = PlaylistDownload(self)
        self.download.status.connect(lambda stage: self.status.emit(f"{self.label} · {stage}"))
        self.download.progress.connect(self.download_progress)
        self.download.rate.connect(self.rate)
        self.download.ready.connect(self.downloaded)
        self.download.failed.connect(self.download_failed)
        self.timeout = QTimer(self, singleShot=True)
        self.timeout.timeout.connect(lambda: self.pause("No download received. Check LiveBarn and retry."))
        exporter.finished.connect(self.cleanup)

    @property
    def active(self):
        return self.temp is not None

    def start(self, slots, camera, target, start, stop, precise, *, partial_duration=0):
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
        self.expected_first_duration = partial_duration or None
        self.clip_length = 0
        self.precise = precise
        self.durations = []
        self.paths = []
        self.index = 0
        try:
            self.temp = TemporaryDirectory(dir=path.parent)
        except OSError:
            self.exporter.finished.emit(QUrl(), "Cannot write to that folder.")
            return
        self.next_block()

    def next_block(self):
        if not self.active:
            return
        self.exporter.progress.emit(-1)
        index = self.index
        self.overallProgress.emit(selection_progress(self.start_ms, self.stop_ms, index, 0))
        if index == len(self.queue):
            self.timeout.stop()
            self.exporter.run(self.paths, self.target, self.offset, self.clip_length,
                              self.precise, durations=self.durations)
            return
        # A retry must ignore callbacks from the previous page for this same interval.
        choice = self.queue[index] = self.queue[index].copy()
        self.label = f"{choice['time']} {choice['camera']} · Block {index + 1} of {len(self.queue)}"
        self.status.emit(f"{self.label} · Opening recording…")
        self.timeout.start(60000)
        self.browser.set_recording(choice)

    def player_ready(self, url):
        if not self.active or self.paused or self.download.active or self.index == len(self.queue):
            return
        choice = self.queue[self.index]
        if self.browser.recording is not choice:
            self.fail("Recording changed. Retry the selection.")
            return
        if not self.browser.authenticated:
            self.fail("Sign in to LiveBarn to download this recording.")
            return
        self.timeout.stop()
        base = self.index * BLOCK_MS
        self.pending = Path(self.temp.name) / f"{self.index}.mp4"
        self.download.start(url, max(0, self.start_ms - base), min(BLOCK_MS, self.stop_ms - base),
                            self.pending, expected=self.expected_first_duration if not self.index else None)

    def download_progress(self, value):
        self.exporter.progress.emit(value)
        if value >= 0:
            self.overallProgress.emit(selection_progress(self.start_ms, self.stop_ms, self.index, value))

    def downloaded(self, clip):
        if not self.index:
            self.offset = clip.offset
        if clip.available < BLOCK_MS - 1000:
            self.status.emit(f"{self.label} · Partial recording · {clip.length / 1000:g} seconds included")
        else:
            self.status.emit(f"{self.label} · Chunk file verified")
        self.clip_length += clip.length
        self.durations.append(clip.span)
        self.paths.append(self.pending)
        self.index += 1
        QTimer.singleShot(0, self, self.next_block)

    def download_failed(self, message, retryable):
        if retryable:
            self.pause(message)
        else:
            self.fail(message)

    def cancel(self):
        self.fail("Export cancelled.")

    def fail(self, message):
        error = f"{self.label} · {message}"
        self.exporter.finished.emit(QUrl(), error)

    def stop_request(self):
        self.timeout.stop()
        self.browser.playback.stop()
        self.download.cancel()

    def pause(self, message):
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
            self.previewMoved.emit()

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
