import QtQuick
import QtQuick.Controls
import theme 1.0

ComboBox {
    id: root
    property bool plain: false  // names given by people are shown as they are
    implicitHeight: 38
    leftPadding: 12
    rightPadding: 34
    font.pixelSize: 13
    background: Rectangle {
        radius: Theme.radiusSm
        color: root.enabled && root.hovered ? Theme.subtle : Theme.card
        border.width: root.visualFocus ? 2 : 1
        border.color: root.visualFocus || root.popup.visible ? Theme.primaryInk : Theme.border
        opacity: root.enabled ? 1 : 0.5
    }
    indicator: Canvas {
        x: root.width - width - 12
        y: (root.height - height) / 2
        width: 10; height: 6
        onPaint: {
            var c = getContext("2d")
            c.reset()
            c.strokeStyle = Theme.muted
            c.lineWidth = 1.6
            c.lineCap = "round"
            c.beginPath()
            c.moveTo(1, 1); c.lineTo(5, 5); c.lineTo(9, 1)
            c.stroke()
        }
    }
    contentItem: Text {
        text: root.plain ? root.displayText : language.shown(root.displayText, language.current)
        textFormat: Text.PlainText
        font: root.font
        color: Theme.text
        opacity: root.enabled ? 1 : 0.5
        verticalAlignment: Text.AlignVCenter
        elide: Text.ElideRight
    }
    delegate: ItemDelegate {
        id: entry
        required property int index
        width: ListView.view.width
        text: root.plain ? root.textAt(index) : language.shown(root.textAt(index), language.current)
        palette.text: Theme.text
        palette.highlightedText: Theme.primaryText
        font.pixelSize: 13
        font.weight: root.currentIndex === index ? Font.DemiBold : Font.Normal
        highlighted: root.highlightedIndex === index
        hoverEnabled: root.hoverEnabled
        background: Rectangle { radius: 5; color: entry.highlighted ? Theme.selection : "transparent" }
        contentItem: Text {
            text: entry.text
            textFormat: Text.PlainText
            font: entry.font
            color: entry.highlighted ? entry.palette.highlightedText : entry.palette.text
            horizontalAlignment: entry.mirrored ? Text.AlignRight : Text.AlignLeft
            verticalAlignment: Text.AlignVCenter
            elide: Text.ElideRight
        }
    }
    popup.background: Rectangle { radius: Theme.radiusSm; color: Theme.card; border.color: Theme.border }
    popup.padding: 4
}
