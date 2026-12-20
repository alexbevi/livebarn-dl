"""Observe the selected VOD in the signed-in LiveBarn player."""
import json

from PySide6.QtCore import QElapsedTimer, QObject, QTimer, QUrl, Signal
from PySide6.QtWebEngineCore import QWebEngineScript


def video_url(choice):
    path = f"/en/video/{choice['surfaceId']}/{choice['date']}/{choice['time']}"
    return QUrl("https://watch.livebarn.com" + path)


# Resource timing entries stay in the document after switching views. Only
# consider a playlist requested after the selected camera changed.
PLAYER = """
(() => {
    if (location.origin + location.pathname !== %s) return "";
    const conflict = [...document.querySelectorAll('[role=dialog]')].find(d =>
        d.innerText.includes("You're streaming somewhere else") &&
        d.innerText.includes("Stop that stream and this one will start."));
    if (conflict) {
        const buttons = [...conflict.querySelectorAll("button")].filter(b =>
            b.innerText.trim() === "Stop" && !b.disabled && b.offsetWidth);
        if (buttons.length === 1 && !window.rinkcutResumed) {
            window.rinkcutResumed = true;
            buttons[0].click();
            return "resuming";
        }
        return "busy";
    }
    const camera = %s;
    const buttons = [...document.querySelectorAll("button")];
    const requested = buttons.find(b => b.innerText === camera);
    if (!requested || !document.querySelector("video")) return "";
    const playlists = performance.getEntriesByType("resource").filter(entry =>
        entry.responseStatus === 200 && new URL(entry.name).pathname.endsWith(".m3u8"));
    if (!playlists.length) return "";
    if (!requested.disabled) {
        if (window.rinkcutCamera !== camera) {
            window.rinkcutCamera = camera;
            window.rinkcutStart = performance.now();
            requested.click();
        }
        return "";
    }
    const latest = playlists.at(-1);
    if (latest.startTime < (window.rinkcutStart || 0)) return "";
    return latest.name;
})()
"""


class Playback(QObject):
    ready = Signal(QUrl)
    message = Signal(str)

    def __init__(self, view):
        super().__init__(view)
        self.view = view
        self.elapsed = QElapsedTimer()
        self.timer = QTimer(self)
        self.timer.setInterval(500)
        self.timer.timeout.connect(self.inspect)
        self.request = None
        view.loadStarted.connect(self.stop)

    def stop(self):
        self.timer.stop()
        self.request = None

    def watch(self, choice):
        self.stop()
        self.request = dict(choice)
        self.message.emit("Connecting to LiveBarn…")
        self.elapsed.start()
        self.timer.start()

    def inspect(self):
        choice = self.request
        if self.elapsed.hasExpired(45000):
            self.stop()
            self.message.emit("Preview timed out. Select the block to retry or open LiveBarn.")
            return
        target = video_url(choice)
        if self.view.url() != target:
            self.stop()
            return
        mode = {"Auto": "AUTO", "Panoramic": "PANO"}[choice["camera"]]
        script = PLAYER % (json.dumps(target.toString()), json.dumps(mode))
        self.view.page().runJavaScript(script, QWebEngineScript.ApplicationWorld,
                                       lambda result: self.receive(choice, result))

    def receive(self, choice, result):
        if choice is not self.request or not result or self.view.url() != video_url(choice):
            return
        if result == "resuming":
            self.message.emit("Moving LiveBarn playback to this window…")
            return
        if result == "busy":
            return
        url = QUrl(result)
        if url.scheme() != "https" or not url.host().endswith(".livebarn.com"):
            return
        self.stop()
        self.message.emit("Preview ready")
        self.ready.emit(url)


# A successful preview does not grant download access. Check again on every block.
DOWNLOAD_MENU = """
(() => {
    if (location.origin + location.pathname !== %s) return "other";
    const buttons = [...document.querySelectorAll("button")].filter(b => b.offsetWidth);
    const camera = buttons.find(b => b.innerText.trim() === %s);
    if (!camera?.disabled || buttons.filter(b => ["AUTO","PANO"].includes(b.innerText.trim()) && b.disabled).length !== 1)
        return "camera";
    const option = [...document.querySelectorAll("span,button,a,[role=menuitem]")].find(e =>
        e.offsetWidth && e.innerText.trim() === "Download 30 minute clip");
    if (!option) {
        const menu = buttons.find(b => b.innerText.trim() === "Download" && !b.disabled);
        if (menu && %s) menu.click();
        return "waiting";
    }
    const control = option.closest("button,a,[role=menuitem],[role=button]") || option.parentElement;
    if (/premium only/i.test(control.innerText + " " + option.parentElement.innerText)) return "premium";
    if (control.matches(':disabled,[aria-disabled=true]') || !control.offsetWidth) return "unavailable";
    if (control.innerText.trim() !== "Download 30 minute clip") return "unavailable";
    if (%s) {
        option.click();
        return "requested";
    }
    return "available";
})()
"""


def download_menu(view, choice, callback, *, submit=False, active=None, attempt=0):
    if active is not None and not active():
        return
    target = video_url(choice)
    if view.url() != target:
        callback("other")
        return
    camera = {"Auto": "AUTO", "Panoramic": "PANO"}[choice["camera"]]
    script = DOWNLOAD_MENU % (json.dumps(target.toString()), json.dumps(camera),
                              json.dumps(attempt == 0), json.dumps(submit))

    def checked(status):
        if view.url() != target:
            callback("other")
        elif status == "waiting" and attempt < 10:
            QTimer.singleShot(200, view, lambda: download_menu(
                view, choice, callback, submit=submit, active=active, attempt=attempt + 1))
        else:
            callback(status)

    view.page().runJavaScript(script, QWebEngineScript.ApplicationWorld, checked)
