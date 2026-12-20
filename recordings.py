from datetime import datetime, timedelta
from pathlib import Path

from PySide6.QtCore import QUrl

BLOCK_MS = 1_800_000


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
