import QtQuick
import QtQuick.Controls.Basic
import QtQuick.Layouts
import QtMultimedia

Popup {
    id: clip
    objectName: "clip"
    anchors.centerIn: parent
    width: parent.width - 40
    height: parent.height - 40
    modal: true
    background: Rectangle { color: "#1b2530"; radius: 8 }
    required property var clock
    function review(file) {
        player.source = file
        open()
        player.play()
    }
    onClosed: { player.stop(); player.source = "" }
    Shortcut { enabled: clip.opened && player.seekable; sequence: "Left"; onActivated: player.position = Math.max(0, player.position - 10000) }
    Shortcut { enabled: clip.opened && player.seekable; sequence: "Right"; onActivated: player.position = Math.min(player.duration, player.position + 10000) }
    MediaPlayer {
        id: player
        objectName: "savedPlayer"
        videoOutput: video
        audioOutput: AudioOutput {}
    }
    ColumnLayout {
        anchors.fill: parent
        Label {
            text: player.errorString || decodeURIComponent(player.source.toString().split("/").pop())
            elide: Text.ElideMiddle
            Layout.fillWidth: true
        }
        VideoOutput { id: video; Layout.fillWidth: true; Layout.fillHeight: true }
        RowLayout {
            RinkButton { glyph: player.playing ? "pause" : "play"; text: player.playing ? "Pause" : "Play"; onClicked: player.playing ? player.pause() : player.play() }
            Label { text: clip.clock(player.position) + " / " + clip.clock(player.duration) }
            Slider {
                Layout.fillWidth: true
                to: Math.max(1, player.duration)
                value: player.position
                onMoved: player.position = value
            }
            RinkButton {
                glyph: "folder"; text: "Open folder"
                onClicked: Qt.openUrlExternally(player.source.toString().replace(/[^/]+$/, ""))
            }
            RinkButton { glyph: "back"; text: "Back to selection"; onClicked: clip.close() }
        }
    }
}
