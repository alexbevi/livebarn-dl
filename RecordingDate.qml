pragma ComponentBehavior: Bound
import QtQuick
import QtQuick.Controls.Basic
import QtQuick.Layouts

RinkButton {
    id: field
    required property var dates
    required property string selected
    readonly property bool calendarOpen: calendar.visible
    signal picked(string day)
    glyph: "calendar"
    text: selected + "   ▾"
    Accessible.name: "Recording date " + selected
    onClicked: {
        const parts = selected.split("-")
        calendar.page = new Date(Number(parts[0]), Number(parts[1]) - 1, 1)
        calendar.open()
    }
    Popup {
        id: calendar
        parent: Overlay.overlay
        anchors.centerIn: parent
        modal: true
        focus: true
        width: 336
        height: 340
        padding: 14
        background: Rectangle { color: "#1b2530"; radius: 10; border.color: "#47586b" }
        property date page
        readonly property string monthKey: Qt.formatDate(page, "yyyy-MM")
        function shift(delta) {
            page = new Date(page.getFullYear(), page.getMonth() + delta, 1)
        }
        ColumnLayout {
            anchors.fill: parent
            RowLayout {
                Button {
                    text: "‹"
                    Accessible.name: "Previous month"
                    opacity: enabled ? 1 : 0.3
                    Layout.preferredWidth: 40
                    enabled: field.dates.some(d => d.slice(0, 7) < calendar.monthKey)
                    onClicked: calendar.shift(-1)
                }
                Label {
                    text: grid.title
                    font.bold: true
                    horizontalAlignment: Text.AlignHCenter
                    Layout.fillWidth: true
                }
                Button {
                    text: "›"
                    Accessible.name: "Next month"
                    opacity: enabled ? 1 : 0.3
                    Layout.preferredWidth: 40
                    enabled: field.dates.some(d => d.slice(0, 7) > calendar.monthKey)
                    onClicked: calendar.shift(1)
                }
            }
            DayOfWeekRow {
                Layout.fillWidth: true
                locale: grid.locale
                palette.windowText: "#aab7c7"
            }
            MonthGrid {
                id: grid
                Layout.fillWidth: true
                Layout.fillHeight: true
                month: calendar.page.getMonth()
                year: calendar.page.getFullYear()
                delegate: Button {
                    id: day
                    required property var model
                    readonly property string iso: Qt.formatDate(model.date, "yyyy-MM-dd")
                    objectName: "day-" + iso
                    text: model.day
                    enabled: field.dates.includes(iso)
                    opacity: enabled ? 1 : 0.3
                    font.bold: iso === field.selected
                    background: Rectangle {
                        radius: 6
                        color: day.iso === field.selected ? "#195146" : day.hovered ? "#304456" : "transparent"
                        border.color: day.iso === field.selected ? "#72ebc4" : "transparent"
                    }
                    onClicked: {
                        calendar.close()
                        if (iso !== field.selected) field.picked(iso)
                    }
                }
            }
        }
    }
}
