import json

from PySide6.QtCore import QDateTime, QObject, QSettings, QTimeZone, QUrl, Signal, Slot
from PySide6.QtNetwork import QNetworkAccessManager, QNetworkReply, QNetworkRequest

from recordings import venue_instant

# The public directory used by https://www.livebarn.com/venue-search.
DIRECTORY = "https://watchapi.livebarn.com/api/v2.0.0/staticdata/venues"


def directory(data):
    rows = []
    for venue in data:
        region = venue["province"]
        area = region["country"]["name"] if region["name"] == "--" else region["name"]
        location = f"{venue['city']}, {area}"
        surfaces = []
        for surface in sorted(venue["surfaces"], key=lambda item: item["orderIndex"]):
            feeds = {mode["name"] for mode in surface["feedModes"]}
            if "VOD" in feeds:
                surfaces.append(dict(name=surface["name"], id=surface["id"],
                                     auto="Auto Tracking" in feeds, panoramic="Panoramic" in feeds))
        if surfaces:
            rows.append(dict(id=venue["id"], name=venue["name"], location=location,
                             zone=venue["zoneIds"]["name"], surfaces=surfaces))
    return sorted(rows, key=lambda row: row["name"].casefold())


class Venues(QObject):
    loaded = Signal(str)

    def __init__(self, parent):
        super().__init__(parent)
        self.network = QNetworkAccessManager(self)
        self.network.finished.connect(self.receive)
        self.rows = []
        self.settings = QSettings("Rinkcut", "Rinkcut")
        self.recent = self.settings.value("recentVenues", [], type=list)
        self.loading = False

    @Slot()
    def load(self):
        if self.rows:
            self.loaded.emit("")
        elif not self.loading:
            self.loading = True
            request = QNetworkRequest(QUrl(DIRECTORY))
            request.setTransferTimeout(20000)
            self.network.get(request)

    def receive(self, reply):
        self.loading = False
        reply.deleteLater()
        if reply.error() != QNetworkReply.NoError:
            self.loaded.emit(reply.errorString())
            return
        try:
            self.rows = directory(json.loads(bytes(reply.readAll())))
        except (ValueError, KeyError, TypeError, AttributeError):
            self.loaded.emit("Could not read LiveBarn’s venue directory.")
            return
        self.loaded.emit("")

    def remember(self, recording):
        entry = {key: recording[key] for key in ("venueId", "surfaceId", "camera")}
        others = [item for item in self.recent if item["venueId"] != entry["venueId"]]
        self.recent = [entry, *others[:4]]
        self.settings.setValue("recentVenues", self.recent)

    @Slot(str, str, str, result=bool)
    def validTime(self, date, time, zone):
        return venue_instant(date, time, zone) is not None

    @Slot(str, result="QStringList")
    def dates(self, zone):
        timezone = QTimeZone(zone.encode())
        if not timezone.isValid():
            return []
        today = QDateTime.currentDateTimeUtc().toTimeZone(timezone).date()
        return [today.addDays(-day).toString("yyyy-MM-dd") for day in range(30)]

    @Slot(str, result="QVariantList")
    def search(self, text):
        words = text.casefold().split()
        results = []
        recent = {entry["venueId"]: entry for entry in self.recent}
        if not words:
            for venue_id, entry in recent.items():
                row = next((row for row in self.rows if row["id"] == venue_id), None)
                if row:
                    results.append(dict(row, recent=entry))
        for row in self.rows:
            if not words and row["id"] in recent:
                continue
            key = (row["name"] + " " + row["location"]).casefold()
            if all(word in key for word in words):
                results.append(row)
                if len(results) == 60:
                    break
        return results
