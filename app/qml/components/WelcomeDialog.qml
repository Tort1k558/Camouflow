import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import theme 1.0

WorkspaceDialog {
    id: root
    objectName: "welcomeDialog"
    anchors.centerIn: Overlay.overlay
    width: Math.min(880, Overlay.overlay.width - 64)
    height: Math.min(600, Overlay.overlay.height - 24)
    padding: 0
    closePolicy: Popup.NoAutoClose
    visible: settingsBridge ? settingsBridge.onboardingRequired : false
    contentItem: RowLayout {
        spacing: 0
        Rectangle {
            Layout.preferredWidth: 330
            Layout.fillHeight: true
            color: Theme.sidebar
            radius: Theme.radiusLg
            Rectangle { anchors.right: parent.right; width: 12; height: parent.height; color: Theme.sidebar }
            Column {
                anchors.fill: parent; anchors.margins: 32; spacing: 24
                Brand { ink: Theme.sidebarText }
                Item { width: 1; height: 24 }
                Text { width: parent.width; text: qsTr("Many accounts.\nOne computer."); font.pixelSize: 30; font.weight: Font.Medium; font.letterSpacing: -1; color: Theme.primary; wrapMode: Text.WordWrap }
                Text { width: parent.width; text: qsTr("Every profile is a separate browser. Show a task once, and it repeats in all of them."); color: Theme.sidebarMuted; font.pixelSize: 14; lineHeight: 1.4; wrapMode: Text.WordWrap }
                Rectangle { width: parent.width; height: 1; color: Theme.sidebarHover }
                Text { text: qsTr("CAMOUFOX, CLOAKBROWSER, GLINT\nFREE, WITHOUT LIMITS"); font.family: Theme.monoFamily; font.pixelSize: 10; font.letterSpacing: 1; lineHeight: 1.6; color: Theme.sidebarMuted }
            }
        }
        ColumnLayout {
            Layout.fillWidth: true
            Layout.fillHeight: true
            Layout.margins: 34
            spacing: 12
            RowLayout {
                Layout.fillWidth: true
                Text { Layout.fillWidth: true; text: qsTr("What do you want to do?"); color: Theme.text; font.pixelSize: 25; font.weight: Font.Medium; font.letterSpacing: -0.6; wrapMode: Text.WordWrap }
                LanguageSwitch { Layout.alignment: Qt.AlignTop }
            }
            ChoiceCard { objectName: "welcomeProfilesButton"; main: true; icon: "user"; title: qsTr("Keep several accounts apart"); description: qsTr("Create the first browser profile with its own cookies, fingerprint and proxy."); onClicked: { settingsBridge.startLocalMode(); appState.setPage("Profiles"); profilesBridge.createProfile("") } }
            ChoiceCard { objectName: "welcomeDemoButton"; icon: "play"; title: qsTr("Automate a task"); description: qsTr("See a ready example: it reads a table and saves it to a file. It needs no accounts and no network access."); onClicked: { settingsBridge.startLocalMode(); aiBridge.openStarterDemo() } }
            ChoiceCard { objectName: "welcomeMove"; icon: "folder"; title: qsTr("Move from Dolphin, AdsPower or another browser"); description: qsTr("Sign-ins come along. From AdsPower the proxies do, too."); onClicked: { settingsBridge.startLocalMode(); appState.setPage("Profiles"); moveBridge.ask() } }
            ChoiceCard { icon: "dashboard"; title: qsTr("Look around first"); description: qsTr("Open an empty workspace on this computer."); onClicked: settingsBridge.startLocalMode() }
            ChoiceCard { icon: "logs"; title: qsTr("Join my team"); description: qsTr("Sign in to get shared profiles and assignments."); onClicked: { userBridge.wantLogin(); settingsBridge.openUserLogin() } }
            Text { Layout.fillWidth: true; text: qsTr("An account is needed only for a team. Your profiles, proxies and scenarios stay on this computer."); color: Theme.dim; font.pixelSize: 12; wrapMode: Text.WordWrap; lineHeight: 1.3 }
            Item { Layout.fillHeight: true }
        }
    }
}
