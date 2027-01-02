import QtQuick
import QtQuick.Controls
import theme 1.0

// Names of variables under a field of a step: for open braces, and for an empty field where a login or a password is usual.
Column {
    id: root
    property var field          // has text and cursorPosition
    property bool empty: false
    readonly property var names: visible && field ? scenariosBridge.offerVariables(field.text.slice(0, field.cursorPosition), empty && field.text === "") : []
    readonly property string unknown: visible && field && names.length === 0 ? scenariosBridge.unknownVariable(field.text) : ""
    spacing: 6

    function put(name) {
        var at = field.cursorPosition, before = field.text.slice(0, at).replace(/\{\{\s*[\w.-]*$/, ""), after = field.text.slice(at).replace(/^[\w.-]*\s*\}\}/, "")
        field.text = before + "{{" + name + "}}" + after
        field.cursorPosition = before.length + name.length + 4
    }
    Text { visible: root.names.length > 0; text: qsTr("Take from the profile:"); color: Theme.dim; font.pixelSize: 11 }
    Flow {
        width: parent.width; spacing: 6; visible: root.names.length > 0
        Repeater {
            model: root.names
            Rectangle {
                required property string modelData
                objectName: "variableOffer"
                width: word.implicitWidth + 20; height: 28; radius: Theme.radiusSm; color: area.containsMouse ? Theme.subtle : Theme.input; border.color: area.activeFocus ? Theme.primaryInk : Theme.border
                function choose() { root.put(modelData) }
                Accessible.role: Accessible.Button; Accessible.name: modelData; Accessible.onPressAction: choose()
                Text { id: word; anchors.centerIn: parent; text: parent.modelData; textFormat: Text.PlainText; color: Theme.text; font.pixelSize: 12 }
                MouseArea { id: area; anchors.fill: parent; hoverEnabled: true; cursorShape: Qt.PointingHandCursor; activeFocusOnTab: true; onClicked: parent.choose(); Keys.onSpacePressed: parent.choose(); Keys.onReturnPressed: parent.choose() }
            }
        }
    }
    Text { objectName: "variableUnknown"; visible: root.unknown !== ""; width: parent.width; wrapMode: Text.WordWrap; textFormat: Text.PlainText; color: Theme.warning; font.pixelSize: 12; text: qsTr("No profile has this variable, check the name: ") + root.unknown }
}
