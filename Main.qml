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
    signal browseRequested()
    property url initialFile
    property int startMs: 0
    property int endMs: -1
    readonly property int stopMs: endMs < 0 ? player.duration : endMs
    property bool preview: false
    function markStart() {
        if (player.position < stopMs) startMs = player.position
    }
    function markEnd() {
        if (player.position > startMs) endMs = player.position
    }
    function playRange() {
        player.position = startMs
        preview = true
        player.play()
    }
    Shortcut { sequence: "I"; onActivated: root.markStart() }
    Shortcut { sequence: "O"; onActivated: root.markEnd() }
    function clock(ms) {
        const s = Math.floor(ms / 1000)
        return [Math.floor(s / 3600), Math.floor(s / 60) % 60, s % 60]
            .map(x => String(x).padStart(2, "0")).join(":")
    }
    function toggle() { preview = false; player.playing ? player.pause() : player.play() }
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
        onSourceChanged: { root.preview = false; root.startMs = 0; root.endMs = -1 }
        onPositionChanged: {
            if (root.preview && player.position >= root.stopMs) {
                root.preview = false
                pause()
            }
        }
    }
    ColumnLayout {
        anchors.fill: parent
        anchors.margins: 20
        spacing: 14
        RowLayout {
            Label { text: "◩  Rinkcut"; font.bold: true; font.pixelSize: 20; color: "#72ebc4" }
            Item { Layout.fillWidth: true }
            Button { text: "LiveBarn…"; onClicked: root.browseRequested() }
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
                onMoved: { root.preview = false; player.position = value }
            }
            Label { text: root.clock(player.duration) }
        }
        RowLayout {
            enabled: player.seekable && player.duration > 0
            Button { text: "Set start   I"; onClicked: root.markStart() }
            Label { text: root.clock(root.startMs) }
            Item { Layout.preferredWidth: 20 }
            Button { text: "Set end   O"; onClicked: root.markEnd() }
            Label { text: root.clock(root.stopMs) }
            Item { Layout.fillWidth: true }
            Label { text: root.clock(root.stopMs - root.startMs); color: "#72ebc4" }
            Button { text: "Play selection"; onClicked: root.playRange() }
        }
    }
}
