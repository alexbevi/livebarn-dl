pragma ComponentBehavior: Bound
import QtQuick
import QtQuick.Controls.Basic
import QtQuick.Layouts
import QtQuick.Dialogs
import QtMultimedia

ApplicationWindow {
    id: root
    required property var exporter
    required property var venues
    VenuePicker {
        id: picker
        objectName: "venuePicker"
        directory: root.venues
        onChosen: recording => root.recordingRequested(recording)
    }
    signal recordingRequested(var recording)
    visible: true
    width: 1000
    height: 720
    minimumWidth: 760
    minimumHeight: 560
    title: "livebarn-dl"
    color: "#0b1620"
    palette.windowText: "#eff4fc"
    palette.text: "#eff4fc"
    palette.buttonText: "#eff4fc"
    palette.button: "#273442"
    palette.highlight: "#59e3d0"
    palette.highlightedText: "#112c24"
    font.pixelSize: 14
    SavedClip { id: clip; clock: root.clock }
    property var online: null
    signal extendRequested()
    signal blockRequested(int index, string camera)
    property string previewStatus: ""
    property string loadedCamera: ""
    property var pieceRanges: ({})
    property var currentPieces: []
    property int pieceIndex: -1
    property bool resumeAfterSeek: true
    readonly property bool pieceTimeline: currentPieces.length > 0
    readonly property int pieceOffset: pieceIndex < 0 ? 0 : currentPieces[pieceIndex].start
    readonly property int blockPosition: Math.max(0, Math.min(blockMs, pieceOffset + player.position))
    signal releaseStream()
    signal exportRecording(string camera, url target, int start, int stop)
    signal cancelJob()
    signal retryBlock()
    property bool canRetry: false
    property string jobStatus: ""
    property string exportError: ""
    property bool previewReloadRequired: false
    function requireSignIn() {
        if (!online) return
        preview = false
        if (loadedCamera) pendingSeek = player.position
        loadedCamera = ""
        previewReloadRequired = false
        player.stop()
        player.source = ""
        previewStatus = "Sign in to LiveBarn to resume this recording."
    }
    function leavePreview() {
        if (online) releaseStream()
        online = null
        loadedCamera = ""
        previewStatus = ""
        pieceRanges = ({})
        pieceIndex = -1
        currentPieces = []
    }
    function startPreview(choice, slots) {
        preview = false
        saved = ""
        result.text = ""
        pieceRanges = ({})
        pieceIndex = -1
        currentPieces = []
        player.stop()
        loadedCamera = ""
        block = 0
        startMs = -1
        endMs = -1
        online = choice
        camera = choice.camera
        blocks = slots
        openBlock(0)
    }
    function changeRecording(sheet, date) {
        const views = picker.views(sheet)
        if (busy || !views.length) return
        const time = blocks[block].time
        if (!venues.validTime(date, time, online.zone)) {
            result.text = "Clock change · choose another date or time"
            return
        }
        recordingRequested(Object.assign({}, online, {
            surface: sheet.name, surfaceId: sheet.id, date, time, cameras: views,
            camera: views.includes(camera) ? camera : views[0]
        }))
    }
    function openPreviewPieces(pieces) {
        if (!online || !pieces.length) return
        currentPieces = pieces
        pieceRanges = Object.assign({}, pieceRanges, {
            [camera + block]: pieces.map(p => ({start: p.start, duration: p.duration}))
        })
        loadedCamera = camera
        previewStatus = ""
        const seek = Math.max(0, pendingSeek)
        seekPiece(seek, resumeAfterSeek)
    }

    function seekPiece(time, resume) {
        // A seek in a gap lands on the next recorded frame when there is one.
        let index = currentPieces.findIndex(p => time < p.start + p.duration)
        if (index < 0) index = currentPieces.length - 1
        const piece = currentPieces[index]
        const position = Math.max(0, Math.min(piece.duration, time - piece.start))
        resumeAfterSeek = resume
        if (index === pieceIndex && player.seekable && player.error === MediaPlayer.NoError) {
            player.position = Math.min(position, player.duration)
            if (resume) player.play()
            return
        }
        pieceIndex = index
        pendingSeek = position
        player.source = piece.url
        if (resume) player.play()
        else player.pause()
    }

    property url downloaded
    function offerDownload(file) {
        downloaded = file
        requestActivate()
    }
    signal browseRequested()
    property url initialFile
    property var blocks: []
    property int block: 0
    property string camera: "Auto"
    readonly property bool grouped: blocks.length > 0
    readonly property int blockMs: 1800000
    readonly property int offset: grouped ? block * blockMs + pieceOffset : 0
    readonly property int positionMs: pieceTimeline ? block * blockMs + blockPosition : offset + player.position
    readonly property int totalMs: grouped ? blocks.length * blockMs : player.duration
    readonly property int first: Math.floor(startMs / blockMs)
    readonly property int last: endMs < 0 ? -1 : Math.ceil(endMs / blockMs) - 1
    readonly property var recordingGaps: {
        let gaps = []
        for (let i = 0; i < blocks.length; i++) {
            const ranges = pieceRanges[camera + i]
            if (!ranges || ranges.length < 2) continue
            let previousEnd = ranges[0].start + ranges[0].duration
            for (let j = 1; j < ranges.length; j++) {
                const from = Math.max(0, previousEnd)
                const to = Math.min(blockMs, ranges[j].start)
                if (to > from)
                    gaps.push({start: i * blockMs + from, duration: to - from})
                previousEnd = Math.max(previousEnd, ranges[j].start + ranges[j].duration)
            }
        }
        return gaps
    }
    function issue(index) {
        if (!blocks[index]) return ""
        if (online && blocks[index].instant == null) return "Clock change"
        return !online && !blocks[index][camera] ? camera + " missing" : ""
    }
    readonly property string gap: {
        if (first >= 0 && last < blocks.length) {
            for (let i = first; i <= last; i++) {
                const problem = issue(i)
                if (problem)
                    return problem + " · " + blocks[i].date + " " + blocks[i].time + "–" + stamp((i + 1) * blockMs).slice(0, 5)
            }
        }
        return ""
    }
    readonly property int selectedDuration: {
        if (!marked) return 0
        if (!grouped) return endMs - startMs
        let length = 0
        for (let i = first; i <= last; i++) {
            const base = i * blockMs
            const start = Math.max(0, startMs - base)
            const stop = Math.min(blockMs, endMs - base)
            const ranges = pieceRanges[camera + i] ?? [{start: 0, duration: blockMs}]
            let cursor = start
            for (const piece of ranges) {
                const begin = Math.max(cursor, piece.start)
                const end = Math.min(stop, piece.start + piece.duration)
                if (end > begin) {
                    length += end - begin
                    cursor = end
                }
            }
        }
        return length
    }
    property int pendingSeek: -1
    function stamp(ms) {
        if (!grouped) return clock(ms)
        const start = blocks[0].time.split(":")
        return clock((ms + start[0]*3600000 + start[1]*60000) % 86400000)
    }
    function openLocal(file) {
        result.text = ""
        saved = ""
        preview = false
        pendingSeek = -1
        leavePreview()
        startMs = -1
        endMs = -1
        blocks = []
        player.source = file
        player.play()
    }
    function openBlock(index, seek = 0, continueRange = false) {
        if (online && blocks[index].instant == null) return
        preview = false
        if (online && block === index && loadedCamera === camera && player.seekable
                && !previewReloadRequired && player.error === MediaPlayer.NoError) {
            preview = continueRange
            if (pieceTimeline) seekPiece(seek, true)
            else {
                player.position = Math.min(seek, player.duration)
                player.play()
            }
            return
        }
        pendingSeek = -1
        player.stop()
        block = index
        if (online) {
            loadedCamera = ""
            resumeAfterSeek = true
            pieceIndex = -1
            currentPieces = []
            previewReloadRequired = false
            player.source = ""
            pendingSeek = seek
            preview = continueRange
            previewStatus = "Connecting to LiveBarn…"
            blockRequested(index, camera)
            return
        }
        const next = blocks[index][camera] || ""
        if (player.source.toString() === next.toString()) {
            pendingSeek = -1
            player.position = seek
        } else {
            pendingSeek = seek
            player.source = next
        }
        preview = continueRange
        if (player.source.toString()) player.play()
    }
    Component.onCompleted: if (grouped) openBlock(0)
    property int startMs: -1
    property int endMs: -1
    readonly property bool marked: startMs >= 0 && endMs > startMs && endMs <= totalMs
    readonly property bool canPreview: marked && !gap && !busy
    property bool preview: false
    readonly property bool canMark: player.seekable && player.duration > 0 && !busy
    function markStart() {
        if (canMark && positionMs < (endMs < 0 ? totalMs : endMs)) startMs = positionMs
    }
    function markEnd() {
        if (canMark && positionMs > Math.max(0, startMs) && positionMs <= totalMs) endMs = positionMs
    }
    function playRange(fromMs = startMs) {
        if (!canPreview) return
        if (grouped) {
            openBlock(Math.floor(fromMs / blockMs), fromMs % blockMs, true)
            return
        }
        player.position = fromMs
        preview = true
        player.play()
    }
    readonly property bool playbackKeys: !exportError && !busy && !picker.visible && !clip.visible
                                         && !previewDate.calendarOpen && !rink.popup.visible
    Shortcut { enabled: root.playbackKeys && player.seekable; sequence: "I"; onActivated: root.markStart() }
    Shortcut { enabled: root.playbackKeys && player.seekable; sequence: "O"; onActivated: root.markEnd() }
    Shortcut {
        enabled: root.canPreview && root.playbackKeys
        sequence: "Shift+O"
        onActivated: root.playRange(Math.max(root.startMs, root.endMs - 5000))
    }
    function clock(ms) {
        const s = Math.floor(ms / 1000)
        return [Math.floor(s / 3600), Math.floor(s / 60) % 60, s % 60]
            .map(x => String(x).padStart(2, "0")).join(":")
    }
    function skip(ms) {
        preview = false
        if (pieceTimeline)
            seekPiece(Math.max(0, Math.min(blockMs, blockPosition + ms)), player.playing)
        else
            player.position = Math.max(0, Math.min(player.duration, player.position + ms))
    }
    Shortcut { enabled: root.playbackKeys && player.seekable; sequence: "Left"; onActivated: root.skip(-10000) }
    Shortcut { enabled: root.playbackKeys && player.seekable; sequence: "Right"; onActivated: root.skip(10000) }
    Shortcut { enabled: root.playbackKeys; sequence: "Shift+Left"; onActivated: root.skip(-1000) }
    Shortcut { enabled: root.playbackKeys; sequence: "Shift+Right"; onActivated: root.skip(1000) }
    function toggle() { preview = false; player.playing ? player.pause() : player.play() }
    Shortcut { enabled: root.playbackKeys; sequence: "Space"; onActivated: root.toggle() }
    FileDialog {
        id: openFile
        onAccepted: root.openLocal(selectedFile)
    }
    onClosing: close => {
        if (busy) close.accepted = false
    }
    property real progress: 0
    property real downloadProgress: 0
    property real writeProgress: -1
    property real transferRate: -1
    function rateText() {
        if (transferRate >= 1000000) return (transferRate / 1000000).toFixed(1) + " MB/s"
        return Math.round(transferRate / 1000) + " KB/s"
    }
    property bool writing: false
    readonly property real overallProgress: online
        ? 0.90 * downloadProgress + 0.1 * Math.max(0, writeProgress)
        : writeProgress
    readonly property int overallPercent: Math.min(99, Math.floor(Math.max(0, overallProgress) * 100))
    property bool busy: false
    property url saved
    FileDialog {
        id: saveFile
        fileMode: FileDialog.SaveFile
        defaultSuffix: "mp4"
        nameFilters: ["MP4 (*.mp4)"]
        options: FileDialog.DontConfirmOverwrite
        onAccepted: root.saveSelection(selectedFile)
    }
    function suggestedFile() {
        const name = online ? [online.venue, online.surface] : ["livebarn-dl"]
        if (grouped) name.push(blocks[first].date)
        name.push(stamp(startMs))
        if (grouped) name.push(camera)
        return exporter.suggest(name.join(" - "))
    }
    function saveSelection(selectedFile) {
        if (!marked || gap || busy) return
        activity.clear()
        lastLoggedPercent = 0
        showExportDetails = false
        root.progress = -1
        downloadProgress = 0
        writeProgress = -1
        transferRate = -1
        writing = false
        root.exportError = ""
        jobStatus = "Preparing export…"
        logExport(jobStatus)
        root.busy = true
        root.saved = ""
        result.text = ""
        if (root.online) {
            player.pause()
            root.preview = false
            root.exportRecording(root.camera, selectedFile, root.startMs, root.endMs)
        } else if (root.grouped)
            root.exporter.saveBlocks(root.camera, selectedFile, root.startMs, root.endMs)
        else
            root.exporter.save(player.source, selectedFile, root.startMs, root.endMs)
    }
    function reviewSaved() {
        preview = false
        player.pause()
        clip.review(saved)
    }
    property bool showExportDetails: false
    property int lastLoggedPercent: 0
    ListModel { id: activity }
    function logExport(message) {
        const follow = !exportLog.visible || exportLog.atYEnd
        activity.append({time: Qt.formatTime(new Date(), "HH:mm:ss"), message})
        if (follow) Qt.callLater(exportLog.positionViewAtEnd)
    }
    function exportStage(message) {
        jobStatus = message
        progress = -1
        lastLoggedPercent = 0
        logExport(message)
    }
    Connections {
        target: root.exporter
        function onStatus(message) {
            root.writing = true
            root.exportStage(message)
        }
        function onProgress(value) {
            root.progress = value
            if (root.writing && value >= 0) root.writeProgress = value
            const percent = Math.round(value * 100)
            if (percent >= root.lastLoggedPercent + 10 || (percent === 100 && root.lastLoggedPercent < 100)) {
                root.lastLoggedPercent = percent
                const speed = root.transferRate >= 0 ? "   ·   " + root.rateText() : ""
                root.logExport(root.jobStatus + "   " + percent + "%" + speed)
            }
        }
        function onFinished(file, message) {
            root.logExport(message || "Saved MP4.")
            root.busy = false
            root.jobStatus = ""
            root.saved = file
            result.text = message || "Saved"
            if (file.toString()) root.reviewSaved()
            else if (!message.endsWith("Export cancelled.")) root.exportError = message
        }
    }
    MediaPlayer {
        id: player
        objectName: "player"
        source: root.initialFile
        audioOutput: AudioOutput {}
        videoOutput: video
        autoPlay: !root.online
        onMediaStatusChanged: {
            if (player.mediaStatus === MediaPlayer.LoadedMedia && root.pendingSeek >= 0) {
                const seek = root.pendingSeek
                root.pendingSeek = -1
                player.position = Math.min(seek, player.duration)
            }
            if (player.mediaStatus === MediaPlayer.EndOfMedia) {
                const next = root.currentPieces[root.pieceIndex + 1]
                if (root.pieceTimeline && next && next.start < root.blockMs
                        && (!root.preview || root.block * root.blockMs + next.start < root.endMs)) {
                    root.seekPiece(next.start, true)
                } else if (root.preview && root.grouped && root.block < root.last)
                    root.openBlock(root.block + 1, 0, true)
                else if (root.preview)
                    root.preview = false
            }
        }
        onPositionChanged: {
            if (root.pieceTimeline && root.blockPosition >= root.blockMs && root.preview && root.block < root.last) {
                root.openBlock(root.block + 1, 0, true)
            } else if (root.preview && root.positionMs >= root.endMs) {
                root.preview = false
                pause()
                if (player.position > root.endMs - root.offset) player.position = root.endMs - root.offset
            } else if (root.pieceTimeline && root.blockPosition >= root.blockMs && !root.preview) {
                pause()
            }
        }
    }
    Popup {
        objectName: "exportPopup"
        anchors.centerIn: parent
        width: Math.min(560, parent.width - 48)
        visible: root.busy || !!root.exportError
        modal: true
        focus: true
        closePolicy: Popup.NoAutoClose
        background: Rectangle { color: "#102635"; radius: 16; border.color: "#344353" }
        padding: 22
        ColumnLayout {
            width: parent.width
            spacing: 14
            RowLayout {
                Layout.fillWidth: true
                Label {
                    Layout.fillWidth: true
                    text: root.exportError ? "Export stopped" : root.canRetry ? "Export paused" : "Exporting MP4"
                    font.pixelSize: 22
                    font.bold: true
                    color: root.exportError || root.canRetry ? "#ffb780" : "#eff4fc"
                }
                Label {
                    visible: root.marked
                    text: root.clock(root.selectedDuration)
                    font.pixelSize: 13
                    color: "#aab7c7"
                }
            }
            Label {
                visible: root.marked
                text: root.stamp(root.startMs) + " – " + root.stamp(root.endMs)
                color: "#aab7c7"
                font.pixelSize: 13
            }
            Rectangle {
                visible: root.busy
                Layout.fillWidth: true
                implicitHeight: progressCard.implicitHeight + 28
                color: "#0b1620"
                radius: 10
                border.color: "#283646"
                ColumnLayout {
                    id: progressCard
                    anchors.fill: parent
                    anchors.margins: 14
                    spacing: 9
                    RowLayout {
                        Layout.fillWidth: true
                        Label {
                            Layout.fillWidth: true
                            text: "Overall progress"
                            font.bold: true
                        }
                        Label {
                            objectName: "overallPercent"
                            text: root.overallProgress < 0 ? "Preparing…" : root.overallPercent + "%"
                            color: "#59e3d0"
                            font.bold: true
                            font.pixelSize: 18
                        }
                    }
                    ProgressBar {
                        id: overallBar
                        Layout.fillWidth: true
                        value: Math.max(0, root.overallProgress)
                        Accessible.name: "Overall export progress"
                        background: Rectangle { implicitHeight: 7; radius: 4; color: "#244456" }
                        contentItem: Item {
                            Rectangle {
                                width: parent.width * overallBar.visualPosition
                                height: parent.height
                                radius: 4
                                color: "#59e3d0"
                            }
                        }
                    }
                    RowLayout {
                        Layout.fillWidth: true
                        Label {
                            Layout.fillWidth: true
                            wrapMode: Text.Wrap
                            text: root.jobStatus
                            color: root.canRetry ? "#ffb780" : "#c1cfdd"
                            font.pixelSize: 13
                        }
                        Label {
                            objectName: "stepPercent"
                            visible: root.progress >= 0 && !root.canRetry && !!root.online
                            text: (root.writing ? "Write " : "Block ") + Math.round(root.progress * 100) + "%"
                            color: "#c1cfdd"
                            font.pixelSize: 13
                        }
                        Label {
                            objectName: "transferSpeed"
                            visible: root.transferRate >= 0
                            text: root.rateText()
                            color: "#59e3d0"
                            font.pixelSize: 13
                            Accessible.name: "Approximate download rate"
                        }
                    }
                }
            }
            Label {
                visible: !!root.exportError
                Layout.fillWidth: true
                wrapMode: Text.Wrap
                text: root.exportError
                color: "#ffb780"
            }
            Label {
                visible: !!root.exportError
                text: "No MP4 was saved. Your selection is still marked."
                color: "#aab7c7"
                font.pixelSize: 13
            }
            Rectangle {
                visible: root.showExportDetails
                Layout.fillWidth: true
                Layout.preferredHeight: 180
                color: "#111821"
                radius: 8
                border.color: "#283646"
                ListView {
                    id: exportLog
                    objectName: "exportLog"
                    anchors.fill: parent
                    anchors.margins: 10
                    clip: true
                    spacing: 7
                    model: activity
                    onVisibleChanged: if (visible) Qt.callLater(positionViewAtEnd)
                    ScrollBar.vertical: ScrollBar {}
                    delegate: RowLayout {
                        required property string time
                        required property string message
                        width: exportLog.width - 12
                        Label { text: parent.time; color: "#aab7c7"; font.pixelSize: 12 }
                        Label {
                            text: parent.message
                            textFormat: Text.PlainText
                            Layout.fillWidth: true
                            wrapMode: Text.Wrap
                            font.pixelSize: 12
                        }
                    }
                }
            }
            RowLayout {
                Layout.fillWidth: true
                RinkButton {
                    objectName: "exportDetailsToggle"
                    flat: true
                    glyph: "list"
                    text: root.showExportDetails ? "Hide details" : "Show details"
                    onClicked: root.showExportDetails = !root.showExportDetails
                }
                Item { Layout.fillWidth: true }
                RinkButton { visible: root.canRetry; glyph: "external"; text: "Open LiveBarn"; onClicked: root.browseRequested() }
                RinkButton { visible: root.busy; glyph: "close"; text: "Cancel export"; onClicked: root.cancelJob() }
                RinkButton { visible: root.canRetry; highlighted: true; glyph: "retry"; text: "Retry block"; onClicked: root.retryBlock() }
                RinkButton {
                    visible: !!root.exportError
                    glyph: "back"; text: "Back to selection"
                    onClicked: root.exportError = ""
                }
            }
        }
    }
    ColumnLayout {
        anchors.fill: parent
        anchors.margins: 16
        spacing: 9
        RowLayout {
            RowLayout {
                spacing: 8
                Image {
                    objectName: "headerLogo"
                    source: "assets/logo.png"
                    Layout.preferredWidth: 28
                    Layout.preferredHeight: 28
                    sourceSize.width: 72
                    sourceSize.height: 72
                    fillMode: Image.PreserveAspectFit
                }
                Label { text: "livebarn-dl"; font.bold: true; font.pixelSize: 17; color: "#edf8ff" }
            }
            Item { Layout.fillWidth: true }
            RinkButton {
                visible: !!root.downloaded.toString()
                enabled: !root.busy
                glyph: "file"; text: "Open download"
                onClicked: { root.openLocal(root.downloaded); root.downloaded = "" }
            }
            RinkButton { glyph: "search"; text: "Find venue…"; enabled: !root.busy; onClicked: picker.open() }
            RinkButton { flat: true; glyph: "external"; text: "LiveBarn…"; onClicked: root.browseRequested() }
            RinkButton { flat: true; glyph: "file"; text: "Open recording…"; enabled: !root.busy; onClicked: openFile.open() }
        }
        RowLayout {
            visible: root.grouped
            spacing: 8
            Label {
                visible: !!root.online
                text: root.online?.venue ?? ""
                font.weight: Font.DemiBold
                ToolTip.visible: venueHover.hovered
                ToolTip.text: text + " · " + (root.online?.zone ?? "")
                ToolTip.delay: 500
                HoverHandler { id: venueHover }
                elide: Text.ElideRight
                Layout.fillWidth: true
            }
            ComboBox {
                id: rink
                visible: !!root.online
                objectName: "previewRink"
                indicator: Label {
                    text: "▾"
                    visible: rink.enabled
                    anchors.right: parent.right
                    anchors.rightMargin: 12
                    anchors.verticalCenter: parent.verticalCenter
                }
                model: root.online?.surfaces ?? []
                textRole: "name"
                currentIndex: model.findIndex(s => s.id === root.online?.surfaceId)
                displayText: root.online?.surface ?? ""
                hoverEnabled: true
                ToolTip.visible: hovered && contentItem.truncated
                ToolTip.text: displayText
                ToolTip.delay: 500
                enabled: !root.busy && count > 1
                Layout.preferredWidth: root.width < 900 ? 144 : 182
                background: Rectangle {
                    implicitHeight: 36
                    radius: 10
                    color: rink.down ? "#1b3d50" : "#102635"
                    border.color: rink.visualFocus ? "#59e3d0" : "#244456"
                }
                contentItem: Label {
                    leftPadding: 10
                    rightPadding: rink.enabled ? 26 : 10
                    text: rink.displayText
                    elide: Text.ElideRight
                    verticalAlignment: Text.AlignVCenter
                }
                delegate: ItemDelegate {
                    required property var modelData
                    width: rink.width
                    text: modelData.name
                    enabled: modelData.auto || modelData.panoramic
                    highlighted: modelData.id === root.online?.surfaceId
                }
                onActivated: index => {
                    if (model[index].id !== root.online.surfaceId)
                        root.changeRecording(model[index], root.blocks[root.block].date)
                }
            }
            Label { visible: !root.online; text: root.blocks[root.block]?.date ?? "" }
            Item { visible: !root.online; Layout.fillWidth: true }
            RecordingDate {
                id: previewDate
                objectName: "previewDate"
                visible: !!root.online
                enabled: !root.busy && rink.currentIndex >= 0
                dates: root.online ? root.venues.dates(root.online.zone) : []
                selected: root.blocks[root.block]?.date ?? ""
                onPicked: day => root.changeRecording(rink.model[rink.currentIndex], day)
            }
            Repeater {
                model: root.online?.cameras ?? ["Auto", "Panoramic"]
                RinkButton {
                    required property string modelData
                    text: modelData
                    highlighted: root.camera === modelData
                    onClicked: { root.camera = modelData; root.openBlock(root.block, root.pieceTimeline ? root.blockPosition : player.position) }
                }
            }
        }
        Rectangle {
            Layout.fillWidth: true
            Layout.fillHeight: true
            Layout.minimumHeight: 100
            color: "#060e15"
            radius: 12
            VideoOutput { id: video; anchors.fill: parent }
            Label {
                anchors.centerIn: parent
                visible: !player.source.toString() || player.error !== MediaPlayer.NoError
                text: root.online ? (root.previewStatus || "Preview unavailable. Try the block again.") : player.errorString || (root.grouped ? root.camera + " unavailable for this block" : "Open a recording to begin")
            }
        }
        RowLayout {
            RinkButton { glyph: player.playing ? "pause" : "play"; text: player.playing ? "Pause" : "Play"; onClicked: root.toggle() }
            Label { text: root.clock(scrubber.pressed ? scrubber.valueAt(scrubber.position) : root.pieceTimeline ? root.blockPosition : player.position) }
            Slider {
                id: scrubber
                objectName: "previewScrubber"
                Layout.fillWidth: true
                to: root.pieceTimeline ? root.blockMs : Math.max(1, player.duration)
                value: root.pieceTimeline ? root.blockPosition : player.position
                live: !root.online
                background: Rectangle {
                    x: scrubber.leftPadding
                    y: scrubber.topPadding + (scrubber.availableHeight - height) / 2
                    width: scrubber.availableWidth
                    implicitHeight: 5
                    radius: 3
                    color: "#244456"
                    Rectangle {
                        width: parent.width * scrubber.visualPosition
                        height: parent.height
                        radius: parent.radius
                        color: "#59e3d0"
                    }
                }
                handle: Rectangle {
                    x: scrubber.leftPadding + scrubber.visualPosition * (scrubber.availableWidth - width)
                    y: scrubber.topPadding + (scrubber.availableHeight - height) / 2
                    implicitWidth: 14
                    implicitHeight: 14
                    radius: 7
                    color: scrubber.pressed ? "#b7f9e5" : "#eff4fc"
                    border.color: scrubber.visualFocus ? "#59e3d0" : "#314356"
                }
                function seek() {
                    const target = Math.round(valueAt(position))
                    if (target === (root.pieceTimeline ? root.blockPosition : player.position)) return
                    root.preview = false
                    if (root.pieceTimeline) root.seekPiece(target, player.playing)
                    else player.position = target
                }
                // Remote seeks can fetch new chunks. Drag the thumb freely before seeking.
                onMoved: if (live || !pressed) seek()
                onPressedChanged: if (!live && !pressed) seek()
            }
            Label { text: root.clock(root.pieceTimeline ? root.blockMs : player.duration) }
            Label { visible: root.grouped; text: "Venue   " + root.stamp(root.positionMs); color: "#59e3d0" }
        }
        RowLayout {
            visible: root.grouped
            enabled: !root.busy
            Layout.fillWidth: true
            spacing: 8
            ColumnLayout {
                Layout.fillWidth: true
                spacing: 5
                Item {
                    id: blockLabels
                    Layout.fillWidth: true
                    implicitHeight: 28
                    Repeater {
                        model: root.blocks
                        delegate: Button {
                            id: slot
                            required property var modelData
                            required property int index
                            readonly property bool active: index === root.block
                            readonly property bool hasGap: !!root.issue(index)
                            readonly property real slotWidth: blockLabels.width / Math.max(1, root.blocks.length)
                            objectName: "recordingBlock" + index
                            x: index * slotWidth
                            width: slotWidth
                            height: blockLabels.height
                            text: modelData.time
                            Accessible.name: text + (hasGap ? ", recording gap" : "") + (active ? ", current block" : "")
                            enabled: !root.online || modelData.instant != null
                            hoverEnabled: true
                            ToolTip.visible: hovered && (width < 58 || hasGap)
                            ToolTip.text: Accessible.name
                            ToolTip.delay: 500
                            onClicked: root.openBlock(index)
                            background: Rectangle {
                                anchors.fill: parent
                                anchors.rightMargin: 2
                                radius: 6
                                color: slot.active ? "#164453" : slot.hovered ? "#1b3d50" : "#102635"
                                border.color: slot.visualFocus ? "#59e3d0" : "transparent"
                            }
                            contentItem: Label {
                                visible: slot.width >= 42
                                text: slot.text
                                font.pixelSize: 12
                                elide: Text.ElideRight
                                horizontalAlignment: Text.AlignHCenter
                                verticalAlignment: Text.AlignVCenter
                                color: !slot.enabled ? "#8396a3" : slot.hasGap ? "#ffc08f" : slot.active ? "#83f1dd" : "#c4deec"
                            }
                        }
                    }
                }
                Rectangle {
                    Layout.fillWidth: true
                    id: timeline
                    objectName: "timeline"
                    implicitHeight: 22
                    radius: 3
                    color: "#1a3443"
                    Rectangle {
                        visible: root.marked
                        x: parent.width * root.startMs / Math.max(1, root.totalMs)
                        width: parent.width * (root.endMs - root.startMs) / Math.max(1, root.totalMs)
                        height: parent.height
                        color: "#236c68"
                        radius: 3
                    }
                    Repeater {
                        model: root.blocks.length
                        Rectangle {
                            required property int index
                            readonly property real slotWidth: parent.width / Math.max(1, root.blocks.length)
                            readonly property bool unavailable: !!root.issue(index)
                            x: index * slotWidth
                            width: unavailable ? slotWidth : 2
                            height: parent.height
                            color: unavailable ? "#92623e" : "#12171e"
                        }
                    }
                    Repeater {
                        model: root.recordingGaps
                        Rectangle {
                            required property var modelData
                            x: parent.width * modelData.start / Math.max(1, root.totalMs)
                            width: Math.max(1, parent.width * modelData.duration / Math.max(1, root.totalMs))
                            height: parent.height
                            color: "#b67542"
                        }
                    }
                    Rectangle {
                        x: parent.width * root.positionMs / Math.max(1, root.totalMs)
                        width: 2
                        height: parent.height
                        color: "white"
                    }
                    MouseArea {
                        anchors.fill: parent
                        cursorShape: Qt.PointingHandCursor
                        onClicked: mouse => {
                            const ms = Math.min(root.totalMs - 1, Math.floor(mouse.x / width * root.totalMs))
                            root.openBlock(Math.floor(ms / root.blockMs), ms % root.blockMs)
                        }
                    }
                    Repeater {
                        model: 2
                        delegate: Rectangle {
                            id: handle
                            required property int index
                            readonly property bool start: index === 0
                            readonly property int time: start ? root.startMs : root.endMs
                            visible: time >= 0
                            width: 14
                            height: parent.height + 6
                            y: -3
                            x: timeline.width * time / Math.max(1, root.totalMs) - (start ? width : 0)
                            radius: 3
                            color: grip.pressed ? "white" : "#59e3d0"
                            Rectangle {
                                anchors.centerIn: parent
                                width: 2
                                height: 12
                                color: "#112c24"
                            }
                            MouseArea {
                                id: grip
                                anchors.fill: parent
                                cursorShape: Qt.SizeHorCursor
                                property real grabOffset
                                onPressed: mouse => {
                                    grabOffset = mouse.x - (handle.start ? width : 0)
                                    root.preview = false
                                    player.pause()
                                }
                                onPositionChanged: mouse => {
                                    if (!pressed) return
                                    const x = mapToItem(timeline, mouse.x, 0).x - grabOffset
                                    const scale = root.totalMs / timeline.width
                                    const boundary = Math.round(x * scale / root.blockMs) * root.blockMs
                                    const ms = Math.abs(x - boundary / scale) <= 3 ? boundary : Math.round(x * scale)
                                    if (handle.start)
                                        root.startMs = Math.max(0, Math.min(ms, (root.endMs < 0 ? root.totalMs : root.endMs) - 1))
                                    else
                                        root.endMs = Math.min(root.totalMs, Math.max(ms, Math.max(root.startMs, 0) + 1))
                                }
                                onReleased: {
                                    if (!root.canPreview) return
                                    root.playRange(handle.start ? root.startMs : Math.max(root.startMs, root.endMs - 5000))
                                }
                            }
                        }
                    }
                }
            }
            RinkButton {
                visible: !!root.online
                Layout.alignment: Qt.AlignTop
                flat: true
                glyph: "plus"; text: "+30 min"
                onClicked: root.extendRequested()
            }
        }
        Label {
            visible: !!root.gap
            text: root.gap
            color: "#ffb780"
        }
        Label {
            id: result
            visible: !!text
            Layout.fillWidth: true
            wrapMode: Text.Wrap
            color: "#c1cfdd"
        }
        RowLayout {
            objectName: "selectionActions"
            spacing: 8
            RinkButton { enabled: root.canMark; glyph: "start"; text: "Set start"; shortcutHint: "Set start (I)"; onClicked: root.markStart() }
            Label { text: root.startMs < 0 ? "--:--:--" : root.stamp(root.startMs) }
            RinkButton { enabled: root.canMark; glyph: "end"; text: "Set end"; shortcutHint: "Set end (O)"; onClicked: root.markEnd() }
            Label { text: root.endMs < 0 ? "--:--:--" : root.stamp(root.endMs) }
            Item { Layout.fillWidth: true }
            Label { visible: root.marked; text: root.clock(root.selectedDuration); color: "#59e3d0" }
            RinkButton {
                readonly property bool hasExport: root.saved.toString() !== ""
                glyph: "play"
                text: hasExport ? "Play MP4" : "Play selection"
                enabled: hasExport || root.canPreview
                onClicked: hasExport ? root.reviewSaved() : root.playRange()
            }
            RinkButton {
                visible: !root.busy
                glyph: "export"
                text: "Export MP4"
                enabled: root.marked && !root.busy && !root.gap
                primary: true
                onClicked: {
                    const target = root.suggestedFile()
                    saveFile.currentFolder = target.toString().replace(/[^/]+$/, "")
                    saveFile.selectedFile = target
                    saveFile.open()
                }
            }
        }
    }
}
