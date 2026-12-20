import sys
from pathlib import Path

from PySide6.QtCore import Qt, QUrl
from PySide6.QtWidgets import QApplication
from PySide6.QtQml import QQmlApplicationEngine

from export import Export
from recordings import recordings
from venues import Venues


def main():
    QApplication.setAttribute(Qt.AA_ShareOpenGLContexts)
    app = QApplication(sys.argv)
    browser = None

    def preview(url):
        browser.hide()
        window.openPreview(url, browser.recording)
        window.requestActivate()

    def browse(recording=None):
        nonlocal browser
        if browser is None:
            from livebarn import Browser
            browser = Browser()
            browser.recordingReady.connect(window.offerDownload)
            browser.playback.ready.connect(preview)
        if recording:
            choice = recording.toVariant()
            venues.remember(choice)
            browser.set_recording(choice)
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

    window.folderRequested.connect(open_folder)
    window.browseRequested.connect(browse)
    window.recordingRequested.connect(browse)
    return app.exec()


if __name__ == "__main__":
    sys.exit(main())
