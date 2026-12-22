pragma ComponentBehavior: Bound
import QtQuick
import QtQuick.Controls.Basic

Button {
    id: control
    property string glyph
    property string shortcutHint
    property bool primary: false
    readonly property color ink: !enabled ? "#788697" : primary ? "#102721" : highlighted ? "#9cf0d4" : "#e6edf5"

    hoverEnabled: true
    leftPadding: 11
    rightPadding: 11
    topPadding: 7
    bottomPadding: 7
    font.weight: Font.Medium
    ToolTip.visible: hovered && !!shortcutHint
    ToolTip.text: shortcutHint
    ToolTip.delay: 500

    background: Rectangle {
        implicitHeight: 34
        radius: 10
        color: {
            if (!control.enabled) return control.primary ? "#23323b" : "#19222d"
            if (control.primary) return control.down ? "#4fc6a3" : control.hovered ? "#a4f5da" : "#59e3d0"
            if (control.down) return "#1b3d50"
            if (control.highlighted) return "#12413f"
            if (control.hovered) return "#173544"
            return control.flat ? "transparent" : "#102635"
        }
        border.color: {
            if (control.visualFocus) return "#59e3d0"
            if (control.highlighted && control.enabled && !control.primary) return "#398780"
            if (control.flat || (control.primary && control.enabled)) return "transparent"
            return "#244456"
        }
    }

    contentItem: Item {
        implicitWidth: buttonContent.implicitWidth
        implicitHeight: buttonContent.implicitHeight
        Row {
            id: buttonContent
            anchors.centerIn: parent
            spacing: 6

            Canvas {
                id: icon
                visible: !!control.glyph
                width: 16
                height: 16
                anchors.verticalCenter: parent.verticalCenter
                readonly property var paths: ({
                    external: [[9, 2, 14, 2, 14, 7], [14, 2, 7, 9], [7, 4, 3, 4, 3, 13, 12, 13, 12, 9]],
                    file: [[4, 2, 9, 2, 12, 5, 12, 14, 4, 14, 4, 2], [9, 2, 9, 5, 12, 5]],
                    play: [[5, 3, 13, 8, 5, 13, 5, 3]],
                    pause: [[6, 3, 6, 13], [10, 3, 10, 13]],
                    start: [[6, 3, 3, 3, 3, 13, 6, 13], [13, 8, 6, 8], [9, 5, 6, 8, 9, 11]],
                    end: [[10, 3, 13, 3, 13, 13, 10, 13], [3, 8, 10, 8], [7, 5, 10, 8, 7, 11]],
                    export: [[8, 2, 8, 10], [5, 7, 8, 10, 11, 7], [2, 11, 2, 14, 14, 14, 14, 11]],
                    plus: [[8, 3, 8, 13], [3, 8, 13, 8]],
                    close: [[4, 4, 12, 12], [12, 4, 4, 12]],
                    retry: [[13, 3, 13, 7, 9, 7], [13, 7, 12, 4, 8, 2, 4, 4, 2, 8, 4, 12, 8, 14, 12, 12]],
                    back: [[6, 4, 2, 8, 6, 12], [2, 8, 14, 8]],
                    list: [[3, 4, 13, 4], [3, 8, 13, 8], [3, 12, 13, 12]],
                    calendar: [[3, 4, 13, 4, 13, 14, 3, 14, 3, 4], [3, 7, 13, 7], [6, 2, 6, 5], [10, 2, 10, 5]],
                    folder: [[2, 13, 2, 4, 7, 4, 9, 6, 14, 6, 14, 13, 2, 13]]
                })

                onPaint: {
                    const ctx = getContext("2d")
                    ctx.clearRect(0, 0, width, height)
                    ctx.beginPath()
                    if (control.glyph === "search") {
                        ctx.arc(6.5, 6.5, 4, 0, 2 * Math.PI)
                        ctx.moveTo(9.5, 9.5)
                        ctx.lineTo(14, 14)
                    } else {
                        for (const line of paths[control.glyph] ?? []) {
                            ctx.moveTo(line[0], line[1])
                            for (let i = 2; i < line.length; i += 2) ctx.lineTo(line[i], line[i + 1])
                        }
                    }
                    ctx.lineWidth = 1.5
                    ctx.lineCap = "round"
                    ctx.lineJoin = "round"
                    ctx.strokeStyle = control.ink
                    ctx.stroke()
                }

                Connections {
                    target: control
                    function onInkChanged() { icon.requestPaint() }
                    function onGlyphChanged() { icon.requestPaint() }
                }
            }
            Label {
                anchors.verticalCenter: parent.verticalCenter
                text: control.text
                font: control.font
                color: control.ink
            }
        }
    }
}
