import QtQuick
import QtQuick.Controls
import QtQuick.Dialogs
import theme 1.0

WorkspaceDialog {
    id: root
    objectName: "moveOutDialog"
    property var names: []
    property alias workspace: everything.checked
    function openFor(names) {
        root.names = names
        everything.checked = false
        open()
    }
    anchors.centerIn: Overlay.overlay
    width: Math.min(520, Overlay.overlay.width - 48)
    padding: 24
    contentItem: Column {
        spacing: 14
        Text { text: qsTr("Move to another computer"); color: Theme.text; font.pixelSize: 22; font.weight: Font.Medium }
        Text { width: parent.width; wrapMode: Text.WordWrap; color: Theme.muted; font.pixelSize: 13; text: qsTr("Every selected profile becomes an archive with its sign-ins, saved passwords and proxy. Its extensions go along. On the other computer choose More ways to add, Restore from a folder.") }
        PlainCheckBox { id: everything; objectName: "moveWorkspace"; width: parent.width; text: qsTr("Also all scenarios, the list of proxies and shared variables") }
        Text { width: parent.width; wrapMode: Text.WordWrap; color: Theme.dim; font.pixelSize: 12; text: qsTr("Turn it on only for your own computer, not for a colleague.") }
        Text { width: parent.width; wrapMode: Text.WordWrap; color: Theme.danger; font.pixelSize: 13; text: qsTr("The files are not encrypted: whoever has them can sign in to the accounts. Delete them after the move.") }
    }
    footer: DialogActions {
        acceptText: qsTr("Choose a folder")
        onRejected: root.reject()
        onAccepted: { root.accept(); folder.open() }
    }
    FolderDialog { id: folder; title: qsTr("Folder for the archives"); onAccepted: computerMoveBridge.save(root.names, selectedFolder.toString(), root.workspace) }
}
