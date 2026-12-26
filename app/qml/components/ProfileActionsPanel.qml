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
    property string mode: "bulk"
    ConfirmDialog { id: confirmation; width: Math.min(460, root.width - 32) }
    FolderDialog {
        id: bulkExportDialog
        onAccepted: operationsBridge.exportSelected(bulkNames.text, selectedFolder.toString())
    }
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
            visible: root.mode === "bulk"; Layout.fillWidth: true; spacing: 12
            Text { text: qsTr("Local profiles only. Stop their browsers first. Preview is required; changed profiles invalidate the preview."); color: Theme.muted; Layout.fillWidth: true; wrapMode: Text.WordWrap }
            MultiField { id: bulkNames; text: operationsBridge.selectedProfiles; Layout.fillWidth: true; label: qsTr("Profile names — one per line"); fieldHeight: 90 }
            PlainComboBox { id: bulkAction; model: ["Replace tag", "Assign proxy URL", "Replace engine settings JSON"] }
            MultiField { id: bulkValue; Layout.fillWidth: true; label: bulkAction.currentIndex === 2 ? qsTr('Value: {"engine":"camoufox","settings":{...}}') : qsTr("New value"); fieldHeight: 110 }
            RowLayout {
                PrimaryButton { text: qsTr("Preview changes"); enabled: !operationsBridge.busy; onClicked: operationsBridge.previewBulk(bulkNames.text, ["tag", "proxy", "settings"][bulkAction.currentIndex], bulkValue.text) }
                PrimaryButton { text: qsTr("Apply preview"); enabled: !operationsBridge.busy; onClicked: confirmation.ask(qsTr("Apply the previewed changes to all selected local profiles?"), function() { operationsBridge.applyBulk() }, qsTr("Apply changes")) }
                PrimaryButton { text: qsTr("Export selected…"); secondary: true; enabled: !operationsBridge.busy; onClicked: bulkExportDialog.open() }
            }
            Text { Layout.fillWidth: true; text: qsTr("Bulk export saves identity metadata without secrets or browser sessions. Use Backup & restore for full profile archives."); wrapMode: Text.WordWrap; color: Theme.muted }
            ScrollView { Layout.fillWidth: true; Layout.preferredHeight: 300; TextArea { text: operationsBridge.preview; readOnly: true; color: Theme.text; wrapMode: TextEdit.Wrap } }
        }
        ColumnLayout {
            visible: root.mode !== "bulk"; Layout.fillWidth: true; spacing: 16
            Text { Layout.fillWidth: true; text: qsTr("The archive is not encrypted. With the browser directory it holds cookies and saved passwords: whoever has the file can sign in to the accounts. Close the browser before export. Sign-ins and passwords work on another Windows computer, too."); color: Theme.muted; wrapMode: Text.WordWrap }
            FormField { visible: root.mode === "backup"; id: backupName; text: operationsBridge.selectedProfiles.split("\n")[0] || ""; Layout.fillWidth: true; label: qsTr("Local profile to export") }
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
