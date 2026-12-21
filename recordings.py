from datetime import datetime, timedelta
from pathlib import Path

from PySide6.QtCore import QDate, QDateTime, QTime, QTimeZone, QUrl

BLOCK_MS = 1_800_000


def venue_instant(date, time, zone):
    # LiveBarn identifies a block by local clock time without a UTC offset.
    local = QDateTime(QDate.fromString(date, "yyyy-MM-dd"), QTime.fromString(time, "HH:mm"),
                      QTimeZone(zone.encode()), QDateTime.TransitionResolution.Reject)
    return local.toSecsSinceEpoch() if local.isValid() else None


def venue_blocks(choice, count=4):
    """Candidate slots only. LiveBarn determines whether a recording exists."""
    first = datetime.fromisoformat(f"{choice['date']}T{choice['time']}")
    zone = choice["zone"]
    slots = []
    for i in range(count):
        local = first + timedelta(minutes=i * 30)
        date, time = local.strftime("%Y-%m-%d"), local.strftime("%H:%M")
        slots.append(dict(date=date, time=time, zone=zone, instant=venue_instant(date, time, zone)))
    return slots


def pieces_in_slot(choice, rows):
    """Return the same-camera media touching this half-hour, in time order."""
    instant = venue_instant(choice["date"], choice["time"], choice["zone"])
    feed = {"Auto": 5, "Panoramic": 4}[choice["camera"]]
    pieces = {}
    if instant is None:
        return []
    for row in rows:
        if not isinstance(row, dict) or row.get("feedModeId") != feed:
            continue
        try:
            date = datetime.fromisoformat(row["beginDate"].split("[", 1)[0])
            duration = int(row["duration"])
            url = row["url"]
            if date.tzinfo is None or not isinstance(url, str):
                continue
        except (KeyError, ValueError, TypeError, AttributeError):
            continue
        start = round(date.timestamp() * 1000) - instant * 1000
        if start < BLOCK_MS and duration > 0 and start + duration > 0:
            pieces[start] = dict(start=start, duration=duration, url=url)
    return [pieces[key] for key in sorted(pieces)]


def recordings(folder: Path):
    """One folder per rink and surface. Retain empty slots between source files."""
    slots = {}
    for path in folder.glob("*.mp4"):
        stamp, _, mode = path.stem.rpartition("_")
        if mode not in ("Auto", "Panoramic"):
            continue
        try:
            start = datetime.strptime(stamp, "%Y-%m-%d_%H-%M")
        except ValueError:
            continue
        if start.minute in (0, 30):
            slots.setdefault(start, {})[mode] = QUrl.fromLocalFile(str(path.resolve()))
    if not slots:
        return []
    result = []
    start = min(slots)
    last = max(slots)
    while start <= last:
        result.append(dict(time=start.strftime("%H:%M"), date=start.strftime("%Y-%m-%d"),
                           **slots.get(start, {})))
        start += timedelta(minutes=30)
    return result


def selection(blocks, camera, start, stop):
    if camera not in ("Auto", "Panoramic") or not 0 <= start < stop <= len(blocks) * BLOCK_MS:
        raise ValueError("Invalid recording selection.")
    paths = []
    for block in blocks[start // BLOCK_MS:(stop - 1) // BLOCK_MS + 1]:
        if camera not in block:
            raise ValueError(f"{camera} missing at {block['time']}")
        paths.append(Path(block[camera].toLocalFile()))
    return paths, start % BLOCK_MS
