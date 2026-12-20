import QtQuick
import QtQuick.Controls.Basic
import QtQuick.Layouts
import QtQuick.Dialogs
import QtMultimedia

ApplicationWindow {
    id: root
    visible: true
    width: 1000
    height: 720
    minimumWidth: 760
    minimumHeight: 560
    title: "Rinkcut"
    color: "#12171e"
    palette.windowText: "#eff4fc"
    palette.text: "#eff4fc"
    palette.buttonText: "#eff4fc"
    palette.button: "#273442"
    palette.highlight: "#72ebc4"
    palette.highlightedText: "#112c24"
    font.pixelSize: 14
    property url initialFile
    function clock(ms) {
        const s = Math.floor(ms / 1000)
        return [Math.floor(s / 3600), Math.floor(s / 60) % 60, s % 60]
            .map(x => String(x).padStart(2, "0")).join(":")
    }
    function toggle() { player.playing ? player.pause() : player.play() }
    Shortcut { sequence: "Space"; onActivated: root.toggle() }
    FileDialog {
        id: openFile
        onAccepted: { player.source = selectedFile; player.play() }
    }
    MediaPlayer {
        id: player
        objectName: "player"
        source: root.initialFile
        audioOutput: AudioOutput {}
        videoOutput: video
        autoPlay: true
    }
    ColumnLayout {
        anchors.fill: parent
        anchors.margins: 20
        spacing: 14
        RowLayout {
            Label { text: "◩  Rinkcut"; font.bold: true; font.pixelSize: 20; color: "#72ebc4" }
            Item { Layout.fillWidth: true }
            Button { text: "Open recording…"; onClicked: openFile.open() }
        }
        Rectangle {
            Layout.fillWidth: true
            Layout.fillHeight: true
            color: "#080c11"
            radius: 8
            VideoOutput { id: video; anchors.fill: parent }
            Label {
                anchors.centerIn: parent
                visible: !player.source.toString() || player.error !== MediaPlayer.NoError
                text: player.errorString || "Open a recording to begin"
            }
        }
        RowLayout {
            Button { text: player.playing ? "Pause" : "Play"; onClicked: root.toggle() }
            Label { text: root.clock(player.position) }
            Slider {
                Layout.fillWidth: true
                to: Math.max(1, player.duration)
                value: player.position
                onMoved: player.position = value
            }
            Label { text: root.clock(player.duration) }
        }
    }
}
