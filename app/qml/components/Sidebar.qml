import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import theme 1.0

Rectangle {
    id: root
    width: Theme.sidebarWidth
    color: Theme.sidebar
    readonly property bool team: typeof assignmentsBridge !== "undefined" && !!assignmentsBridge && assignmentsBridge.available
    property var pages: [["Dashboard", "dashboard", "Overview"]].concat(team ? [["Assignments", "check", "Assignments"]] : [], [
        ["Profiles", "user", "Profiles"],
        ["Browser", "globe", "Browser engines"], ["Proxies", "network", "Proxies"], ["Extensions", "blocks", "Extensions"],
        ["Tasks", "play", "Tasks"], ["Scenarios", "workflow", "Scenarios"], ["ScenarioAI", "zap", "AI workspace"],
        ["Marketplace", "globe", "Scenario market"], ["Logs", "logs", "Activity log"],
        ["Settings", "settings", "Settings"]
    ])
    Brand { x: 23; y: 28; ink: Theme.sidebarText }
    Text {
        x: 26; y: 96; text: qsTr("YOUR WORKSPACE"); color: Theme.sidebarMuted
        font.family: Theme.monoFamily; font.pixelSize: 10; font.letterSpacing: 1.4
    }
    Column {
        x: 14; y: 128; width: parent.width - 28; spacing: 4
        Repeater {
            model: root.pages
            delegate: Button {
                id: navButton
                objectName: "nav_" + modelData[0]
                required property var modelData
                readonly property bool selected: appState && (appState.currentPage === modelData[0] || (modelData[0] === "Scenarios" && (appState.currentPage === "ScenarioRuns" || appState.currentPage === "ScenarioRecord")))
                // The whole menu stays above the account card in the smallest window.
                width: parent.width; height: Math.min(44, Math.floor((root.height - 128 - 90) / root.pages.length) - 4)
                text: language.shown(modelData[2], language.current)
                Accessible.name: text
                background: Rectangle {
                    radius: Theme.radiusSm
                    color: navButton.selected ? Theme.primary : navButton.hovered ? Theme.sidebarHover : "transparent"
                    border.color: navButton.visualFocus ? Theme.primary : "transparent"
                }
                contentItem: Row {
                    spacing: 12
                    leftPadding: 6
                    LineIcon { name: navButton.modelData[1]; color: navButton.selected ? Theme.primaryText : Theme.sidebarMuted; size: 18; anchors.verticalCenter: parent.verticalCenter }
                    Text { text: navButton.text; color: navButton.selected ? Theme.primaryText : Theme.sidebarMuted; font.pixelSize: 13; font.weight: navButton.selected ? Font.DemiBold : Font.Normal; anchors.verticalCenter: parent.verticalCenter }
                }
                onClicked: if (appState) appState.setPage(modelData[0])
                Rectangle {
                    objectName: "assignmentsCount"
                    anchors.right: parent.right; anchors.rightMargin: 12; anchors.verticalCenter: parent.verticalCenter
                    visible: navButton.modelData[0] === "Assignments" && root.team && assignmentsBridge.unread > 0
                    width: Math.max(20, countText.implicitWidth + 12); height: 20; radius: 10
                    color: navButton.selected ? Theme.primaryInk : Theme.primary
                    Text { id: countText; anchors.centerIn: parent; text: root.team ? (assignmentsBridge.unread > 99 ? "99+" : assignmentsBridge.unread) : ""; color: navButton.selected ? "#ffffff" : Theme.primaryText; font.pixelSize: 12; font.weight: Font.DemiBold }
                }
                Rectangle {
                    anchors.right: parent.right; anchors.rightMargin: 14; anchors.verticalCenter: parent.verticalCenter
                    width: 6; height: 6; radius: 3
                    visible: navButton.modelData[0] === "ScenarioAI" && aiBridge.active
                    color: navButton.selected ? Theme.primaryInk : Theme.primary
                }
            }
        }
    }
    Rectangle {
        id: accountPod
        anchors.left: parent.left; anchors.right: parent.right; anchors.bottom: parent.bottom
        anchors.margins: 14
        height: 64; radius: Theme.radius
        color: accountMouse.containsMouse ? "#3c4d36" : Theme.sidebarHover
        readonly property string displayName: {
            if (typeof userBridge === "undefined" || !userBridge || !userBridge.serverEnabled) return ""
            return userBridge.fullName !== "" ? userBridge.fullName : (userBridge.email !== "" ? userBridge.email : "")
        }
        readonly property var tones: ["#d1f366", "#b9e58a", "#a3d79e", "#cfe08a", "#9ccf96", "#bfe0b0"]
        readonly property int tone: {
            var seed = displayName !== "" ? displayName : "local"
            var h = 0
            for (var i = 0; i < seed.length; i++) h = (h * 31 + seed.charCodeAt(i)) % 997
            return h % 6
        }
        readonly property string initials: {
            var n = displayName !== "" ? displayName : qsTr("You")
            var parts = n.trim().split(/\s+/)
            if (parts.length === 1) return parts[0].substring(0, 2).toUpperCase()
            return (parts[0][0] + parts[parts.length - 1][0]).toUpperCase()
        }

        Row {
            anchors.fill: parent
            anchors.margins: 12
            spacing: 11

            Item {
                width: 38; height: 38
                anchors.verticalCenter: parent.verticalCenter
                Rectangle {
                    anchors.fill: parent; radius: 19
                    color: accountPod.tones[accountPod.tone]
                    Text { anchors.centerIn: parent; text: accountPod.initials; color: Theme.primaryText; font.pixelSize: 13; font.weight: Font.DemiBold }
                }
                Rectangle {
                    anchors.right: parent.right; anchors.bottom: parent.bottom
                    width: 11; height: 11; radius: 6
                    color: appState && appState.cloudEnabled ? Theme.primary : "#8fa383"
                    border.width: 2; border.color: accountPod.color
                }
            }

            Column {
                anchors.verticalCenter: parent.verticalCenter
                spacing: 2
                width: parent.width - 38 - 11 - 20
                Text {
                    width: parent.width
                    text: accountPod.displayName !== "" ? accountPod.displayName.split("@")[0] : qsTr("Local workspace")
                    textFormat: Text.PlainText
                    color: Theme.sidebarText; font.pixelSize: 12; font.weight: Font.DemiBold
                    elide: Text.ElideRight
                }
                Text {
                    width: parent.width
                    text: appState && appState.cloudEnabled ? qsTr("CONNECTED · ") + (appState.cloudTeamName || "team") : qsTr("NO ACCOUNT")
                    textFormat: Text.PlainText
                    color: Theme.sidebarMuted; font.family: Theme.monoFamily; font.pixelSize: 9; font.letterSpacing: 0.4
                    elide: Text.ElideRight
                }
            }
        }

        MouseArea {
            id: accountMouse
            anchors.fill: parent
            hoverEnabled: true
            cursorShape: Qt.PointingHandCursor
            onClicked: if (appState) appState.setPage("User")
        }
    }
}
