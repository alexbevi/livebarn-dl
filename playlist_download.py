"""Fetch and verify the HLS chunks covering an interval in one recording."""
import re
from pathlib import Path

from PySide6.QtCore import QElapsedTimer, QObject, QProcess, QTimer, QUrl, Signal
from PySide6.QtNetwork import QNetworkAccessManager, QNetworkRequest

from export import block_streams, media_tool, probe_block
from hls import clip_playlist, media_variant, trusted
from recordings import BLOCK_MS


def transfer_error(stderr, failed):
    # FFmpeg errors can include signed URLs. Report only recognized causes.
    if match := re.search(rb"HTTP error (401|403)\b", stderr):
        return f"Chunk access denied (HTTP {match[1].decode()})."
    if b"extension" in stderr and (b"allowed" in stderr or b"mismatch" in stderr):
        return "FFmpeg rejected the chunk file extension."
    if b"Protocol" in stderr and b"whitelist" in stderr:
        return "FFmpeg rejected the chunk transport protocol."
    if b"Failed to open segment" in stderr or b"failed too many times, skipping" in stderr:
        return "FFmpeg could not download every selected chunk."
    if failed:
        return "FFmpeg could not download the selected chunks."
    return ""


class PlaylistDownload(QObject):
    status = Signal(str)
    progress = Signal(float)
    rate = Signal(float)
    ready = Signal(object)
    failed = Signal(str, bool)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.active = False
        self.reply = None
        self.network = QNetworkAccessManager(self)
        self.rate_clock = QElapsedTimer()
        self.rate_timer = QTimer(self, interval=1000)
        self.rate_timer.timeout.connect(self.sample_rate)
        self.transfer = QProcess(self)
        self.transfer.readyReadStandardOutput.connect(self.read_progress)
        self.transfer.finished.connect(self.transferred)
        self.transfer.errorOccurred.connect(self.process_error)
        self.probe = QProcess(self)
        self.probe.setStandardErrorFile(QProcess.nullDevice())
        self.probe.finished.connect(self.verified)
        self.probe.errorOccurred.connect(self.process_error)
        self.timeout = QTimer(self, interval=60000, singleShot=True)
        self.timeout.timeout.connect(lambda: self.fail("Playlist or chunk transfer timed out.", True))

    def start(self, url, start, stop, target, *, expected=BLOCK_MS):
        if self.active:
            return
        if not trusted(url.toString()) or not 0 <= start < stop <= max(BLOCK_MS, expected or 0):
            self.failed.emit("Use an HTTPS LiveBarn playlist and a valid half-hour interval.", False)
            return
        if target.exists():
            self.failed.emit("Choose a new temporary chunk file.", False)
            return
        self.active = True
        self.start_ms, self.stop_ms, self.target = start, stop, target
        self.expected = expected
        self.timeout.start()
        self.status.emit("Loading playlist…")
        self.playlist_hops = 0
        self.fetch_playlist(url)

    def fetch_playlist(self, url):
        self.playlist_hops += 1
        if self.playlist_hops > 5 or not trusted(url.toString()):
            self.fail("Unexpected playlist redirect or rendition.", False)
            return
        request = QNetworkRequest(url)
        request.setAttribute(QNetworkRequest.RedirectPolicyAttribute, QNetworkRequest.ManualRedirectPolicy)
        reply = self.reply = self.network.get(request)
        reply.finished.connect(lambda: self.manifest(reply))

    def manifest(self, reply):
        reply.deleteLater()
        if reply is not self.reply:
            return
        self.reply = None
        status = reply.attribute(QNetworkRequest.HttpStatusCodeAttribute)
        redirect = reply.attribute(QNetworkRequest.RedirectionTargetAttribute)
        if redirect and status in (301, 302, 303, 307, 308):
            self.fetch_playlist(reply.url().resolved(redirect))
            return
        if status != 200:
            denied = status in (401, 403)
            detail = f" (HTTP {status})" if status else ""
            message = "Playlist access denied" if denied else "Could not load playlist"
            self.fail(f"{message}{detail}.", not denied)
            return
        data = bytes(reply.readAll())
        url = reply.url().toString(QUrl.FullyEncoded)
        try:
            variant = media_variant(data, url)
            if variant:
                self.fetch_playlist(QUrl(variant))
                return
            self.clip = clip_playlist(data, url, self.start_ms, self.stop_ms, expected=self.expected)
        except ValueError as error:
            self.fail(str(error), True)
            return
        count = self.clip.data.count(b"#EXTINF:")
        self.status.emit(f"Downloading {count} {'chunk' if count == 1 else 'chunks'}…")
        self.bytes_written = self.last_bytes = 0
        self.rate_clock.start()
        self.rate_timer.start()
        # Preserve the video timeline when FFmpeg encounters an audio timestamp jump.
        self.transfer.start(media_tool("ffmpeg"), [
            "-copyts", "-start_at_zero", "-v", "warning", "-nostdin", "-n", "-progress", "pipe:1",
            "-protocol_whitelist", "pipe,https,tls,tcp", "-f", "hls", "-i", "pipe:0",
            "-map", "0:v:0", "-map", "0:a:0?", "-c", "copy", str(self.target)])
        self.transfer.write(self.clip.data)
        self.transfer.closeWriteChannel()

    def read_progress(self):
        while self.transfer.canReadLine():
            key, _, value = bytes(self.transfer.readLine()).strip().partition(b"=")
            if not value.isdigit() or not self.active:
                continue
            if key == b"total_size":
                self.bytes_written = int(value)
            elif key == b"out_time_us":
                self.timeout.start()
                self.progress.emit(min(1, int(value) / (1000 * self.clip.span)))

    def sample_rate(self):
        # FFmpeg reports muxed bytes, so this approximates network throughput.
        elapsed_ms = max(1, self.rate_clock.restart())
        self.rate.emit(max(0, self.bytes_written - self.last_bytes) * 1000 / elapsed_ms)
        self.last_bytes = self.bytes_written

    def stop_rate(self):
        self.rate_timer.stop()
        self.rate.emit(-1)

    def transferred(self, code, status):
        stderr = bytes(self.transfer.readAllStandardError())
        if not self.active:
            return
        # Stream copy can correct repeated DTS values with a warning. Still reject
        # missing chunks even if FFmpeg writes an MP4 and returns success.
        message = transfer_error(stderr, code != 0 or status != QProcess.NormalExit)
        if message:
            self.fail(message, "access denied" not in message)
            return
        self.timeout.start()
        self.stop_rate()
        self.progress.emit(-1)
        self.status.emit("Checking video…")
        probe_block(self.probe, self.target)

    def verified(self, code, status):
        if not self.active:
            return
        try:
            if code or status != QProcess.NormalExit:
                raise ValueError("Cannot read the downloaded recording.")
            block_streams(bytes(self.probe.readAllStandardOutput()), self.clip.span)
        except ValueError as error:
            self.fail(str(error), True)
            return
        self.timeout.stop()
        self.active = False
        self.ready.emit(self.clip)

    def process_error(self, error):
        if self.active and error == QProcess.FailedToStart:
            self.fail("Could not start FFmpeg or ffprobe. Check PATH.", False)

    def cancel(self):
        if not self.active:
            return
        self.active = False
        self.timeout.stop()
        self.stop_rate()
        if self.reply:
            reply, self.reply = self.reply, None
            reply.abort()
        for process in (self.transfer, self.probe):
            if process.state() != QProcess.NotRunning:
                process.kill()
                process.waitForFinished(2000)
        try:
            self.target.unlink(missing_ok=True)
        except OSError:
            return False
        return True

    def fail(self, message, retryable):
        if self.cancel() is False:
            self.failed.emit("Cannot remove the incomplete recording.", False)
        else:
            self.failed.emit(message, retryable)


