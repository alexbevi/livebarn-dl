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
    property var blocks: []
    property int block: 0
    property string camera: "Auto"
    readonly property bool grouped: blocks.length > 0
    function openLocal(file) {
        blocks = []
        player.source = file
        player.play()
    }
    function openBlock(index) {
        block = index
        player.source = blocks[index][camera] || ""
        if (player.source.toString()) player.play()
    }
    Component.onCompleted: if (grouped) openBlock(0)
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
        onAccepted: root.openLocal(selectedFile)
    }
    onClosing: close => {
        if (busy) close.accepted = false
    }
    property real progress: 0
    property bool busy: false
    property url saved
    FileDialog {
        id: saveFile
        fileMode: FileDialog.SaveFile
        defaultSuffix: "mp4"
        nameFilters: ["MP4 (*.mp4)"]
        options: FileDialog.DontConfirmOverwrite
        onAccepted: {
            root.progress = 0
            root.busy = true
            root.saved = ""
            result.text = ""
            exporter.save(player.source, selectedFile, root.startMs, root.stopMs, precise.checked)
        }
    }
    Connections {
        target: exporter
        function onProgress(value) { root.progress = value }
        function onFinished(file, message) {
            root.busy = false
            root.saved = file
            result.text = message || "Saved"
        }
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
        RowLayout {
            visible: root.grouped
            Label { text: root.grouped ? root.blocks[root.block].date : "" }
            Repeater {
                model: ["Auto", "Panoramic"]
                Button {
                    required property string modelData
                    text: modelData
                    highlighted: root.camera === modelData
                    onClicked: { root.camera = modelData; root.openBlock(root.block) }
                }
            }
            ListView {
                Layout.fillWidth: true
                Layout.preferredHeight: 42
                orientation: ListView.Horizontal
                clip: true
                spacing: 6
                model: root.blocks
                currentIndex: root.block
                delegate: Button {
                    required property var modelData
                    required property int index
                    width: 108
                    height: 40
                    text: modelData.time + (modelData[root.camera] ? "" : " · gap")
                    highlighted: index === root.block
                    onClicked: root.openBlock(index)
                }
            }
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
                text: player.errorString || (root.grouped ? root.camera + " unavailable for this block" : "Open a recording to begin")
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
        RowLayout {
            CheckBox { id: precise; text: "Precise cuts"; enabled: !root.busy }
            Label { text: precise.checked ? "Re-encode" : "Fast copy · cuts may shift"; color: "#aab7c7" }
            Item { Layout.fillWidth: true }
            Label { id: result; Layout.fillWidth: true; wrapMode: Text.Wrap }
            Button {
                visible: root.saved.toString() !== ""
                text: "Play MP4"
                onClicked: root.openLocal(root.saved)
            }
            Button {
                visible: root.busy
                text: "Cancel " + Math.floor(root.progress * 100) + "%"
                onClicked: exporter.cancel()
            }
            Button {
                visible: !root.busy
                text: "Export MP4"
                enabled: !root.busy && player.duration > 0
                highlighted: true
                onClicked: saveFile.open()
            }
        }
    }
}
