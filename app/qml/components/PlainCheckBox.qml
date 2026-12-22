import QtQuick
import QtQuick.Controls
import theme 1.0

CheckBox {
    id: root
    spacing: 10
    padding: 4
    indicator: Rectangle {
        implicitWidth: 18; implicitHeight: 18; radius: 5
        x: root.text === "" ? (root.width - width) / 2 : root.mirrored ? root.width - width - root.rightPadding : root.leftPadding
        y: (root.height - height) / 2
        opacity: root.enabled ? 1 : 0.45
        color: root.checkState !== Qt.Unchecked ? Theme.primary : Theme.card
        border.width: root.visualFocus ? 2 : 1
        border.color: root.visualFocus ? Theme.primaryInk : root.checkState !== Qt.Unchecked ? Theme.primaryLight : root.hovered ? Theme.dim : Theme.border
        Canvas {
            anchors.fill: parent
            property int state_: root.checkState
            onState_Changed: requestPaint()
            onPaint: {
                var c = getContext("2d")
                c.reset()
                if (state_ === Qt.Unchecked) return
                c.strokeStyle = Theme.primaryText
                c.lineWidth = 2
                c.lineCap = "round"
                c.lineJoin = "round"
                c.beginPath()
                if (state_ === Qt.PartiallyChecked) { c.moveTo(5, 9); c.lineTo(13, 9) }
                else { c.moveTo(4.5, 9.5); c.lineTo(7.8, 12.6); c.lineTo(13.5, 5.8) }
                c.stroke()
            }
        }
    }
    contentItem: Text {
        text: root.text
        textFormat: Text.PlainText
        font: root.font
        color: Theme.text
        opacity: root.enabled ? 1 : 0.5
        leftPadding: root.text !== "" && !root.mirrored ? root.indicator.width + root.spacing : 0
        rightPadding: root.text !== "" && root.mirrored ? root.indicator.width + root.spacing : 0
        verticalAlignment: Text.AlignVCenter
        elide: Text.ElideRight
    }
}
