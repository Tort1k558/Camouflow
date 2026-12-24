import QtQuick
import QtQuick.Layouts
import theme 1.0

// One large choice: what a person wants, and what will happen.
Rectangle {
    id: root
    property string title: ""
    property string description: ""
    property string icon: "play"
    property bool main: false
    signal clicked()
    Layout.fillWidth: true
    implicitHeight: words.implicitHeight + 28
    radius: Theme.radius
    color: main ? (pointer.containsMouse ? Qt.darker(Theme.primary, 1.04) : Theme.primary) : pointer.containsMouse ? Theme.subtle : Theme.card
    border.width: activeFocus ? 2 : main ? 0 : 1
    border.color: activeFocus ? Theme.primaryInk : Theme.border
    activeFocusOnTab: true
    Accessible.role: Accessible.Button
    Accessible.name: title
    Accessible.description: description
    Accessible.onPressAction: root.clicked()
    Keys.onSpacePressed: root.clicked()
    Keys.onReturnPressed: root.clicked()
    LineIcon { id: mark; x: 18; anchors.verticalCenter: parent.verticalCenter; name: root.icon; size: 20; color: root.main ? Theme.primaryText : Theme.primaryInk }
    Column {
        id: words
        anchors.verticalCenter: parent.verticalCenter
        x: 54; width: parent.width - 72; spacing: 3
        Text { width: parent.width; text: root.title; textFormat: Text.PlainText; color: root.main ? Theme.primaryText : Theme.text; font.pixelSize: 14; font.weight: Font.DemiBold; wrapMode: Text.WordWrap }
        Text { width: parent.width; text: root.description; textFormat: Text.PlainText; color: root.main ? Theme.primaryText : Theme.muted; opacity: root.main ? 0.85 : 1; font.pixelSize: 12; wrapMode: Text.WordWrap }
    }
    MouseArea { id: pointer; anchors.fill: parent; hoverEnabled: true; cursorShape: Qt.PointingHandCursor; onClicked: root.clicked() }
}
