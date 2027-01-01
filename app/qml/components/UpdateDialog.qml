import QtQuick
import QtQuick.Controls
import QtQuick.Dialogs
import QtQuick.Layouts
import theme 1.0

WorkspaceDialog {
    id: root
    objectName: "updateDialog"
    modal: true
    width: Math.min(640, Overlay.overlay.width - 80)
    height: Math.min(form.implicitHeight + 48, Overlay.overlay.height - 60)
    anchors.centerIn: Overlay.overlay
    padding: 0
    closePolicy: updateBridge.running ? Popup.NoAutoClose : Popup.CloseOnEscape
    background: Rectangle { color: Theme.card; radius: Theme.radiusLg; border.color: Theme.border }
    FileDialog {
        id: chosen
        title: qsTr("Choose the downloaded CamouFlow file")
        fileMode: FileDialog.OpenFile
        nameFilters: [qsTr("CamouFlow archive") + " (*.zip)"]
        onAccepted: updateBridge.installFrom(selectedFile.toString())
    }
    contentItem: ColumnLayout {
        id: form
        anchors.fill: parent; anchors.margins: 24; spacing: 14
        Text { text: qsTr("CamouFlow ") + updateBridge.version + qsTr(" is available"); color: Theme.text; font.pixelSize: 20; font.weight: Font.DemiBold }
        Text { Layout.fillWidth: true; wrapMode: Text.WordWrap; color: Theme.muted; font.pixelSize: 13; text: qsTr("You have ") + updateBridge.currentVersion + qsTr(". Profiles, cookies, settings and scenarios stay where they are.") }
        Rectangle {
            Layout.fillWidth: true; Layout.preferredHeight: 230; radius: Theme.radiusSm; color: Theme.input; border.color: Theme.border
            ScrollView {
                anchors.fill: parent; anchors.margins: 12; clip: true
                TextArea { objectName: "updateNotes"; readOnly: true; text: language.current === "ru" && updateBridge.notesRu ? updateBridge.notesRu : updateBridge.notes; textFormat: TextEdit.MarkdownText; wrapMode: TextEdit.Wrap; color: Theme.text; font.pixelSize: 13; background: Item {} onLinkActivated: function(link) { if (link.indexOf("https://") === 0) Qt.openUrlExternally(link) } }
            }
        }
        ColumnLayout {
            Layout.fillWidth: true; spacing: 8
            visible: updateBridge.running
            Text { text: updateBridge.stage === "Downloading" ? qsTr("Downloading ") + updateBridge.percent + qsTr("% of ") + updateBridge.size : updateBridge.stage === "Checking" ? qsTr("Checking the new version...") : qsTr("Restarting..."); color: Theme.text; font.pixelSize: 13 }
            Rectangle {
                Layout.fillWidth: true; Layout.preferredHeight: 6; radius: 3; color: Theme.subtle
                Rectangle { height: parent.height; radius: 3; color: Theme.primaryLight; width: parent.width * (updateBridge.stage === "Downloading" ? updateBridge.percent / 100 : 1) }
            }
        }
        Text { objectName: "updateError"; visible: text !== ""; Layout.fillWidth: true; wrapMode: Text.WordWrap; textFormat: Text.PlainText; text: language.shown(updateBridge.error, language.current); color: Theme.danger; font.pixelSize: 12 }
        ColumnLayout {
            Layout.fillWidth: true; spacing: 8; visible: updateBridge.unreachable
            Text { Layout.fillWidth: true; wrapMode: Text.WordWrap; font.pixelSize: 13; color: Theme.muted; text: qsTr("This network does not give the file. Download it in your own browser, with a VPN or on another computer, and choose it here. The program checks that it is the right one.") }
            RowLayout {
                spacing: 10
                PrimaryButton { objectName: "updateOpenDownload"; secondary: true; text: qsTr("Download in my browser"); onClicked: updateBridge.openDownload() }
                PrimaryButton { objectName: "updateFromFile"; secondary: true; icon: "folder"; text: qsTr("Choose the file"); onClicked: chosen.open() }
            }
        }
        Text { visible: updateBridge.canInstall && !updateBridge.running; Layout.fillWidth: true; wrapMode: Text.WordWrap; text: qsTr("Open browsers will be closed, and their tabs return the next time you open the profile. If anything goes wrong, the current version stays."); color: Theme.dim; font.pixelSize: 12 }
        RowLayout {
            Layout.fillWidth: true; spacing: 8
            PrimaryButton { text: qsTr("Release page"); secondary: true; onClicked: updateBridge.openPage() }
            Item { Layout.fillWidth: true }
            PrimaryButton { text: updateBridge.running ? qsTr("Cancel") : qsTr("Later"); secondary: true; enabled: updateBridge.stage !== "Restarting"; onClicked: updateBridge.running ? updateBridge.cancel() : root.close() }
            PrimaryButton { objectName: "updateInstall"; visible: updateBridge.canInstall; enabled: !updateBridge.running; text: qsTr("Update and restart"); icon: "refresh"; onClicked: updateBridge.install() }
        }
    }
}