def main():
    """Export one playlist interval from the command line."""
    import argparse
    import getpass
    import sys
    from tempfile import TemporaryDirectory

    from PySide6.QtCore import QCoreApplication

    from export import Export

    parser = argparse.ArgumentParser(description="Export one interval from an authorized LiveBarn HLS playlist.")
    parser.add_argument("output", type=Path)
    parser.add_argument("--start", type=float, default=0, help="Start in seconds within the block")
    parser.add_argument("--end", type=float, default=1800, help="End in seconds within the block")
    parser.add_argument("--precise", action="store_true", help="Re-encode for frame-accurate cuts")
    args = parser.parse_args()
    if not 0 <= args.start < args.end <= BLOCK_MS / 1000:
        parser.error("Choose a range from 0 through 1800 seconds.")
    start, stop = round(args.start * 1000), round(args.end * 1000)
    if stop <= start:
        parser.error("The selection must span at least one millisecond.")
    target = args.output.expanduser().resolve()
    if target.suffix.lower() != ".mp4" or target.exists() or not target.parent.is_dir():
        parser.error("Choose a new .mp4 file in an existing directory.")

    source = getpass.getpass("LiveBarn playlist URL: ") if sys.stdin.isatty() else sys.stdin.readline()
    app = QCoreApplication([])
    worker = PlaylistDownload(app)
    exporter = Export(app)
    worker.status.connect(lambda stage: print(stage, flush=True))

    def finish(code, message):
        print(message, file=sys.stderr if code else sys.stdout, flush=True)
        app.exit(code)

    with TemporaryDirectory(dir=target.parent) as directory:
        partial = Path(directory) / "chunks.mp4"
        worker.ready.connect(lambda clip: exporter.run(
            [partial], QUrl.fromLocalFile(str(target)), clip.offset, clip.length,
            precise=args.precise, durations=[clip.span]))
        worker.failed.connect(lambda message, _: finish(1, message))
        exporter.finished.connect(lambda file, message: finish(0, f"Saved {target}") if file.toString()
                                  else finish(1, message))
        QTimer.singleShot(0, lambda: worker.start(QUrl(source.strip()), start, stop, partial))
        return app.exec()


if __name__ == "__main__":
    raise SystemExit(main())
