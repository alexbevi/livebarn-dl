pragma ComponentBehavior: Bound
import QtQuick
import QtQuick.Controls.Basic
import QtQuick.Layouts

Popup {
    id: picker
    required property var directory
    signal chosen(var recording)
    property string message
    property var results: []
    readonly property var venue: results[list.currentIndex]
    readonly property var surface: venue?.surfaces[sheets.currentIndex]
    readonly property bool validTime: !!venue && !!dateField.selected && !!times.currentText
                                      && directory.validTime(dateField.selected, times.currentText, venue.zone)
    modal: true
    anchors.centerIn: parent
    width: Math.min(720, parent.width - 48)
    height: Math.min(590, parent.height - 48)
    padding: 20
    background: Rectangle { color: "#1b2530"; radius: 10; border.color: "#374657" }
    function views(sheet) {
        return [sheet?.auto ? "Auto" : "", sheet?.panoramic ? "Panoramic" : ""].filter(Boolean)
    }
    function choose() {
        chosen({venue: venue.name, venueId: venue.id, surface: surface.name, surfaceId: surface.id,
                zone: venue.zone, date: dateField.selected, time: times.currentText, camera: cameras.currentText,
                surfaces: venue.surfaces, cameras: cameras.model})
        close()
    }
    onVenueChanged: Qt.callLater(restoreSurface)
    function restoreSurface() {
        if (!venue) return
        const recent = venue.recent
        sheets.currentIndex = Math.max(0, venue.surfaces.findIndex(item => item.id === recent?.surfaceId))
        cameras.currentIndex = Math.max(0, cameras.find(recent?.camera ?? ""))
    }
    function refresh() {
        results = directory.search(query.text)
        list.currentIndex = results.length ? 0 : -1
    }
    function load() {
        message = "Loading venues…"
        directory.load()
    }
    onOpened: { query.clear(); query.forceActiveFocus(); load() }
    Connections {
        target: picker.directory
        function onLoaded(error) { picker.message = error; picker.refresh() }
    }
    ColumnLayout {
        anchors.fill: parent
        spacing: 12
        RowLayout {
            Label { text: "Find a venue"; font.pixelSize: 20; font.bold: true; Layout.fillWidth: true }
            RinkButton { glyph: "close"; text: "Close"; onClicked: picker.close() }
        }
        TextField {
            id: query
            objectName: "venueQuery"
            Layout.fillWidth: true
            placeholderText: "Venue or city"
            placeholderTextColor: "#96a8ba"
            background: Rectangle { color: "#111820"; radius: 6; border.color: "#72ebc4" }
            padding: 12
            onTextChanged: picker.refresh()
            Keys.onDownPressed: list.incrementCurrentIndex()
            Keys.onUpPressed: list.decrementCurrentIndex()
        }
        RowLayout {
            visible: !picker.results.length
            Label { text: picker.message || "No matching venues"; Layout.fillWidth: true }
            RinkButton { glyph: "retry"; text: "Retry"; visible: !!picker.message && !picker.message.endsWith("…"); onClicked: picker.load() }
        }
        ListView {
            id: list
            Layout.fillWidth: true
            Layout.fillHeight: true
            model: picker.results
            clip: true
            spacing: 4
            ScrollBar.vertical: ScrollBar {}
            delegate: ItemDelegate {
                id: row
                required property var modelData
                required property int index
                width: list.width - 12
                onClicked: list.currentIndex = index
                background: Rectangle { color: list.currentIndex === row.index ? "#195146" : "#253240"; radius: 5 }
                contentItem: Column {
                    spacing: 4
                    Label { text: row.modelData.name; font.bold: true; elide: Text.ElideRight; width: parent.width }
                    Label { text: (row.modelData.recent ? "Recent   ·   " : "") + row.modelData.location; color: "#c1cfdd" }
                }
            }
        }
        RowLayout {
            visible: !!picker.venue
            ComboBox {
                id: sheets
                model: picker.venue?.surfaces ?? []
                textRole: "name"
                Layout.fillWidth: true
                Layout.maximumWidth: 340
            }
            Label { text: picker.venue?.zone ?? ""; color: "#c1cfdd" }
            Item { Layout.fillWidth: true }
            ComboBox {
                id: cameras
                model: picker.views(picker.surface)
                displayText: currentText || "No supported view"
                Layout.preferredWidth: 165
            }
        }
        RowLayout {
            visible: !!picker.surface
            RecordingDate {
                id: dateField
                objectName: "recordingDate"
                dates: picker.venue ? picker.directory.dates(picker.venue.zone) : []
                selected: ""
                onPicked: day => selected = day
                onDatesChanged: if (!dates.includes(selected)) selected = dates[0] ?? ""
                Layout.preferredWidth: 155
            }
            ComboBox {
                id: times
                objectName: "recordingTime"
                model: Array.from({length: 48}, (_, i) => String(i >> 1).padStart(2, "0") + (i % 2 ? ":30" : ":00"))
                currentIndex: 36
                Layout.preferredWidth: 105
            }
            Label {
                text: picker.validTime ? "Venue time" : "Clock change · choose another time"
                color: picker.validTime ? "#c1cfdd" : "#ffb780"
                Layout.fillWidth: true
                wrapMode: Text.Wrap
            }
            RinkButton {
                glyph: "external"
                primary: true
                text: "Continue to LiveBarn"
                enabled: !!cameras.currentText && picker.validTime
                onClicked: picker.choose()
            }
        }
    }
}
