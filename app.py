import sys
from pathlib import Path

from PySide6.QtCore import QUrl
from PySide6.QtGui import QGuiApplication
from PySide6.QtQml import QQmlApplicationEngine


def main():
    app = QGuiApplication(sys.argv)
    app.setApplicationName("Rinkcut")
    engine = QQmlApplicationEngine()
    if len(sys.argv) > 1:
        engine.setInitialProperties({"initialFile": QUrl.fromLocalFile(str(Path(sys.argv[1]).resolve()))})
    engine.load(Path(__file__).with_name("Main.qml"))
    if not engine.rootObjects():
        return 1
    return app.exec()


if __name__ == "__main__":
    sys.exit(main())
