import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import theme 1.0

WorkspaceDialog {
    id: root
    objectName: "syncDialog"
    property var names: []
    property var openNames: []
    property string lead: ""
    function openFor(selection) {
        names = selection.slice()
        openNames = syncBridge.ready(names)
        lead = openNames.length > 0 ? openNames[0] : ""
        open()
    }
    modal: true
    width: Math.min(520, Overlay.overlay.width - 80)
    height: Math.min(body.implicitHeight + 48, Overlay.overlay.height - 60)
    anchors.centerIn: Overlay.overlay
    padding: 0
    closePolicy: Popup.CloseOnEscape
    background: Rectangle { color: Theme.card; radius: Theme.radiusLg; border.color: Theme.border }
    contentItem: ColumnLayout {
        id: body
        anchors.fill: parent; anchors.margins: 24; spacing: 12
        Text { Layout.fillWidth: true; text: qsTr("Synchronize windows"); color: Theme.text; font.pixelSize: 20; font.weight: Font.DemiBold; wrapMode: Text.WordWrap }
        Text { Layout.fillWidth: true; wrapMode: Text.WordWrap; color: Theme.muted; font.pixelSize: 13; lineHeight: 1.25; text: qsTr("You work in one profile, the others repeat it: open pages, click, type, choose. They find the same buttons themselves, so windows and browsers may differ.") }
        Text { text: qsTr("You will work in"); visible: root.openNames.length > 1; color: Theme.muted; font.pixelSize: 11; font.weight: Font.DemiBold }
        PlainComboBox {
            objectName: "syncLead"
            visible: root.openNames.length > 1
            Layout.fillWidth: true
            model: root.openNames
            plain: true
            currentIndex: Math.max(0, root.openNames.indexOf(root.lead))
            onActivated: function(index) { root.lead = root.openNames[index] }
            Accessible.name: qsTr("You will work in")
        }
        Text {
            objectName: "syncHint"
            Layout.fillWidth: true; wrapMode: Text.WordWrap; font.pixelSize: 12
            color: root.openNames.length > 1 ? Theme.dim : Theme.warning
            text: root.openNames.length < 2 ? qsTr("Open at least two of the selected profiles first, then come back here.")
                  : (root.openNames.length < root.names.length ? qsTr("Closed profiles do not take part. ") : "") + qsTr("Passwords, codes and chosen files are not copied. Start from the same page in every window.")
        }
        RowLayout {
            Layout.fillWidth: true; Layout.topMargin: 6; spacing: 8
            Item { Layout.fillWidth: true }
            PrimaryButton { text: qsTr("Cancel"); secondary: true; onClicked: root.close() }
            PrimaryButton { objectName: "syncStart"; text: qsTr("Start"); icon: "play"; enabled: root.openNames.length > 1; onClicked: { syncBridge.start(root.lead, root.openNames); root.close() } }
        }
    }
}
