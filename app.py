import ctypes
import os
import sys
from pathlib import Path

def quiet_media_log():
    from PySide6.QtCore import QLibraryInfo

    # Qt's FFmpeg backend writes complete playlist and segment URLs to native
    # stderr, outside Qt message handlers. Keep errors in the player UI.
    for kind in (QLibraryInfo.LibrariesPath, QLibraryInfo.BinariesPath):
        for path in Path(QLibraryInfo.path(kind)).glob("*avutil*"):
            try:
                if sys.platform == "win32":
                    handle = ctypes.windll.kernel32.GetModuleHandleW
                    handle.restype = ctypes.c_void_p
                    module = handle(path.name)
                    if not module:
                        continue
                    library = ctypes.CDLL(path.name, handle=module)
                else:
                    library = ctypes.CDLL(str(path), mode=os.RTLD_NOLOAD)
                library.av_log_set_level.restype = None
                library.av_log_set_level(-8)  # AV_LOG_QUIET
                return
            except (OSError, AttributeError):
                continue


def main():
    from PySide6.QtCore import Qt, QUrl
    from PySide6.QtGui import QIcon
    from PySide6.QtWidgets import QApplication
    from PySide6.QtQml import QQmlApplicationEngine

    from export import Export
    from recordings import recordings, venue_blocks
    from venues import Venues

    QApplication.setAttribute(Qt.AA_ShareOpenGLContexts)
    app = QApplication(sys.argv)
    app.setApplicationName("livebarn-dl")
    app.setWindowIcon(QIcon(str(Path(__file__).with_name("assets") / "logo.png")))
    if sys.argv[1:] == ["--check-build"]:
        from build_check import check_build
        return check_build(app)
    from livebarn import Browser
    from downloads import BlockDownloads
    browser = Browser()
    engine = QQmlApplicationEngine()
    window = None
    slots = []

    def release():
        if browser.recording:
            browser.playback.stop()
            browser.recording = None
            browser.target.hide()
            browser.target.clear()
            browser.view.load(QUrl("https://watch.livebarn.com/en/venue"))

    def export_recording(camera, target, start, stop):
        if browser.download:
            exporter.finished.emit(QUrl(), "Finish the current download first.")
            return
        browser.queue.start(slots, camera, target, start, stop)

    def cancel():
        if exporter.temp:
            exporter.cancel()
        elif browser.queue.active:
            browser.queue.cancel()

    def preview(_url):
        if browser.queue.active:
            browser.queue.player_ready(browser.playback.pieces)
            return
        quiet_media_log()
        browser.hide()
        window.openPreviewPieces(browser.playback.pieces)
        window.requestActivate()

    def extend():
        if slots:
            last = slots[-1]
            slots.append(venue_blocks(last, 2)[1])
            window.setProperty("blocks", slots)

    def request_block(index, camera):
        block = slots[index]
        browser.set_recording(dict(browser.recording, **block, camera=camera))

    def browse(recording=None):
        nonlocal slots
        if recording:
            choice = recording.toVariant()
            venues.remember(choice)
            browser.recording = choice
            slots = venue_blocks(choice)
            window.startPreview(choice, slots)
        browser.show()
        browser.raise_()
        browser.activateWindow()

    def lock():
        if window:
            window.requireSignIn()
            window.hide()

    def unlock():
        if window:
            window.show()
            window.requestActivate()
            browser.hide()
            return
        open_editor()
        if window:
            browser.hide()

    venues = exporter = None

    def open_editor():
        nonlocal window, venues, exporter
        initial = {}
        blocks = []
        if len(sys.argv) > 1:
            path = Path(sys.argv[1]).resolve()
            if path.is_dir():
                blocks = recordings(path)
                if not blocks:
                    print("No recording blocks found.", file=sys.stderr)
                    app.exit(1)
                    return
                initial["blocks"] = blocks
            else:
                initial["initialFile"] = QUrl.fromLocalFile(str(path))
        exporter = Export(engine, blocks)
        venues = Venues(engine)
        engine.setInitialProperties(dict(initial, exporter=exporter, venues=venues))
        engine.load(Path(__file__).with_name("Main.qml"))
        if not engine.rootObjects():
            app.exit(1)
            return
        window = engine.rootObjects()[0]

        window.exportRecording.connect(export_recording)
        window.cancelJob.connect(cancel)
        window.releaseStream.connect(release)
        window.extendRequested.connect(extend)
        window.blockRequested.connect(request_block)
        window.browseRequested.connect(browse)
        window.recordingRequested.connect(browse)
        browser.queue = BlockDownloads(browser, exporter)
        window.retryBlock.connect(browser.queue.retry)
        browser.queue.retryAvailable.connect(lambda value: window.setProperty("canRetry", value))
        browser.queue.status.connect(window.exportStage)
        browser.queue.previewMoved.connect(lambda: window.setProperty("previewReloadRequired", True))
        browser.queue.overallProgress.connect(lambda value: window.setProperty("downloadProgress", value))
        browser.queue.rate.connect(lambda value: window.setProperty("transferRate", value))
        browser.recordingReady.connect(window.offerDownload)
        browser.playback.ready.connect(preview)
        browser.playback.message.connect(
            lambda text: None if browser.queue.active else window.setProperty("previewStatus", text))

    browser.signInRequired.connect(lock)
    browser.signedIn.connect(unlock)
    browse()
    return app.exec()


if __name__ == "__main__":
    check_log = os.environ.get("LIVEBARN_BUILD_CHECK_LOG")
    if sys.argv[1:] == ["--check-build"] and check_log:
        from contextlib import redirect_stderr, redirect_stdout
        import traceback

        with open(check_log, "w", encoding="utf-8", buffering=1) as log:
            with redirect_stdout(log), redirect_stderr(log):
                try:
                    sys.exit(main())
                except Exception:
                    traceback.print_exc()
                    sys.exit(1)
    sys.exit(main())
