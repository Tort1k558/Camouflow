import QtQuick
import theme 1.0

// The names of languages are always written in the language itself.
Row {
    id: root
    objectName: "languageSwitch"
    spacing: 4
    Repeater {
        model: language.choices
        delegate: Rectangle {
            id: option
            required property var modelData
            readonly property bool active: language.current === modelData.code
            width: name.implicitWidth + 22; height: 30; radius: 15
            color: active ? Theme.selection : pointer.containsMouse ? Theme.subtle : "transparent"
            border.width: activeFocus ? 2 : 0; border.color: Theme.primaryInk
            activeFocusOnTab: true
            Accessible.role: Accessible.RadioButton
            Accessible.name: modelData.name
            Accessible.checked: active
            Keys.onSpacePressed: language.choose(modelData.code)
            Keys.onReturnPressed: language.choose(modelData.code)
            Text { id: name; anchors.centerIn: parent; text: option.modelData.name; textFormat: Text.PlainText; color: option.active ? Theme.text : Theme.muted; font.pixelSize: 12; font.weight: option.active ? Font.DemiBold : Font.Normal }
            MouseArea { id: pointer; anchors.fill: parent; hoverEnabled: true; cursorShape: Qt.PointingHandCursor; onClicked: language.choose(option.modelData.code) }
        }
    }
}
