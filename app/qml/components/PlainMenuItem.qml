import QtQuick
import QtQuick.Controls
import theme 1.0

MenuItem {
    id: root
    property bool danger: false
    implicitWidth: label.implicitWidth + leftPadding + rightPadding
    implicitHeight: 34
    height: visible ? implicitHeight : 0
    leftPadding: 12; rightPadding: 16; topPadding: 0; bottomPadding: 0
    font.family: Theme.fontFamily; font.pixelSize: 13
    indicator: null
    arrow: null
    contentItem: Text {
        id: label
        text: root.text; textFormat: Text.PlainText; font: root.font
        color: !root.enabled ? Theme.dim : root.danger ? Theme.danger : Theme.text
        opacity: root.enabled ? 1 : 0.55
        verticalAlignment: Text.AlignVCenter; elide: Text.ElideRight
    }
    background: Rectangle { radius: 6; color: !root.highlighted || !root.enabled ? "transparent" : root.danger ? Theme.dangerSurface : Theme.selection }
}
