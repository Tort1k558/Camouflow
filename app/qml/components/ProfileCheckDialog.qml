import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import theme 1.0

// What the check of a profile has found, in words.
WorkspaceDialog {
    id: root
    objectName: "profileCheckDialog"
    property var found: ({name: "", ip: "", place: "", proxied: false, zone: "", language: "", remarks: []})
    anchors.centerIn: Overlay.overlay
    width: Math.min(520, Overlay.overlay.width - 48)
    padding: 24
    function show(result) { found = result; open() }
    component Fact: RowLayout {
        property string label: ""
        property string value: ""
        visible: value !== ""
        Layout.fillWidth: true; spacing: 12
        Text { Layout.preferredWidth: 150; text: parent.label; color: Theme.muted; font.pixelSize: 13 }
        Text { Layout.fillWidth: true; text: parent.value; textFormat: Text.PlainText; color: Theme.text; font.pixelSize: 13; wrapMode: Text.WrapAnywhere }
    }
    contentItem: ColumnLayout {
        spacing: 12
        Text { Layout.fillWidth: true; text: root.found.name; textFormat: Text.PlainText; elide: Text.ElideRight; color: Theme.text; font.pixelSize: 22; font.weight: Font.Medium }
        Fact { label: qsTr("Sites see"); value: root.found.ip + (root.found.place !== "" ? "  ·  " + language.place(root.found.place, language.current) : "") }
        Fact { label: qsTr("Time zone"); value: root.found.zone }
        Fact { label: qsTr("Language"); value: root.found.language }
        Text { Layout.fillWidth: true; visible: !root.found.proxied && root.found.ip !== ""; text: qsTr("This profile has no proxy: it is the address of this computer."); color: Theme.muted; font.pixelSize: 12; wrapMode: Text.WordWrap }
        Rectangle { Layout.fillWidth: true; implicitHeight: 1; color: Theme.border }
        Text { Layout.fillWidth: true; visible: root.found.remarks.length === 0; text: qsTr("Nothing wrong was found. Sites also look at behavior and at the history of the account, which a check does not see."); color: Theme.success; font.pixelSize: 13; wrapMode: Text.WordWrap }
        Repeater {
            model: root.found.remarks
            delegate: Text { required property string modelData; Layout.fillWidth: true; text: "•  " + language.shown(modelData, language.current); textFormat: Text.PlainText; color: Theme.warning; font.pixelSize: 13; wrapMode: Text.WordWrap }
        }
    }
    footer: Item {
        implicitHeight: 72
        PrimaryButton { objectName: "profileCheckClose"; anchors.right: parent.right; anchors.rightMargin: 24; anchors.verticalCenter: parent.verticalCenter; text: qsTr("Got it"); onClicked: root.close() }
    }
}
