import QtQuick
import QtQuick.Controls
import theme 1.0

WorkspaceDialog {
    id: root
    objectName: "proxyTroubleDialog"
    readonly property var trouble: proxyTroubleBridge.question
    readonly property bool replaceable: (trouble.free || 0) > 0 && profilesBridge.canManage
    property bool answered: false
    onTroubleChanged: {
        if (trouble.name) { answered = false; open() }
        else close()
    }
    anchors.centerIn: Overlay.overlay
    width: Math.min(500, Overlay.overlay.width - 48)
    padding: 24
    closePolicy: Popup.CloseOnEscape
    contentItem: Column {
        spacing: 14
        Text { width: parent.width; elide: Text.ElideRight; textFormat: Text.PlainText; text: qsTr("The proxy does not work"); color: Theme.text; font.pixelSize: 22; font.weight: Font.Medium }
        Text { objectName: "proxyTroubleReason"; width: parent.width; wrapMode: Text.WordWrap; textFormat: Text.PlainText; color: Theme.danger; font.pixelSize: 14; text: language.shown(root.trouble.reason || "", language.current) }
        Text { width: parent.width; wrapMode: Text.WrapAnywhere; textFormat: Text.PlainText; color: Theme.muted; font.pixelSize: 13; text: (root.trouble.name || "") + "  \u00b7  " + (root.trouble.address || "") }
        Text { width: parent.width; wrapMode: Text.WordWrap; color: Theme.muted; font.pixelSize: 13; text: root.replaceable ? qsTr("The profile was not opened, and sites saw nothing. Free proxies in the same group: ") + root.trouble.free + qsTr(". With another one sites will see a new address.") : qsTr("The profile was not opened, and sites saw nothing.") }
        Row {
            spacing: 8
            PrimaryButton { objectName: "proxyTroubleAgain"; visible: root.replaceable; secondary: true; icon: "refresh"; text: qsTr("Try again"); onClicked: { root.answered = true; proxyTroubleBridge.again() } }
            PrimaryButton { objectName: "proxyTroubleSettings"; visible: profilesBridge.canManage; secondary: true; icon: "settings"; text: qsTr("Profile settings"); onClicked: { root.answered = true; proxyTroubleBridge.settings() } }
        }
    }
    footer: DialogActions {
        acceptText: root.replaceable ? qsTr("Give another and open") : qsTr("Try again"); cancelText: qsTr("Close")
        onRejected: root.reject()
        onAccepted: root.accept()
    }
    onAccepted: if (!answered) { answered = true; root.replaceable ? proxyTroubleBridge.another() : proxyTroubleBridge.again() }
    onRejected: if (!answered) { answered = true; proxyTroubleBridge.close() }
}
