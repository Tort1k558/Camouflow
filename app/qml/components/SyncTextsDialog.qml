import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import theme 1.0

WorkspaceDialog {
    id: root
    objectName: "syncTextsDialog"
    property var names: []
    property string field: ""
    readonly property var lines: texts.text.split("\n").map(line => line.trim()).filter(line => line !== "")
    readonly property bool ready: field !== "" && lines.length === names.length
    function openNow() { names = syncBridge.members.slice(); field = syncBridge.field(); open(); texts.forceActiveFocus() }
    modal: true
    width: Math.min(600, Overlay.overlay.width - 80)
    height: Math.min(body.implicitHeight + 48, Overlay.overlay.height - 60)
    anchors.centerIn: Overlay.overlay
    padding: 0
    closePolicy: Popup.CloseOnEscape
    background: Rectangle { color: Theme.card; radius: Theme.radiusLg; border.color: Theme.border }
    contentItem: ColumnLayout {
        id: body
        anchors.fill: parent; anchors.margins: 24; spacing: 12
        Text { Layout.fillWidth: true; text: qsTr("A different text in every window"); color: Theme.text; font.pixelSize: 20; font.weight: Font.DemiBold; wrapMode: Text.WordWrap }
        Text {
            objectName: "syncTextsField"
            Layout.fillWidth: true; wrapMode: Text.WordWrap; font.pixelSize: 13; textFormat: Text.PlainText
            color: root.field === "" ? Theme.warning : Theme.muted
            text: root.field === "" ? qsTr("Click the field in your window first, then come back here.") : root.field === "?" ? qsTr("The text goes into the field that you have clicked.") : qsTr("Field: ") + root.field
        }
        ScrollView {
            Layout.fillWidth: true; Layout.preferredHeight: 130
            TextArea {
                id: texts
                objectName: "syncTextsInput"
                enabled: root.field !== ""
                placeholderText: qsTr("One line for every profile"); placeholderTextColor: Theme.dim
                wrapMode: TextArea.Wrap; textFormat: TextEdit.PlainText; color: Theme.text; font.pixelSize: 14; padding: 10
                Accessible.name: qsTr("One line for every profile")
                background: Rectangle { color: Theme.background; radius: Theme.radiusSm; border.color: texts.activeFocus ? Theme.primaryInk : Theme.border }
            }
        }
        ListView {
            objectName: "syncTextsPreview"
            Layout.fillWidth: true; Layout.preferredHeight: Math.min(contentHeight, 180); Layout.fillHeight: false
            clip: true; model: root.names; spacing: 5
            delegate: RowLayout {
                required property string modelData
                required property int index
                width: ListView.view.width; spacing: 10
                Text { Layout.preferredWidth: 170; text: modelData; textFormat: Text.PlainText; elide: Text.ElideRight; color: Theme.text; font.pixelSize: 12; font.weight: Font.DemiBold }
                Text { Layout.fillWidth: true; text: root.lines[index] || "—"; textFormat: Text.PlainText; elide: Text.ElideRight; color: root.lines[index] ? Theme.muted : Theme.warning; font.pixelSize: 12 }
            }
        }
        Text { Layout.fillWidth: true; visible: root.lines.length > root.names.length; text: qsTr("There are more lines than profiles. Remove the extra ones"); wrapMode: Text.WordWrap; color: Theme.warning; font.pixelSize: 12 }
        RowLayout {
            Layout.fillWidth: true; Layout.topMargin: 6; spacing: 8
            Item { Layout.fillWidth: true }
            PrimaryButton { text: qsTr("Cancel"); secondary: true; onClicked: root.close() }
            PrimaryButton { objectName: "syncTextsType"; text: qsTr("Fill in"); enabled: root.ready; onClicked: if (syncBridge.typeEach(root.lines)) { texts.text = ""; root.close() } }
        }
    }
}
