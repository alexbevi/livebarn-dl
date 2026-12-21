"""Build a local desktop bundle for the current OS."""
import subprocess
import sys
from pathlib import Path
from tempfile import TemporaryDirectory

from PyInstaller.__main__ import run


def mac_icon():
    source = Path(__file__).resolve().parent / "assets" / "logo.png"
    dest = Path("build/livebarn-dl.icns").resolve()
    dest.parent.mkdir(exist_ok=True)
    with TemporaryDirectory() as folder:
        iconset = Path(folder) / "livebarn-dl.iconset"
        iconset.mkdir()
        for size in (16, 32, 128, 256, 512):
            for scale in (1, 2):
                pixels = size * scale
                suffix = "@2x" if scale == 2 else ""
                image = iconset / f"icon_{size}x{size}{suffix}.png"
                subprocess.run(
                    ["sips", "-z", str(pixels), str(pixels), str(source), "--out", str(image)],
                    check=True, stdout=subprocess.DEVNULL,
                )
        subprocess.run(["iconutil", "-c", "icns", "-o", str(dest), str(iconset)], check=True)
    return dest

if __name__ == "__main__":
    icon_args = ["--icon", str(mac_icon())] if sys.platform == "darwin" else []
    run([
        *icon_args,
        "--name", "livebarn-dl", "--windowed", "--onedir",
        # Keep the bundle identifier so macOS recognizes the renamed app.
        "--specpath", "build", "--osx-bundle-identifier", "org.rinkcut.desktop",
        "--hidden-import", "PySide6.QtMultimedia",
        "--hidden-import", "PySide6.QtQuick",
        "--add-data", "../Main.qml:.",
        "--add-data", "../SavedClip.qml:.",
        "--add-data", "../VenuePicker.qml:.",
        "--add-data", "../RecordingDate.qml:.",
        "--add-data", "../RinkButton.qml:.",
        "--add-data", "../assets/logo.png:assets",
        "app.py",
    ])
