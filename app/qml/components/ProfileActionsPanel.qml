import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import QtQuick.Dialogs
import theme 1.0
import "../components"

Flickable {
    id: root
    contentWidth: width
    contentHeight: body.implicitHeight + 56
    clip: true
    ScrollBar.vertical: ScrollBar {}
    property string mode: "backup"
    ConfirmDialog { id: confirmation; width: Math.min(460, root.width - 32) }
    FileDialog {
        id: exportDialog
        fileMode: FileDialog.SaveFile
        nameFilters: ["CamouFlow archive (*.zip)"]
        defaultSuffix: "zip"
        onAccepted: operationsBridge.exportBackup(backupName.text, selectedFile.toString(), sessions.checked, secrets.checked)
    }
    FileDialog {
        id: restoreDialog
        fileMode: FileDialog.OpenFile
        nameFilters: ["CamouFlow archive (*.zip)"]
        onAccepted: operationsBridge.restoreBackup(selectedFile.toString(), restoreName.text, restoreScenarios.checked)
    }
    ColumnLayout {
        id: body
        x: 24; y: 20; width: parent.width - 48; spacing: 16
        ColumnLayout {
            Layout.fillWidth: true; spacing: 16
            Text { Layout.fillWidth: true; text: qsTr("The archive is not encrypted. With the browser directory it holds cookies and saved passwords: whoever has the file can sign in to the accounts. Close the browser before export. Sign-ins and passwords work on another Windows computer, too."); color: Theme.muted; wrapMode: Text.WordWrap }
            Text { visible: root.mode === "backup"; text: qsTr("Local profile to export"); color: Theme.dim; font.pixelSize: 11; font.bold: true }
            PlainComboBox {
                id: backupName; objectName: "backupName"
                readonly property string text: currentText
                visible: root.mode === "backup"; plain: true; takeOnly: true; Layout.fillWidth: true; Layout.preferredHeight: 40
                model: profilesBridge.selectionModel; textRole: "name"; Accessible.name: qsTr("Local profile to export")
                function choose() { currentIndex = Math.max(0, find(operationsBridge.selectedProfiles.split("\n")[0] || "")) }
                onVisibleChanged: if (visible) choose()
                Component.onCompleted: choose()
            }
            PlainCheckBox { visible: root.mode === "backup"; id: sessions; text: qsTr("Include browser directory, cookies and sessions (sensitive)") }
            PlainCheckBox { visible: root.mode === "backup"; id: secrets; text: qsTr("Include profile secrets, scenarios and engine defaults (sensitive)") }
            PrimaryButton { visible: root.mode === "backup"; text: qsTr("Export archive…"); enabled: !operationsBridge.busy && backupName.text.trim() !== ""; onClicked: confirmation.ask(qsTr("Create an unencrypted archive with the selected data? Store it securely. Existing files are never overwritten."), function() { exportDialog.open() }, qsTr("Export")) }
            PlainCheckBox { visible: root.mode === "restore"; id: restoreScenarios; text: qsTr("Also restore archived scenarios"); checked: false }
            FormField { visible: root.mode === "restore"; id: restoreName; Layout.fillWidth: true; label: qsTr("Restore under a NEW local profile name") }
            PrimaryButton { visible: root.mode === "restore"; text: qsTr("Verify & restore archive…"); enabled: !operationsBridge.busy && restoreName.text.trim() !== ""; onClicked: restoreDialog.open() }
            Text { visible: root.mode === "restore"; Layout.fillWidth: true; text: qsTr("Restore only trusted archives: checksums detect corruption, not a malicious author. Existing profiles are never replaced. Archived defaults apply only to the restored profile. Selected scenarios are imported under new names; originals and global settings are unchanged."); color: Theme.muted; wrapMode: Text.WordWrap }
        }
    }
}
