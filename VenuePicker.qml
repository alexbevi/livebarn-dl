pragma ComponentBehavior: Bound
import QtQuick
import QtQuick.Controls.Basic
import QtQuick.Layouts

Popup {
    id: picker
    required property var directory
    property string message
    property var results: []
    readonly property var venue: results[list.currentIndex]
    readonly property var surface: venue?.surfaces[sheets.currentIndex]
    modal: true
    anchors.centerIn: parent
    width: Math.min(720, parent.width - 48)
    height: Math.min(590, parent.height - 48)
    padding: 20
    background: Rectangle { color: "#1b2530"; radius: 10; border.color: "#374657" }
    function refresh() {
        results = directory.search(query.text)
        list.currentIndex = results.length ? 0 : -1
    }
    function load() {
        message = "Loading venues…"
        directory.load()
    }
    onOpened: { query.forceActiveFocus(); load() }
    Connections {
        target: picker.directory
        function onLoaded(error) { picker.message = error; picker.refresh() }
    }
    ColumnLayout {
        anchors.fill: parent
        spacing: 12
        RowLayout {
            Label { text: "Find a venue"; font.pixelSize: 20; font.bold: true; Layout.fillWidth: true }
            Button { text: "Close"; onClicked: picker.close() }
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
            Button { text: "Retry"; visible: !!picker.message && !picker.message.endsWith("…"); onClicked: picker.load() }
        }
        ListView {
            id: list
            Layout.fillWidth: true
            Layout.fillHeight: true
            model: picker.results
            clip: true
            spacing: 4
            onCurrentIndexChanged: sheets.currentIndex = 0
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
                    Label { text: row.modelData.location; color: "#c1cfdd" }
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
            Label { text: [picker.surface?.auto ? "Auto" : "", picker.surface?.panoramic ? "Panoramic" : ""].filter(Boolean).join(" / ") || "No supported camera" }
        }
    }
}
