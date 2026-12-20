"""LiveBarn's own sign-in and venue browser."""
import json
import sys
import tomllib
from pathlib import Path

from PySide6.QtCore import QUrl, Signal
from PySide6.QtWebEngineCore import QWebEngineDownloadRequest
from PySide6.QtWebEngineWidgets import QWebEngineView
from PySide6.QtWidgets import QApplication, QFileDialog, QMainWindow

CONFIG = (Path.home() / ".config" / "rinkcut" / "config.toml" if getattr(sys, "frozen", False)
          else Path(__file__).with_name("config.toml"))
SIGN_IN = "https://watch.livebarn.com/en/signin"


class Browser(QMainWindow):
    recordingReady = Signal(QUrl)

    def __init__(self):
        super().__init__()
        self.setWindowTitle("Rinkcut · LiveBarn")
        self.resize(1140, 820)
        self.view = QWebEngineView()
        self.setCentralWidget(self.view)
        bar = self.addToolBar("LiveBarn")
        bar.addAction("Back", self.view.back)
        bar.addAction("Reload", self.view.reload)
        bar.addAction("Fill sign-in field", self.fill)
        self.download = None
        self.cancel = bar.addAction("Cancel download", self.cancel_download)
        self.cancel.setEnabled(False)
        self.view.page().profile().downloadRequested.connect(self.save_download)
        self.target = self.addToolBar("Recording")
        self.insertToolBarBreak(self.target)
        self.target.hide()
        self.view.load(QUrl(SIGN_IN))

    def set_recording(self, recording):
        self.target.clear()
        venue = recording["venue"]
        label = (f"{venue} · {recording['surface']} · {recording['date']} "
                 f"{recording['time']} ({recording['zone']}) · {recording['camera']}")
        self.target.addAction(label).setEnabled(False)
        self.target.addAction("Copy venue", lambda: QApplication.clipboard().setText(venue))
        self.target.addAction("Venue search", lambda: self.view.load(QUrl("https://watch.livebarn.com/en/venue")))
        self.target.show()

    def save_download(self, request):
        if self.download or not request.suggestedFileName().lower().endswith(".mp4"):
            self.statusBar().showMessage("Choose one MP4 download at a time.")
            return
        filename, _ = QFileDialog.getSaveFileName(
            self, "Save recording", request.suggestedFileName(), "Video (*.mp4)")
        if not filename:
            return
        path = Path(filename).with_suffix(".mp4")
        if path.exists():
            self.statusBar().showMessage("File exists. Choose another name.")
            return
        self.download = request
        self.cancel.setEnabled(True)
        request.setDownloadDirectory(str(path.parent))
        request.setDownloadFileName(path.name)
        request.receivedBytesChanged.connect(self.report_download)
        request.isFinishedChanged.connect(self.download_finished)
        request.accept()

    def cancel_download(self):
        if self.download:
            self.download.cancel()

    def report_download(self):
        received = self.download.receivedBytes()
        total = self.download.totalBytes()
        progress = f"{received * 100 // total}%" if total > 0 else f"{received / 1e6:.1f} MB"
        self.statusBar().showMessage("Downloading " + progress)

    def download_finished(self):
        request = self.download
        self.download = None
        self.cancel.setEnabled(False)
        if request.state() == QWebEngineDownloadRequest.DownloadCompleted:
            path = Path(request.downloadDirectory()) / request.downloadFileName()
            self.statusBar().showMessage(f"Saved {path.name}")
            self.recordingReady.emit(QUrl.fromLocalFile(str(path)))
        else:
            self.statusBar().showMessage("Download stopped. " + request.interruptReasonString())

    def fill(self):
        try:
            account = tomllib.loads(CONFIG.read_text(encoding="utf8"))["livebarn"]
        except (OSError, ValueError, KeyError):
            self.statusBar().showMessage("Check config.toml or sign in manually.")
            return

        if self.view.url().toString().split("?")[0] != SIGN_IN:
            self.statusBar().showMessage("Only available on the LiveBarn sign-in page.")
            return

        # The site asks for email and password on separate screens. Never submit.
        fields = {key: account.get(key, "") for key in ("email", "password")}
        self.view.page().runJavaScript("""
            (() => {
                if (location.origin + location.pathname !== %s) return false;
                const input = document.querySelector('input[type=password], input[type=email]');
                const value = (%s)[input?.type];
                if (!input || !value) return false;
                Object.getOwnPropertyDescriptor(HTMLInputElement.prototype, 'value').set.call(input, value);
                input.dispatchEvent(new Event('input', {bubbles:true}));
                return true;
            })()
        """ % (json.dumps(SIGN_IN), json.dumps(fields)), self.on_filled)

    def on_filled(self, filled):
        self.statusBar().showMessage("Field filled." if filled else "Check config.toml or sign in manually.")
