"""LiveBarn's own sign-in and venue browser."""
import json
import tomllib
from pathlib import Path

from PySide6.QtCore import QUrl
from PySide6.QtWebEngineWidgets import QWebEngineView
from PySide6.QtWidgets import QMainWindow

CONFIG = Path(__file__).with_name("config.toml")
SIGN_IN = "https://watch.livebarn.com/en/signin"


class Browser(QMainWindow):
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
        self.view.load(QUrl(SIGN_IN))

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
