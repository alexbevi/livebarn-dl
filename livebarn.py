"""LiveBarn's own sign-in and venue browser."""
import json
import sys
import tomllib
from pathlib import Path

from PySide6.QtCore import QSettings, QStandardPaths, QTimer, QUrl, Signal
from PySide6.QtWebEngineCore import (
    QWebEngineDownloadRequest, QWebEngineProfile, QWebEngineProfileBuilder, QWebEngineScript,
)
from PySide6.QtWebEngineWidgets import QWebEngineView
from PySide6.QtWidgets import QApplication, QFileDialog, QMainWindow

from playback import Playback, video_url

CONFIG = (Path.home() / ".config" / "livebarn-dl" / "config.toml" if getattr(sys, "frozen", False)
          else Path(__file__).with_name("config.toml"))
FAVORITES = "https://watch.livebarn.com/en/favorite"
SIGN_IN = "https://watch.livebarn.com/en/signin"
PASSWORD = "https://auth.watch.livebarn.com/u/login/password"


def login_page(url):
    page = QUrl(url)
    page.setQuery(None)
    page.setFragment(None)
    return page.toString()


def config_path():
    saved = QSettings("Rinkcut", "Rinkcut").value("loginConfig", "", type=str)
    if saved:
        return Path(saved)
    if getattr(sys, "frozen", False) and not CONFIG.exists():
        legacy = CONFIG.parent.with_name("rinkcut") / "config.toml"
        if legacy.is_file():
            return legacy
    return CONFIG


def account_config():
    try:
        account = tomllib.loads(config_path().read_text(encoding="utf8")).get("livebarn")
    except (OSError, ValueError):
        return {}
    return account if isinstance(account, dict) else {}


def session_profile():
    path = Path(QStandardPaths.writableLocation(QStandardPaths.AppDataLocation)) / "LiveBarn"
    # Open the existing WebEngine profile without copying session cookies.
    legacy = path.parent.with_name("Rinkcut") / "LiveBarn"
    if not path.exists() and legacy.is_dir():
        path = legacy
    try:
        path.mkdir(mode=0o700, parents=True, exist_ok=True)
    except OSError:
        return None
    builder = QWebEngineProfileBuilder()
    builder.setPersistentStoragePath(str(path))
    builder.setHttpCacheType(QWebEngineProfile.MemoryHttpCache)
    return builder.createProfile("LiveBarn", QApplication.instance())


