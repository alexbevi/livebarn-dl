"""Open and cut a local clip in a packaged app without signing in."""
import subprocess
from pathlib import Path
from tempfile import TemporaryDirectory

from PySide6.QtCore import QSettings, QTimer, QUrl
from PySide6.QtMultimedia import QMediaPlayer
from PySide6.QtQml import QQmlApplicationEngine

from export import Export, media_tool
from venues import Venues


def check_build(app):
    with TemporaryDirectory() as directory:
        QSettings.setDefaultFormat(QSettings.IniFormat)
        QSettings.setPath(QSettings.IniFormat, QSettings.UserScope, directory)
        source = Path(directory) / "input.mp4"
        output = Path(directory) / "clip.mp4"
        subprocess.run([
            media_tool("ffmpeg"), "-v", "error", "-nostdin", "-f", "lavfi",
            "-i", "color=c=red:s=160x90:r=10:d=4", "-c:v", "libx264", str(source),
        ], check=True, stdin=subprocess.DEVNULL)

        engine = QQmlApplicationEngine()
        exporter = Export(engine)
        engine.setInitialProperties({
            "exporter": exporter,
            "venues": Venues(engine),
            "initialFile": QUrl.fromLocalFile(str(source)),
        })
        engine.load(Path(__file__).with_name("Main.qml"))
        if not engine.rootObjects():
            return 1
        window = engine.rootObjects()[0]
        player = window.findChild(QMediaPlayer, "player")
        timer = QTimer(engine)

        def mark_clip():
            if player.error() != QMediaPlayer.Error.NoError:
                app.exit(1)
            elif player.isSeekable() and player.videoSink().videoFrame().isValid():
                timer.stop()
                player.pause()
                window.setProperty("startMs", 0)
                window.setProperty("endMs", 2000)
                window.saveSelection(QUrl.fromLocalFile(str(output)))

        def exported(url, message):
            app.exit(0 if not message and url.isLocalFile() and output.is_file() else 1)

        exporter.finished.connect(exported)
        timer.timeout.connect(mark_clip)
        timer.start(100)
        QTimer.singleShot(45000, lambda: app.exit(1))
        return app.exec()
