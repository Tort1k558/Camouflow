import QtQuick
import QtQuick.Layouts
import QtQuick.Controls
import theme 1.0
import "../components"

Flickable {
    ScrollBar.vertical: ScrollBar { policy: ScrollBar.AsNeeded }
    id: root
    property var bridge: typeof userBridge !== "undefined" ? userBridge : null
    readonly property bool cloud: bridge && bridge.serverEnabled
    readonly property string accountName: cloud ? (bridge.fullName !== "" ? bridge.fullName : bridge.email) : ""
    readonly property var avatarTones: ["#d1f366", "#b9e58a", "#a3d79e", "#cfe08a", "#9ccf96", "#bfe0b0"]
    readonly property int avatarTone: {
        var seed = accountName !== "" ? accountName : "local"
        var h = 0
        for (var i = 0; i < seed.length; i++) h = (h * 31 + seed.charCodeAt(i)) % 997
        return h % 6
    }
    readonly property string accountInitials: {
        var n = accountName !== "" ? accountName : qsTr("You")
        var parts = n.trim().split(/\s+/)
        if (parts.length === 1) return parts[0].substring(0, 2).toUpperCase()
        return (parts[0][0] + parts[parts.length - 1][0]).toUpperCase()
    }
    function teamTone(name) {
        var h = 0
        for (var i = 0; i < name.length; i++) h = (h * 31 + name.charCodeAt(i)) % 997
        return h % 6
    }
    function teamInitials(name) {
        var parts = name.trim().split(/\s+/)
        if (parts.length === 1) return parts[0].substring(0, 2).toUpperCase()
        return (parts[0][0] + parts[parts.length - 1][0]).toUpperCase()
    }
    contentWidth: width
    contentHeight: content.height + 64
    clip: true

    Column {
        id: content
        width: parent.width - 56
        x: 28
        y: 24
        spacing: 24

        PageHeader {
            width: parent.width
            title: qsTr("Account & teams")
            subtitle: qsTr("Account, teams, roles and invitations")
            badge: root.bridge && root.bridge.serverEnabled ? qsTr("Cloud") : qsTr("Local mode")
        }

        // ── profile header: no card, avatar + identity + actions ──
        RowLayout {
            width: parent.width
            spacing: 15

            Item {
                Layout.preferredWidth: 54
                Layout.preferredHeight: 54
                Rectangle {
                    anchors.fill: parent
                    radius: 27
                    color: root.avatarTones[root.avatarTone]
                    Text { anchors.centerIn: parent; textFormat: Text.PlainText; text: root.accountInitials; color: Theme.primaryText; font.pixelSize: 17; font.weight: Font.DemiBold }
                }
                Rectangle {
                    anchors.right: parent.right
                    anchors.bottom: parent.bottom
                    width: 14; height: 14; radius: 7
                    color: root.cloud ? Theme.success : "#9aa793"
                    border.width: 3
                    border.color: Theme.background
                }
            }

            ColumnLayout {
                Layout.fillWidth: true
                spacing: 2
                Text {
                    Layout.fillWidth: true
                    text: root.cloud ? (root.accountName || qsTr("Account")) : qsTr("Local workspace")
                    color: Theme.text; font.pixelSize: 21; font.weight: Font.DemiBold
                    elide: Text.ElideRight
                }
                Text {
                    Layout.fillWidth: true
                    text: root.cloud ? root.bridge.email : qsTr("Profiles stored on this computer")
                    color: Theme.muted; font.pixelSize: 13
                    elide: Text.ElideRight
                }
                Text {
                    Layout.fillWidth: true
                    visible: root.cloud
                    text: language.shown(root.bridge ? root.bridge.status : "", language.current)
                    color: Theme.primaryLight; font.pixelSize: 11
                    elide: Text.ElideMiddle
                }
            }

            PrimaryButton {
                visible: !root.cloud
                text: qsTr("Login")
                icon: "link"
                onClicked: {
                    loginDialog.start()
                }
            }
        }

        // ── sync toolbar (cloud) ──────────────────────────────────
        RowLayout {
            width: parent.width
            visible: root.cloud
            spacing: 8
            PrimaryButton {
                text: qsTr("Sync cloud")
                icon: "save"
                secondary: true
                enabled: root.bridge ? root.bridge.canManageCloud : false
                onClicked: syncConfirm.ask(qsTr("Synchronize all local profiles, proxies and scenarios with team ") + root.bridge.selectedTeamId + qsTr(" at ") + root.bridge.serverUrl + qsTr("? This links local data to this team."), function() { root.bridge.syncCloudWorkspace() })
            }
            PrimaryButton {
                text: root.bridge && root.bridge.conflictCount > 0 ? qsTr("Conflicts (") + root.bridge.conflictCount + ")" : qsTr("Conflicts")
                icon: "link"
                secondary: true
                visible: root.bridge && root.bridge.canManageCloud
                onClicked: conflictDialog.open()
            }
            Item { Layout.fillWidth: true }
            PlainCheckBox {
                checked: root.bridge ? root.bridge.autoSyncEnabled : false
                onToggled: root.bridge.setAutoSyncEnabled(checked)
                text: qsTr("Auto-sync")
                font.pixelSize: 12
            }
            PrimaryButton {
                text: qsTr("Logout")
                icon: "stop"
                danger: true
                onClicked: root.bridge.logout()
            }
        }

        // ── local hint ────────────────────────────────────────────
        Text {
            width: parent.width
            visible: !root.cloud
            text: qsTr("Login to unlock teams, roles, invites, profile locks between teammates and the audit log. Local profiles and saved scenarios do not require signing in.")
            color: Theme.muted
            font.pixelSize: 12
            wrapMode: Text.WordWrap
            lineHeight: 1.25
        }

        // ── pending invites: compact rows ─────────────────────────
        ColumnLayout {
            width: parent.width
            spacing: 8
            visible: root.cloud && root.bridge && root.bridge.invitesModel.count > 0

            RowLayout {
                Layout.fillWidth: true
                Text { text: qsTr("PENDING INVITES · ") + (root.bridge ? root.bridge.invitesModel.count : 0); color: Theme.dim; font.family: Theme.monoFamily; font.pixelSize: 10; font.letterSpacing: 1.2 }
                Item { Layout.fillWidth: true }
            }

            Repeater {
                model: root.bridge ? root.bridge.invitesModel : null
                delegate: Rectangle {
                    Layout.fillWidth: true
                    Layout.preferredHeight: 44
                    radius: 9
                    color: "transparent"
                    border.color: Theme.borderSubtle
                    RowLayout {
                        anchors.fill: parent
                        anchors.leftMargin: 11
                        anchors.rightMargin: 7
                        spacing: 10
                        Column {
                            Layout.fillWidth: true
                            spacing: 1
                            Text { textFormat: Text.PlainText; text: model.team_name; color: Theme.text; font.pixelSize: 12; font.weight: Font.DemiBold; elide: Text.ElideRight; width: parent.width }
                            Text { textFormat: Text.PlainText; text: qsTr("invited as ") + language.role(model.role, language.current) + (model.invited_by_email ? qsTr(" · by ") + model.invited_by_email : ""); color: Theme.dim; font.pixelSize: 10; elide: Text.ElideRight; width: parent.width }
                        }
                        PrimaryButton { Layout.preferredHeight: 27; text: qsTr("Accept"); icon: "check"; onClicked: root.bridge.acceptInvite(model.id) }
                    }
                }
            }
        }

        // ── my teams: compact selectable rows ─────────────────────
        ColumnLayout {
            width: parent.width
            spacing: 8
            visible: root.cloud

            RowLayout {
                Layout.fillWidth: true
                spacing: 8
                Text {
                    text: qsTr("MY TEAMS · ") + (root.bridge ? root.bridge.teamsModel.count : 0)
                    color: Theme.dim
                    font.family: Theme.monoFamily
                    font.pixelSize: 10
                    font.letterSpacing: 1.2
                }
                Item { Layout.fillWidth: true }
                PrimaryButton {
                    text: ""
                    icon: "refresh"
                    iconOnly: true
                    width: 30
                    onClicked: root.bridge.refresh()
                }
            }

            Repeater {
                model: root.bridge ? root.bridge.teamsModel : null
                delegate: Rectangle {
                    Layout.fillWidth: true
                    Layout.preferredHeight: 56
                    radius: 10
                    color: model.selected ? Theme.selection : "transparent"
                    border.color: model.selected ? Theme.primary : Theme.borderSubtle
                    opacity: 1

                    MouseArea {
                        anchors.fill: parent
                        cursorShape: Qt.PointingHandCursor
                        onClicked: root.bridge.selectTeam(model.id)
                    }

                    RowLayout {
                        anchors.fill: parent
                        anchors.leftMargin: 10
                        anchors.rightMargin: 10
                        spacing: 11

                        Rectangle {
                            Layout.preferredWidth: 34
                            Layout.preferredHeight: 34
                            radius: 17
                            color: root.avatarTones[root.teamTone(model.name)]
                            Text { anchors.centerIn: parent; textFormat: Text.PlainText; text: root.teamInitials(model.name); color: Theme.primaryText; font.pixelSize: 12; font.weight: Font.DemiBold }
                        }

                        ColumnLayout {
                            Layout.fillWidth: true
                            spacing: 2
                            RowLayout {
                                Layout.fillWidth: true
                                spacing: 8
                                Text { textFormat: Text.PlainText; text: model.name; color: Theme.text; font.pixelSize: 13; font.weight: Font.DemiBold; elide: Text.ElideRight; Layout.fillWidth: true }
                                Rectangle {
                                    visible: model.selected
                                    Layout.preferredWidth: 58
                                    Layout.preferredHeight: 18
                                    radius: 9
                                    color: Theme.primary
                                    Text { anchors.centerIn: parent; text: qsTr("ACTIVE"); color: Theme.primaryText; font.pixelSize: 9; font.weight: Font.DemiBold; font.letterSpacing: 0.6 }
                                }
                            }
                            Text {
                                text: qsTr("Profiles: ") + model.profiles + qsTr(", proxies: ") + model.proxies + qsTr(", scenarios: ") + model.scenarios
                                textFormat: Text.PlainText
                                color: Theme.dim
                                font.pixelSize: 10
                                elide: Text.ElideRight
                                Layout.fillWidth: true
                            }
                        }

                        Rectangle {
                            Layout.preferredWidth: 100
                            Layout.preferredHeight: 21
                            radius: 7
                            color: model.role === "owner" ? "#496b2c" : Theme.subtle
                            Text { anchors.centerIn: parent; textFormat: Text.PlainText; text: language.role(model.role, language.current); color: model.role === "owner" ? "#edf4e6" : Theme.primaryLight; font.pixelSize: 10; font.weight: Font.DemiBold }
                        }
                    }
                }
            }

            Text {
                visible: root.bridge && root.bridge.teamsModel.count === 0
                text: qsTr("No teams yet — create one on camouflow.site/console or accept an invite.")
                color: Theme.muted
                font.pixelSize: 12
            }
        }

        SharedSignins { width: parent.width; bridge: root.bridge }

        GlassCard {
            width: parent.width
            height: 470
            padding: 22
            visible: root.bridge && root.bridge.serverEnabled

            component InitialsAvatar: Rectangle {
                id: avatar
                property string name: ""
                readonly property var tones: ["#d1f366", "#b9e58a", "#a3d79e", "#cfe08a", "#9ccf96", "#bfe0b0"]
                readonly property int tone: {
                    var h = 0
                    for (var i = 0; i < name.length; i++) h = (h * 31 + name.charCodeAt(i)) % 997
                    return h % 6
                }
                readonly property string initialsText: {
                    var parts = name.trim().split(/\s+/)
                    if (parts.length === 0 || parts[0] === "") return "?"
                    if (parts.length === 1) return parts[0].substring(0, 2).toUpperCase()
                    return (parts[0][0] + parts[parts.length - 1][0]).toUpperCase()
                }
                width: 26; height: 26; radius: 13
                color: tones[tone]
                Text {
                    anchors.centerIn: parent
                    text: avatar.initialsText
                    color: "#26331f"
                    font.pixelSize: 10
                    font.weight: Font.DemiBold
                }
            }

            component ConsoleTab: Rectangle {
                id: ctab
                property string label: ""
                property bool active: false
                signal selected()
                height: 30; radius: 8
                width: tabLabel.implicitWidth + 26
                color: active ? Theme.selection : "transparent"
                border.color: active ? Theme.primary : Theme.borderSubtle
                Text { id: tabLabel; anchors.centerIn: parent; text: ctab.label; color: ctab.active ? Theme.primaryLight : Theme.muted; font.pixelSize: 12; font.weight: Font.DemiBold }
                MouseArea { anchors.fill: parent; cursorShape: Qt.PointingHandCursor; onClicked: ctab.selected() }
            }

            RowLayout {
                id: accessHeader
                anchors.left: parent.left
                anchors.right: parent.right
                spacing: 10
                Rectangle { Layout.preferredWidth: 36; Layout.preferredHeight: 36; radius: 12; color: "transparent"; border.color: Theme.primaryInk; LineIcon { anchors.centerIn: parent; name: "users"; color: Theme.primaryInk; size: 18 } }
                Column {
                    Layout.fillWidth: true
                    Text { text: qsTr("Team console"); color: Theme.text; font.pixelSize: 17; font.weight: Font.DemiBold }
                    Text { textFormat: Text.PlainText; text: root.bridge && root.bridge.canManageTeam ? qsTr("Members, invites and activity for the active team.") : qsTr("People in the active team."); color: Theme.muted; font.pixelSize: 12 }
                }
                PrimaryButton {
                    Layout.preferredHeight: 30
                    text: qsTr("Leave team")
                    secondary: true
                    visible: root.bridge && root.bridge.canViewCloud
                    onClicked: leaveConfirm.ask(qsTr("Leave this team? You can come back via a new invite."), function() { root.bridge.leaveTeam() }, qsTr("Leave"))
                }
            }

            Row {
                id: consoleTabs
                anchors.left: parent.left
                anchors.right: parent.right
                anchors.top: accessHeader.bottom
                anchors.topMargin: 14
                spacing: 8
                property string picked: "members"
                readonly property bool manage: !!root.bridge && root.bridge.canManageTeam
                readonly property string current: manage ? picked : "members"
                ConsoleTab { label: qsTr("Members"); active: consoleTabs.current === "members"; onSelected: consoleTabs.picked = "members" }
                ConsoleTab { label: qsTr("Invites"); visible: consoleTabs.manage; active: consoleTabs.current === "invites"; onSelected: consoleTabs.picked = "invites" }
                ConsoleTab { label: qsTr("Audit"); visible: consoleTabs.manage; active: consoleTabs.current === "audit"; onSelected: consoleTabs.picked = "audit" }
            }

            // ── Members tab ────────────────────────────────────────
            ListView {
                visible: consoleTabs.current === "members"
                anchors.left: parent.left
                anchors.right: parent.right
                anchors.top: consoleTabs.bottom
                anchors.topMargin: 10
                anchors.bottom: parent.bottom
                clip: true
                spacing: 4
                model: root.bridge ? root.bridge.membersModel : null

                delegate: Rectangle {
                    id: memberRow
                    // Inside a combo box `model` is its own list, so the role is read here.
                    readonly property string role: model.role || "viewer"
                    width: ListView.view.width
                    height: 38
                    radius: 9
                    color: "transparent"
                    border.color: Theme.borderSubtle
                    RowLayout {
                        anchors.fill: parent
                        anchors.leftMargin: 9
                        anchors.rightMargin: 6
                        spacing: 9
                        InitialsAvatar { name: model.full_name !== "" ? model.full_name : model.email }
                        Column {
                            Layout.fillWidth: true
                            spacing: 1
                            Text { textFormat: Text.PlainText; text: model.full_name !== "" ? model.full_name : model.email; color: Theme.text; font.pixelSize: 12; font.weight: Font.DemiBold; elide: Text.ElideRight; width: parent.width }
                            Text { textFormat: Text.PlainText; text: model.last_seen !== "" ? model.email + qsTr(" · seen ") + model.last_seen : model.email; color: Theme.dim; font.pixelSize: 10; elide: Text.ElideRight; width: parent.width }
                        }
                        PlainComboBox {
                            id: roleEdit
                            roles: true
                            objectName: "memberRole"
                            Layout.preferredWidth: 146
                            Layout.preferredHeight: 26
                            font.pixelSize: 11
                            model: ["viewer", "operator", "manager", "admin", "owner"]
                            currentIndex: Math.max(0, ["viewer", "operator", "manager", "admin", "owner"].indexOf(memberRow.role))
                            enabled: root.bridge ? root.bridge.canManageTeam : false
                        }
                        PrimaryButton { objectName: "memberSave"; readonly property bool changed: roleEdit.currentText !== memberRow.role; Layout.preferredWidth: 54; Layout.preferredHeight: 26; text: qsTr("Save"); secondary: true; visible: !!root.bridge && root.bridge.canManageTeam && changed; onClicked: root.bridge.updateMemberRole(model.id, roleEdit.currentText) }
                        PrimaryButton { Layout.preferredWidth: 62; Layout.preferredHeight: 26; text: qsTr("Remove"); danger: true; visible: root.bridge && root.bridge.canManageTeam && model.role !== "owner"; onClicked: memberConfirm.ask(qsTr('Remove "') + model.email + qsTr('" from the team?'), function() { root.bridge.deleteMember(model.id) }) }
                    }
                }
                EmptyState { anchors.centerIn: parent; width: Math.min(320, parent.width); visible: root.bridge && root.bridge.membersModel.count === 0; title: qsTr("No members"); description: qsTr("Invite people from the Invites tab."); icon: "users" }
            }

            // ── Invites tab ────────────────────────────────────────
            ColumnLayout {
                visible: consoleTabs.current === "invites"
                anchors.left: parent.left
                anchors.right: parent.right
                anchors.top: consoleTabs.bottom
                anchors.topMargin: 10
                anchors.bottom: parent.bottom
                spacing: 10

                RowLayout {
                    visible: root.bridge && root.bridge.canManageTeam
                    Layout.fillWidth: true
                    spacing: 8
                    FormField { id: inviteEmail; Layout.fillWidth: true; label: qsTr("Email"); placeholder: "user@company.com" }
                    Column {
                        Layout.preferredWidth: 150
                        spacing: 3
                        Text { text: qsTr("Role"); color: Theme.dim; font.pixelSize: 10; font.weight: Font.DemiBold }
                        PlainComboBox {
                            id: inviteRole
                            roles: true
                            width: parent.width
                            model: ["viewer", "operator", "manager", "admin"]
                            currentIndex: 1
                        }
                    }
                    PrimaryButton { Layout.preferredWidth: 90; Layout.alignment: Qt.AlignBottom; text: qsTr("Invite"); icon: "plus"; onClicked: root.bridge.createInvite(inviteEmail.text, inviteRole.currentText) }
                }

                Rectangle {
                    visible: root.bridge && root.bridge.lastInviteLink !== ""
                    Layout.fillWidth: true
                    Layout.preferredHeight: 50
                    radius: 9
                    color: Theme.selection
                    border.color: Theme.primary
                    RowLayout {
                        anchors.fill: parent
                        anchors.margins: 8
                        spacing: 8
                        Text { Layout.fillWidth: true; textFormat: Text.PlainText; text: root.bridge ? root.bridge.lastInviteLink : ""; color: Theme.text; font.pixelSize: 11; elide: Text.ElideMiddle }
                        PrimaryButton { Layout.preferredWidth: 66; Layout.preferredHeight: 26; text: qsTr("Copy"); secondary: true; onClicked: root.bridge.copyToClipboard(root.bridge.lastInviteLink) }
                        PrimaryButton { Layout.preferredWidth: 66; Layout.preferredHeight: 26; text: qsTr("Open"); secondary: true; onClicked: Qt.openUrlExternally(root.bridge.lastInviteLink) }
                    }
                }

                ListView {
                    Layout.fillWidth: true
                    Layout.fillHeight: true
                    clip: true
                    spacing: 4
                    model: root.bridge ? root.bridge.sentInvitesModel : null
                    delegate: Rectangle {
                        width: ListView.view.width
                        height: 34
                        radius: 8
                        color: "transparent"
                        border.color: Theme.borderSubtle
                        opacity: model.status === "active" ? 1 : 0.55
                        RowLayout {
                            anchors.fill: parent
                            anchors.leftMargin: 9
                            anchors.rightMargin: 6
                            spacing: 8
                            Text { Layout.fillWidth: true; textFormat: Text.PlainText; text: model.email; color: Theme.text; font.pixelSize: 12; elide: Text.ElideRight }
                            Text { Layout.preferredWidth: 70; textFormat: Text.PlainText; text: language.role(model.role, language.current); color: Theme.dim; font.pixelSize: 11 }
                            Rectangle {
                                Layout.preferredWidth: 62; Layout.preferredHeight: 19; radius: 9
                                color: model.status === "active" ? Theme.selection : model.status === "used" ? Theme.subtle : Theme.dangerSurface
                                Text { anchors.centerIn: parent; textFormat: Text.PlainText; text: language.shown(model.status, language.current); color: model.status === "expired" ? Theme.danger : model.status === "active" ? Theme.primaryInk : Theme.dim; font.pixelSize: 9; font.weight: Font.DemiBold }
                            }
                            PrimaryButton { Layout.preferredWidth: 62; Layout.preferredHeight: 24; text: qsTr("Revoke"); danger: true; visible: root.bridge && root.bridge.canManageTeam && model.status === "active"; onClicked: inviteConfirm.ask(qsTr('Revoke invite for "') + model.email + '"?', function() { root.bridge.revokeInvite(model.id) }) }
                        }
                    }
                    EmptyState { anchors.centerIn: parent; width: Math.min(320, parent.width); visible: root.bridge && root.bridge.sentInvitesModel.count === 0; title: qsTr("No invites yet"); description: qsTr("Create one above — the link is copied automatically."); icon: "mail" }
                }
            }

            // ── Audit tab ──────────────────────────────────────────
            ListView {
                visible: consoleTabs.current === "audit"
                anchors.left: parent.left
                anchors.right: parent.right
                anchors.top: consoleTabs.bottom
                anchors.topMargin: 10
                anchors.bottom: parent.bottom
                clip: true
                spacing: 3
                model: root.bridge ? root.bridge.auditModel : null
                delegate: Rectangle {
                    width: ListView.view.width
                    height: 30
                    radius: 7
                    color: "transparent"
                    border.color: Theme.borderSubtle
                    opacity: 0.9
                    RowLayout {
                        anchors.fill: parent
                        anchors.leftMargin: 9
                        anchors.rightMargin: 9
                        spacing: 8
                        Text { Layout.preferredWidth: 118; textFormat: Text.PlainText; text: model.time; color: Theme.dim; font.pixelSize: 10; font.family: Theme.monoFamily }
                        Text { Layout.preferredWidth: 250; textFormat: Text.PlainText; text: language.shown(model.action, language.current); color: Theme.primaryInk; font.pixelSize: 11; font.weight: Font.DemiBold; elide: Text.ElideRight }
                        Text { Layout.preferredWidth: 110; textFormat: Text.PlainText; text: model.entity; color: Theme.muted; font.pixelSize: 10; elide: Text.ElideRight }
                        Text { Layout.fillWidth: true; textFormat: Text.PlainText; text: model.details; color: Theme.dim; font.pixelSize: 10; elide: Text.ElideRight }
                    }
                }
                EmptyState { anchors.centerIn: parent; width: Math.min(320, parent.width); visible: root.bridge && root.bridge.auditModel.count === 0; title: qsTr("No activity yet"); description: qsTr("Team actions will appear here."); icon: "logs" }
            }
        }

        ConfirmDialog { id: memberConfirm }
        ConfirmDialog { id: leaveConfirm }
        ConfirmDialog { id: inviteConfirm }
    }

    Component.onCompleted: if (root.bridge && root.bridge.takeLoginWanted()) Qt.callLater(loginDialog.start)

    ConfirmDialog { id: syncConfirm }

    WorkspaceDialog {
        id: loginDialog
        objectName: "loginDialog"
        function signIn() { if (root.bridge && !root.bridge.authBusy) root.bridge.login(loginEmail.text, loginPassword.text) }
        function start() {
            loginEmail.text = root.bridge ? root.bridge.serverEmail : ""
            loginPassword.text = ""
            open()
            if (loginEmail.text) loginPassword.take(); else loginEmail.take()
        }
        modal: true
        width: Math.min(460, root.width - 80)
        height: Math.min(implicitHeight, root.height - 24)
        anchors.centerIn: Overlay.overlay
        background: Rectangle { color: Theme.elevated; radius: Theme.radiusLg; border.color: Theme.border }
        padding: 24
        contentItem: Flickable {
            implicitHeight: loginContent.implicitHeight
            contentHeight: loginContent.implicitHeight
            clip: true
            ScrollBar.vertical: ScrollBar {}
            Column {
                id: loginContent
                width: parent.width
                spacing: 14

                Text { text: qsTr("Login"); color: Theme.text; font.pixelSize: 24; font.weight: Font.DemiBold }
                Text { text: qsTr("Connect your account to enable teams, roles, invites and cloud sync."); color: Theme.muted; font.pixelSize: 13; wrapMode: Text.WordWrap; width: parent.width }
                FormField { id: loginEmail; width: parent.width; label: qsTr("Email"); placeholder: "you@company.com"; onAccepted: loginPassword.take() }
                FormField { id: loginPassword; width: parent.width; label: qsTr("Password"); placeholder: qsTr("Password"); echoMode: TextInput.Password; onAccepted: loginDialog.signIn() }
                Text {  // next to the button that was pressed: at the bottom, in grey, it was not seen
                    objectName: "loginMessage"
                    width: parent.width
                    visible: text !== ""
                    text: language.shown(root.bridge ? root.bridge.authMessage : "", language.current)
                    color: root.bridge && root.bridge.authFailed ? Theme.danger : Theme.muted
                    font.pixelSize: 13
                    wrapMode: Text.WordWrap
                }
                Row {
                    width: parent.width
                    spacing: 10
                    PrimaryButton { width: (parent.width - 10) / 2; text: qsTr("Cancel"); secondary: true; onClicked: loginDialog.close() }
                    PrimaryButton {
                        width: (parent.width - 10) / 2
                        text: qsTr("Login")
                        enabled: root.bridge && !root.bridge.authBusy
                        icon: "link"
                        onClicked: {
                            loginDialog.signIn()
                        }
                    }
                }
                Rectangle { width: parent.width; height: 1; color: Theme.borderSubtle }
                Text { text: qsTr("OR SIGN IN WITH GOOGLE"); color: Theme.dim; font.pixelSize: 10; font.weight: Font.DemiBold; font.letterSpacing: 1 }
                PrimaryButton {
                    width: parent.width
                    text: qsTr("Continue with Google")
                    enabled: root.bridge && !root.bridge.authBusy
                    icon: "user"
                    onClicked: { if (root.bridge) root.bridge.googleLogin() }
                }
                FormField { id: loginPairCode; width: parent.width; label: qsTr("Pairing code from browser"); placeholder: "cf_…" }
                PrimaryButton {
                    width: parent.width
                    text: qsTr("Link app")
                    enabled: root.bridge && !root.bridge.authBusy && loginPairCode.text.trim() !== ""
                    secondary: true
                    onClicked: {
                        if (root.bridge) root.bridge.loginWithPairCode(loginPairCode.text)
                    }
                }
            }
        }
        Connections {
            target: root.bridge
            function onLoginSucceeded() {
                loginPassword.text = ""
                loginPairCode.text = ""
                loginDialog.close()
            }
        }
    }

    WorkspaceDialog {
        id: conflictDialog
        objectName: "conflictDialog"
        anchors.centerIn: Overlay.overlay
        modal: true
        width: Math.min(680, root.width - 60)
        height: Math.min(460, root.height - 60)
        padding: 0
        background: Rectangle { color: Theme.elevated; radius: Theme.radiusLg; border.color: Theme.border }
        contentItem: Column {
            anchors.fill: parent
            anchors.margins: 22
            spacing: 14
            Text { text: qsTr("Conflict center"); color: Theme.text; font.pixelSize: 20; font.weight: Font.DemiBold }
            Text { text: qsTr("Items changed both locally and on the server. Pick which version wins."); color: Theme.muted; font.pixelSize: 12; wrapMode: Text.WordWrap; width: parent.width }
            ListView {
                id: conflictList
                width: parent.width
                height: parent.height - 120
                clip: true
                spacing: 8
                model: root.bridge && root.bridge.conflictCount > 0 ? root.bridge.conflictModel : null
                delegate: Rectangle {
                    width: conflictList.width
                    height: 52
                    radius: 10
                    color: Theme.subtle
                    border.color: Theme.border
                    RowLayout {
                        anchors.fill: parent
                        anchors.margins: 10
                        spacing: 8
                        Column {
                            Layout.fillWidth: true
                            Text { textFormat: Text.PlainText; text: model.resource + (model.reason === "remote_deleted" ? qsTr(" / deleted on server") : model.reason === "local_deleted" ? qsTr(" / deleted locally") : ""); color: Theme.primaryLight; font.pixelSize: 10; font.weight: Font.DemiBold; font.capitalization: Font.AllUppercase }
                            Text { width: parent.width; textFormat: Text.PlainText; text: model.key; color: Theme.text; font.pixelSize: 12; elide: Text.ElideMiddle }
                        }
                        PrimaryButton { Layout.preferredWidth: 96; text: model.reason === "local_deleted" ? qsTr("Delete remote") : qsTr("Keep local"); secondary: true; onClicked: syncConfirm.ask(qsTr("Apply the local version for ") + model.key + qsTr("? If deleted locally, this deletes the server record."), function() { root.bridge.resolveConflict(model.resource + "|" + model.key + "|local") }) }
                        PrimaryButton { Layout.preferredWidth: 104; text: model.reason === "remote_deleted" ? qsTr("Delete local") : qsTr("Keep remote"); secondary: true; onClicked: syncConfirm.ask(qsTr("Apply the server version for ") + model.key + qsTr("? If deleted on the server, this deletes the local record."), function() { root.bridge.resolveConflict(model.resource + "|" + model.key + "|remote") }) }
                    }
                }
                EmptyState { anchors.centerIn: parent; width: Math.min(320, parent.width); visible: root.bridge && root.bridge.conflictCount === 0; title: qsTr("No conflicts"); description: qsTr("Local and cloud versions agree."); icon: "check" }
            }
            PrimaryButton { width: parent.width; text: qsTr("Close"); secondary: true; onClicked: conflictDialog.close() }
        }
    }

}