class Browser(QMainWindow):
    signedIn = Signal()
    signInRequired = Signal()
    recordingReady = Signal(QUrl)

    def __init__(self):
        super().__init__()
        self.setWindowTitle("livebarn-dl · LiveBarn")
        self.resize(1140, 820)
        remember = account_config().get("remember_session", True) is True
        profile = session_profile() if remember else None
        self.view = QWebEngineView(profile) if profile else QWebEngineView()
        if remember and not profile:
            self.statusBar().showMessage("Session storage unavailable. Using a private window.")
        self.setCentralWidget(self.view)
        bar = self.addToolBar("LiveBarn")
        bar.addAction("Back", self.view.back)
        bar.addAction("Reload", self.view.reload)
        self.login = bar.addAction("Sign in from config", self.sign_in)
        self.authenticated = False
        self.awaiting_password = False
        self.session_check = QTimer(self, interval=350)
        self.session_check.timeout.connect(self.check_session)
        self.login.setEnabled(False)
        self.form_check = QTimer(self, interval=300)
        self.form_check.timeout.connect(self.check_form)
        self.view.urlChanged.connect(self.password_step)
        self.download = None
        self.queue = None
        self.cancel = bar.addAction("Cancel download", self.cancel_download)
        self.cancel.setEnabled(False)
        self.view.page().profile().downloadRequested.connect(self.save_download)
        self.recording = None
        self.playback = Playback(self.view)
        self.playback.message.connect(self.statusBar().showMessage)
        self.view.loadFinished.connect(self.watch_recording)
        self.view.urlChanged.connect(self.watch_recording)
        self.view.page().setAudioMuted(True)
        self.return_after_login = False
        self.view.urlChanged.connect(self.after_login)
        self.target = self.addToolBar("Recording")
        self.insertToolBarBreak(self.target)
        self.target.hide()
        if profile:
            self.statusBar().showMessage("Checking your LiveBarn session…")
            QTimer.singleShot(20000, self, self.session_delayed)
        self.view.load(QUrl(FAVORITES if profile else SIGN_IN))

    def session_delayed(self):
        if not self.authenticated and login_page(self.view.url()) == FAVORITES:
            self.statusBar().showMessage("Could not confirm your session. Check your connection and click Reload.")

    def after_login(self, url):
        self.session_check.stop()
        if url.scheme() != "https" or url.host() != "watch.livebarn.com":
            return
        if url.path() == "/en/signin":
            self.statusBar().clearMessage()
            self.authenticated = False
            self.playback.stop()
            self.signInRequired.emit()
            self.return_after_login = bool(self.recording)
            self.show()
            self.raise_()
        elif not self.authenticated and url.path() == "/en/favorite":
            self.session_check.start()

    def check_session(self):
        url = self.view.url()

        def checked(ok):
            if not ok or self.authenticated or self.view.url() != url:
                return
            self.session_check.stop()
            self.statusBar().clearMessage()
            self.authenticated = True
            self.signedIn.emit()
            if self.return_after_login and self.recording:
                self.return_after_login = False
                self.open_recording()

        self.view.page().runJavaScript(
            """location.origin + location.pathname === 'https://watch.livebarn.com/en/favorite'
               && !!document.querySelector('a[href="/en/favorite"]')
               && !!document.querySelector('[data-testid="AccountCircleIcon"]')""",
            QWebEngineScript.ApplicationWorld, checked)

    def watch_recording(self, event):
        if self.recording and self.view.url() == video_url(self.recording) and not self.playback.request:
            self.playback.watch(self.recording)

    def open_recording(self):
        self.playback.stop()
        self.view.load(video_url(self.recording))

    def set_recording(self, recording, *, load=True):
        self.recording = recording
        self.target.clear()
        venue = recording["venue"]
        label = (f"{venue} · {recording['surface']} · {recording['date']} "
                 f"{recording['time']} ({recording['zone']}) · {recording['camera']}")
        self.target.addAction(label).setEnabled(False)
        self.target.addAction("Venue search", lambda: self.view.load(QUrl("https://watch.livebarn.com/en/venue")))
        self.target.show()
        if load:
            self.open_recording()

    def save_download(self, request):
        if not self.authenticated or (self.queue and self.queue.active):
            request.cancel()
            return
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

    def password_step(self, url):
        self.login.setEnabled(False)
        self.form_check.stop()
        page = login_page(url)
        if page in (SIGN_IN, PASSWORD):
            self.form_check.start()

    def check_form(self):
        url = self.view.url()
        password = url.host() == "auth.watch.livebarn.com"
        field = "password" if password else "email"

        def ready(visible):
            if not visible or self.view.url() != url or not self.form_check.isActive():
                return
            self.form_check.stop()
            self.login.setEnabled(True)
            if password and self.awaiting_password:
                self.awaiting_password = False
                self.sign_in()

        self.view.page().runJavaScript(
            f"""!!document.querySelector('input[type={field}]')?.offsetWidth""",
            QWebEngineScript.ApplicationWorld, ready)

    def sign_in(self):
        account = account_config()
        if not account and not config_path().exists():
            filename, _ = QFileDialog.getOpenFileName(
                self, "Choose LiveBarn config", str(Path.home()), "TOML (*.toml)")
            if not filename:
                return
            QSettings("Rinkcut", "Rinkcut").setValue("loginConfig", filename)
            account = account_config()
        if not account:
            self.statusBar().showMessage("Check config.toml or sign in manually.")
            return

        url = login_page(self.view.url())
        if url not in (SIGN_IN, PASSWORD):
            self.statusBar().showMessage("Only available on the LiveBarn sign-in page.")
            return
        field = "password" if url == PASSWORD else "email"
        value = account.get(field)
        if not isinstance(value, str) or not value or not isinstance(account.get("email"), str):
            self.submitted(False)
            return

        # Recheck after navigation and never send both credentials to the email page.
        script = """
            (() => {
                if (location.origin + location.pathname !== %s) return false;
                const input = document.querySelector('input[type=%s]');
                if (!input || !input.offsetWidth) return false;
                if (input.type === 'password') {
                    const user = input.form?.querySelector('input[name=username]');
                    if (!user?.readOnly || user.value.toLowerCase() !== %s) return false;
                }
                input.value = %s;
                input.dispatchEvent(new Event('input', {bubbles:true}));
                const label = input.type === 'password' ? "LOGIN" : "CONTINUE";
                const submit = [...document.querySelectorAll("button")].find(b =>
                    b.innerText.trim().toUpperCase() === label && b.offsetWidth);
                if (!submit || submit.disabled) return false;
                submit.click();
                return true;
            })()
        """ % (json.dumps(url), field, json.dumps(account.get("email", "").lower()), json.dumps(value))
        self.awaiting_password = url == SIGN_IN
        self.view.page().runJavaScript(script, QWebEngineScript.ApplicationWorld, self.submitted)

    def submitted(self, ok):
        if not ok:
            self.awaiting_password = False
        self.statusBar().showMessage("Signing in…" if ok else "Check config.toml or sign in manually.", 5000)
