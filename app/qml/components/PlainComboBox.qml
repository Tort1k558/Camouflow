import QtQuick
import QtQuick.Controls
import theme 1.0

ComboBox {
    id: root
    property bool plain: false  // names given by people are shown as they are
    property bool roles: false
    property bool scenarios: false  // the built-in examples have names in both languages
    property bool takeOnly: false  // the only choice there is needs no choosing: the first profile has just been created here
    onCountChanged: if (takeOnly) Qt.callLater(function() { if (root.count === 1 && root.currentIndex < 0) root.currentIndex = 0 })
    property var notes: []  // a line about each choice, shown in the open list
    function shownText(text) { return scenarios ? language.scenario(text, language.current) : plain ? text : roles ? language.role(text, language.current) : language.shown(text, language.current) }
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
        text: root.shownText(root.displayText)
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
        text: root.shownText(root.textAt(index))
        palette.text: Theme.text
        palette.highlightedText: Theme.primaryText
        font.pixelSize: 13
        font.weight: root.currentIndex === index ? Font.DemiBold : Font.Normal
        highlighted: root.highlightedIndex === index
        hoverEnabled: root.hoverEnabled
        background: Rectangle { radius: 5; color: entry.highlighted ? Theme.selection : "transparent" }
        readonly property string note: root.notes[index] || ""
        contentItem: Column {
            spacing: 2
            Text {
                width: parent.width
                text: entry.text
                textFormat: Text.PlainText
                font: entry.font
                color: entry.highlighted ? entry.palette.highlightedText : entry.palette.text
                horizontalAlignment: entry.mirrored ? Text.AlignRight : Text.AlignLeft
                elide: Text.ElideRight
            }
            Text {
                width: parent.width
                visible: entry.note !== ""
                text: entry.note
                textFormat: Text.PlainText
                color: entry.highlighted ? entry.palette.highlightedText : Theme.muted
                font.pixelSize: 12
                wrapMode: Text.WordWrap
            }
        }
    }
    popup.background: Rectangle { radius: Theme.radiusSm; color: Theme.card; border.color: Theme.border }
    popup.padding: 4
    popup.height: Math.min(popup.contentItem.implicitHeight + 8, (Window.height || 600) - 24)  // the last choice was cut by the padding
    popup.width: notes.length ? Math.max(width, 330) : width
    popup.x: notes.length ? width - popup.width : 0
}
