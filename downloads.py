"""Download the selected blocks, then hand them to the MP4 writer."""
from pathlib import Path
from tempfile import TemporaryDirectory

from PySide6.QtCore import QObject, QTimer, QUrl, Signal

from playlist_download import PlaylistDownload
from recordings import BLOCK_MS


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

    def start(self, slots, camera, target, start, stop):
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
        self.clip_length = 0
        self.durations = []
        self.paths = []
        self.index = 0
        self.completed_pieces = set()
        self.parts_to_fetch = []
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
        if index == 0:
            self.report_progress(self.start_ms)
        # A piece can continue into the next slot, so slot changes must not rewind progress.
        if index == len(self.queue):
            self.timeout.stop()
            if not self.paths:
                self.fail("No recording overlaps the selection.")
                return
            self.report_progress(self.stop_ms)
            self.exporter.run(self.paths, self.target, self.offset, self.clip_length,
                              durations=self.durations)
            return
        self.parts_to_fetch = []
        # A retry must ignore callbacks from the previous page for this same interval.
        choice = self.queue[index] = self.queue[index].copy()
        self.label = f"{choice['time']} {choice['camera']} · Block {index + 1} of {len(self.queue)}"
        self.status.emit(f"{self.label} · Opening recording…")
        self.timeout.start(60000)
        self.browser.set_recording(choice)

    def player_ready(self, pieces):
        if not self.active or self.paused or self.download.active or self.index == len(self.queue):
            return
        choice = self.queue[self.index]
        if self.parts_to_fetch:
            return
        if self.browser.recording is not choice:
            self.fail("Recording changed. Retry the selection.")
            return
        if not self.browser.authenticated:
            self.fail("Sign in to LiveBarn to download this recording.")
            return
        self.timeout.stop()
        base = self.index * BLOCK_MS
        self.parts_to_fetch = []
        for piece in pieces:
            begin = base + piece["start"]
            if begin in self.completed_pieces:
                continue
            start = max(0, self.start_ms - begin)
            stop = min(piece["duration"], self.stop_ms - begin)
            if start < stop:
                self.parts_to_fetch.append((QUrl(piece["url"]), start, stop, piece["duration"], begin))
        if not pieces:
            self.pause("LiveBarn did not provide recording timestamps.")
            return
        self.next_piece()

    def next_piece(self):
        if not self.active or self.paused:
            return
        if not self.parts_to_fetch:
            self.index += 1
            QTimer.singleShot(0, self, self.next_block)
            return
        url, start, stop, duration, begin = self.parts_to_fetch.pop(0)
        self.exporter.progress.emit(-1)
        self.piece_begin = begin
        self.piece_start = begin + start
        self.piece_length = stop - start
        self.pending = Path(self.temp.name) / f"{len(self.paths)}.mp4"
        self.download.start(url, start, stop, self.pending, expected=duration)

    def download_progress(self, value):
        self.exporter.progress.emit(value)
        if value >= 0:
            position = self.piece_start + value * self.piece_length
            self.report_progress(position)

    def report_progress(self, position):
        progress = (position - self.start_ms) / (self.stop_ms - self.start_ms)
        self.overallProgress.emit(min(1, max(0, progress)))

    def downloaded(self, clip):
        if not self.paths:
            self.offset = clip.offset
        self.completed_pieces.add(self.piece_begin)
        self.status.emit(f"{self.label} · {clip.length / 1000:g} seconds verified")
        self.clip_length += clip.length
        self.durations.append(clip.span)
        self.paths.append(self.pending)
        self.report_progress(self.piece_start + clip.length)
        QTimer.singleShot(0, self, self.next_piece)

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
