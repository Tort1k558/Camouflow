import QtQuick
import QtQuick.Layouts
import QtQuick.Controls
import theme 1.0

// Sign-ins that travel with team profiles. Shows only what this person can do now.
Rectangle {
    id: root
    property var bridge: null
    readonly property string mode: bridge ? bridge.sharedState : ""
    readonly property bool admin: !!bridge && bridge.canManageTeam
    readonly property bool busy: !!bridge && bridge.sharedBusy

    visible: mode === "ready" || mode === "need_key" || (mode === "off" && admin)
    implicitHeight: body.implicitHeight + 40
    radius: Theme.radiusLg
    color: mode === "need_key" ? Theme.selection : Theme.card
    border.color: mode === "need_key" ? Theme.primary : Theme.borderSubtle

    ColumnLayout {
        id: body
        x: 22; y: 20
        width: parent.width - 44
        spacing: 12

        RowLayout {
            Layout.fillWidth: true
            spacing: 14
            Column {
                Layout.fillWidth: true
                spacing: 5
                Text { text: qsTr("Shared sign-ins"); color: Theme.text; font.pixelSize: 17; font.weight: Font.DemiBold }
                Text {
                    objectName: "sharedText"
                    width: parent.width
                    wrapMode: Text.WordWrap
                    lineHeight: 1.25
                    color: Theme.muted
                    font.pixelSize: 13
                    text: root.mode === "ready" ? (root.bridge.sharedSessions > 0 ? qsTr("On. Saved for ") + root.bridge.sharedSessions + (root.bridge.sharedSessions === 1 ? qsTr(" profile.") : qsTr(" profiles.")) : qsTr("On. The first profile you close will be saved.")) + qsTr(" A teammate opens a profile already signed in.")
                        : root.mode === "need_key" ? qsTr("This team shares sign-ins. Paste the team key to open profiles already signed in. An admin of the team has it.")
                        : qsTr("A teammate opens a profile and is already signed in to its sites. Cookies are encrypted on your computer, and the server never gets the key.")
                }
            }
            PrimaryButton { objectName: "sharedOn"; visible: root.mode === "off"; enabled: !root.busy; text: qsTr("Turn on"); icon: "link"; onClicked: root.bridge.newTeamKey() }
        }

        RowLayout {
            Layout.fillWidth: true
            spacing: 8
            visible: root.mode === "need_key"
            FormField { id: keyField; objectName: "sharedField"; Layout.fillWidth: true; label: qsTr("Team key"); placeholder: qsTr("CFTEAM-…") }
            PrimaryButton { objectName: "sharedUse"; Layout.alignment: Qt.AlignBottom; text: qsTr("Use key"); enabled: !root.busy && keyField.text.trim() !== ""; onClicked: root.bridge.enterTeamKey(keyField.text) }
        }

        Text {
            objectName: "sharedError"
            Layout.fillWidth: true
            visible: text !== ""
            text: language.shown(root.bridge ? root.bridge.sharedMessage : "", language.current)
            textFormat: Text.PlainText
            color: Theme.danger
            wrapMode: Text.WordWrap
            font.pixelSize: 13
        }

        Flow {
            Layout.fillWidth: true
            spacing: 8
            visible: root.admin && root.mode !== "off"
            PrimaryButton { objectName: "sharedShow"; visible: root.mode === "ready"; text: qsTr("Show team key"); secondary: true; enabled: !root.busy; onClicked: root.bridge.showTeamKey() }
            PrimaryButton {
                objectName: "sharedReplace"
                text: root.mode === "ready" ? qsTr("Replace key") : qsTr("Key lost? Make a new one"); secondary: true; enabled: !root.busy
                onClicked: confirm.ask(qsTr("Make a new team key? Sign-ins saved with the old one are erased from the server, and everyone needs the new key. Each profile is saved again when it is next closed. Do this when someone leaves the team."), function() { root.bridge.newTeamKey() }, qsTr("Make a new key"))
            }
            PrimaryButton {
                objectName: "sharedOff"
                text: qsTr("Turn off"); secondary: true; enabled: !root.busy
                onClicked: confirm.ask(qsTr("Stop sharing sign-ins? Saved sign-ins are erased from the server. Profiles stay signed in on the computers where they were opened."), function() { root.bridge.turnOffSharing() }, qsTr("Stop sharing"))
            }
        }
    }

    ConfirmDialog { id: confirm }

    Connections {
        target: root.bridge
        function onSharedChanged() {
            if (root.mode === "ready") keyField.text = ""
            if (root.bridge.sharedKey !== "" && !keyDialog.visible) keyDialog.open()
        }
    }

    WorkspaceDialog {
        id: keyDialog
        objectName: "sharedKeyDialog"
        modal: true
        width: Math.min(560, Overlay.overlay ? Overlay.overlay.width - 80 : 560)
        anchors.centerIn: Overlay.overlay
        padding: 24
        background: Rectangle { color: Theme.elevated; radius: Theme.radiusLg; border.color: Theme.border }
        onClosed: if (root.bridge) root.bridge.hideTeamKey()
        contentItem: Column {
            spacing: 14
            Text { text: qsTr("Team key"); color: Theme.text; font.pixelSize: 24; font.weight: Font.DemiBold }
            Text {
                width: parent.width; wrapMode: Text.WordWrap; lineHeight: 1.25; color: Theme.muted; font.pixelSize: 13
                text: qsTr("Send it to your teammates yourself. They paste it on this page of their CamouFlow. Keep a copy: CamouFlow cannot recover it.")
            }
            Rectangle {
                width: parent.width; height: keyText.implicitHeight + 28; radius: Theme.radiusSm; color: Theme.subtle; border.color: Theme.border
                TextEdit {
                    id: keyText
                    objectName: "sharedKeyText"
                    x: 14; y: 14; width: parent.width - 28
                    readOnly: true; selectByMouse: true; wrapMode: TextEdit.WrapAnywhere
                    text: root.bridge ? root.bridge.sharedKey : ""
                    color: Theme.text; font.family: Theme.monoFamily; font.pixelSize: 14
                }
            }
            Text {
                width: parent.width; wrapMode: Text.WordWrap; lineHeight: 1.25; color: Theme.text; font.pixelSize: 13
                text: qsTr("Anyone with this key who can open the team's profiles gets into the accounts signed in there.")
            }
            Row {
                spacing: 10
                PrimaryButton { text: qsTr("Copy key"); icon: "check"; onClicked: root.bridge.copyToClipboard(root.bridge.sharedKey) }
                PrimaryButton { text: qsTr("Done"); secondary: true; onClicked: keyDialog.close() }
            }
        }
    }
}
