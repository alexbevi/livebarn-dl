"""Observe the selected VOD in the signed-in LiveBarn player."""
import json

from hls import trusted
from recordings import pieces_in_slot

from PySide6.QtCore import QElapsedTimer, QObject, QTimer, QUrl, Signal
from PySide6.QtWebEngineCore import QWebEngineScript


def video_url(choice):
    path = f"/en/video/{choice['surfaceId']}/{choice['date']}/{choice['time']}"
    return QUrl("https://watch.livebarn.com" + path)


OBSERVE_MEDIA = """
(() => {
    if (location.origin !== "https://watch.livebarn.com"
            || !location.pathname.startsWith("/en/video/")) return;
    const surface = location.pathname.split("/")[3];
    window.livebarnDlMedia = [];
    function matches(url) {
        const target = new URL(url, location.href);
        return target.protocol === "https:" && target.hostname.endsWith(".livebarn.com")
            && target.pathname.includes("/surface/streaming/vod/surfaceid/" + surface + "/");
    }
    function record(data) {
        if (Array.isArray(data?.medias))
            window.livebarnDlMedia = data.medias.map(({beginDate, duration, feedModeId, url}) =>
                ({beginDate, duration, feedModeId, url}));
    }
    const open = XMLHttpRequest.prototype.open;
    XMLHttpRequest.prototype.open = function(method, url, ...args) {
        if (matches(url)) this.addEventListener("load", () => {
            try {
                if (this.status === 200)
                    record(this.responseType === "json" ? this.response : JSON.parse(this.responseText));
            } catch {}
        });
        return open.call(this, method, url, ...args);
    };
    const fetch = window.fetch;
    window.fetch = async function(input, ...args) {
        const response = await fetch.call(this, input, ...args);
        if (response.ok && matches(response.url))
            response.clone().json().then(record).catch(() => {});
        return response;
    };
})()
"""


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
        if (buttons.length === 1 && !window.livebarnDlResumed) {
            window.livebarnDlResumed = true;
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
        if (window.livebarnDlCamera !== camera) {
            window.livebarnDlCamera = camera;
            window.livebarnDlStart = performance.now();
            requested.click();
        }
        return "";
    }
    const latest = playlists.at(-1);
    if (latest.startTime < (window.livebarnDlStart || 0)) return "";
    return JSON.stringify({url: latest.name, media: window.livebarnDlMedia || []});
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
        self.pieces = []
        observer = QWebEngineScript()
        observer.setInjectionPoint(QWebEngineScript.DocumentCreation)
        observer.setWorldId(QWebEngineScript.MainWorld)
        observer.setSourceCode(OBSERVE_MEDIA)
        view.page().scripts().insert(observer)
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
        self.view.page().runJavaScript(script, QWebEngineScript.MainWorld,
                                       lambda result: self.receive(choice, result))

    def receive(self, choice, result):
        if choice is not self.request or not result or self.view.url() != video_url(choice):
            return
        if result == "resuming":
            self.message.emit("Moving LiveBarn playback to this window…")
            return
        if result == "busy":
            return
        try:
            result = json.loads(result)
            url = QUrl(result["url"])
            pieces = pieces_in_slot(choice, result["media"])
        except (ValueError, TypeError, KeyError):
            return
        if not trusted(url.toString()):
            return
        self.pieces = [piece for piece in pieces if trusted(piece["url"])]
        if not self.pieces:
            return
        self.stop()
        self.message.emit("Preview ready")
        self.ready.emit(url)
