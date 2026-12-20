import sys
from pathlib import Path

from PySide6.QtCore import Qt, QUrl
from PySide6.QtWidgets import QApplication
from PySide6.QtQml import QQmlApplicationEngine

from export import Export
from recordings import recordings, venue_blocks
from venues import Venues


def main():
    QApplication.setAttribute(Qt.AA_ShareOpenGLContexts)
    app = QApplication(sys.argv)
    browser = None
    slots = []

    def release():
        if browser and browser.recording:
            browser.playback.stop()
            browser.recording = None
            browser.view.load(QUrl("https://watch.livebarn.com/en/venue"))

    def preview(url):
        browser.hide()
        window.openPreview(url)
        window.requestActivate()

    def request_block(index, camera):
        block = slots[index]
        browser.set_recording(dict(browser.recording, **block, camera=camera))

    def browse(recording=None):
        nonlocal browser, slots
        if browser is None:
            from livebarn import Browser
            browser = Browser()
            browser.recordingReady.connect(window.offerDownload)
            browser.playback.ready.connect(preview)
            browser.playback.message.connect(lambda text: window.setProperty("previewStatus", text))
        if recording:
            choice = recording.toVariant()
            venues.remember(choice)
            browser.recording = choice
            slots = venue_blocks(choice)
            window.startPreview(choice, slots)
        browser.show()
        browser.raise_()
        browser.activateWindow()

    app.setApplicationName("Rinkcut")
    engine = QQmlApplicationEngine()
    initial = {}
    blocks = []
    if len(sys.argv) > 1:
        path = Path(sys.argv[1]).resolve()
        if path.is_dir():
            blocks = recordings(path)
            if not blocks:
                print("No recording blocks found.", file=sys.stderr)
                return 1
            initial["blocks"] = blocks
        else:
            initial["initialFile"] = QUrl.fromLocalFile(str(path))
    exporter = Export(engine, blocks)
    venues = Venues(engine)
    engine.setInitialProperties(dict(initial, exporter=exporter, venues=venues))
    engine.load(Path(__file__).with_name("Main.qml"))
    if not engine.rootObjects():
        return 1
    window = engine.rootObjects()[0]

    def open_folder(url):
        files = recordings(Path(url.toLocalFile()))
        if files:
            exporter.blocks = files
            window.setProperty("block", 0)
            window.setProperty("endMs", -1)
            window.setProperty("blocks", files)
        window.folderReady(bool(files))

    window.releaseStream.connect(release)
    window.blockRequested.connect(request_block)
    window.folderRequested.connect(open_folder)
    window.browseRequested.connect(browse)
    window.recordingRequested.connect(browse)
    return app.exec()


if __name__ == "__main__":
    sys.exit(main())
