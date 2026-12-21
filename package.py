"""Build a local desktop bundle for the current OS."""
from PyInstaller.__main__ import run

if __name__ == "__main__":
    run([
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
        "app.py",
    ])
