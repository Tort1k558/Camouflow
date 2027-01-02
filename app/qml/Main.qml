import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import theme 1.0
import "components"
import "pages"

ApplicationWindow {
    id: root
    width: 1460
    height: 900
    minimumWidth: 1180
    minimumHeight: 600  // Full HD at 150 percent leaves 672 with the taskbar
    visible: true
    title: qsTr("CamouFlow ") + (typeof appVersion !== "undefined" ? appVersion : "")
    color: Theme.background
    font.family: Theme.fontFamily
    palette.window: Theme.background
    palette.windowText: Theme.text
    palette.base: Theme.input
    palette.alternateBase: Theme.subtle
    palette.text: Theme.text
    palette.button: Theme.card
    palette.buttonText: Theme.text
    palette.highlight: Theme.primary
    palette.highlightedText: Theme.primaryText
    palette.mid: Theme.border
    palette.dark: Theme.muted
    palette.light: Theme.card
    palette.toolTipBase: Theme.sidebar
    palette.toolTipText: Theme.sidebarText
    palette.placeholderText: Theme.dim

    onClosing: function(event) {
        if (closeQuestion.visible || updateBridge.stage === "Restarting" || !operationsBridge.asksBeforeClosing()) return
        event.accepted = false
        closeQuestion.open()
    }
    TableDialog { id: tableDialog }
    WorkspaceDialog {
        id: closeQuestion
        objectName: "closeQuestion"
        anchors.centerIn: Overlay.overlay
        width: Math.min(480, root.width - 48)
        padding: 24
        closePolicy: Popup.CloseOnEscape
        contentItem: Column {
            spacing: 14
            Text { width: parent.width; text: qsTr("Tasks are repeating"); color: Theme.text; font.pixelSize: 22; font.weight: Font.Medium; wrapMode: Text.WordWrap }
            Text { width: parent.width; text: qsTr("They run only while CamouFlow is open. Minimize it, and they go on. If you close it, they continue at the next start."); color: Theme.muted; wrapMode: Text.WordWrap; font.pixelSize: 13 }
        }
        footer: DialogActions {
            acceptText: qsTr("Minimize")
            cancelText: qsTr("Close CamouFlow")
            onAccepted: { closeQuestion.close(); root.showMinimized() }
            onRejected: root.close()
        }
    }
    Connections {
        target: operationsBridge
        function onTableReady(table) { tableDialog.show(table) }
        function onPythonApprovalRequested(code) {
            pythonApproval.filesOnly = code.startsWith("FILES\n")
            pythonReview.text = pythonApproval.filesOnly ? language.lines(code.slice(6), language.current) : code
            pythonApproval.open()
        }
    }
    WorkspaceDialog {
        id: pythonApproval
        property bool filesOnly: false
        title: filesOnly ? qsTr("This scenario takes data from this computer") : qsTr("Review Python before running")
        width: Math.min(920, root.width - 80)
        height: Math.min(filesOnly ? 340 : 660, root.height - 80)
        anchors.centerIn: Overlay.overlay
        standardButtons: Dialog.Ok | Dialog.Cancel
        onAccepted: operationsBridge.approvePython(true)
        onRejected: operationsBridge.approvePython(false)
        contentItem: ColumnLayout {
            spacing: 12
            Label {
                Layout.fillWidth: true
                wrapMode: Text.WordWrap
                text: pythonApproval.filesOnly ? qsTr("Another person may have written this scenario. Cookies are ready sign-ins: whoever has them is in your accounts. Approve it only if you understand every line and trust the author. You will not be asked again until the scenario changes.") : qsTr("Python runs with your computer permissions, including files and network access. Only approve code you trust. Approval applies to this exact scenario version and its nested scripts on this computer. OK adds jobs to the queue; it does not bypass queue controls.")
            }
            ScrollView {
                Layout.fillWidth: true
                Layout.fillHeight: true
                TextArea { id: pythonReview; readOnly: true; font.family: "Consolas"; wrapMode: pythonApproval.filesOnly ? TextEdit.Wrap : TextEdit.NoWrap; selectByMouse: true }
            }
        }
    }

    Rectangle {
        anchors.fill: parent
        color: Theme.background
        RowLayout {
            anchors.fill: parent
            spacing: 0
            Sidebar { Layout.preferredWidth: Theme.sidebarWidth; Layout.fillHeight: true }
            Rectangle {
                Layout.fillWidth: true
                Layout.fillHeight: true
                color: Theme.background
                Rectangle {
                    id: workspaceBar
                    anchors.left: parent.left; anchors.right: parent.right; anchors.top: parent.top
                    height: 62
                    color: Theme.input
                    Rectangle { anchors.bottom: parent.bottom; width: parent.width; height: 1; color: Theme.border }
                    Rectangle { visible: downloadBridge.active; anchors.bottom: parent.bottom; height: 3; width: parent.width * downloadBridge.percent / 100; color: Theme.primaryLight }
                    Text {
                        objectName: "engineDownload"
                        visible: downloadBridge.active
                        anchors.horizontalCenter: parent.horizontalCenter; anchors.verticalCenter: parent.verticalCenter
                        textFormat: Text.PlainText; text: language.shown(downloadBridge.text, language.current); color: Theme.text; font.pixelSize: 12; font.weight: Font.DemiBold
                        Accessible.role: Accessible.StaticText; Accessible.name: text
                    }
                    Row {
                        anchors.left: parent.left; anchors.leftMargin: 30; anchors.verticalCenter: parent.verticalCenter
                        spacing: 12
                        Text { text: qsTr("WORKSPACE"); font.family: Theme.monoFamily; font.pixelSize: 10; font.letterSpacing: 1.2; color: Theme.dim }
                        Text { text: "/"; color: Theme.border }
                        Text { text: appState ? (appState.currentPage === "ScenarioRuns" ? qsTr("Scenarios / Runs") : appState.currentPage === "ScenarioRecord" ? qsTr("Scenarios / Record") : appState.currentPage === "ScenarioAI" ? qsTr("AI workspace") : ({"Dashboard": qsTr("Overview"), "Browser": qsTr("Browser engines"), "Marketplace": qsTr("Scenario market"), "Logs": qsTr("Activity log"), "User": qsTr("Account")})[appState.currentPage] || language.shown(appState.currentPage, language.current)) : qsTr("Overview"); color: Theme.text; font.pixelSize: 12 }
                    }
                    Row {
                        anchors.right: parent.right; anchors.rightMargin: 28; anchors.verticalCenter: parent.verticalCenter
                        spacing: 9
                        PrimaryButton { objectName: "updateButton"; visible: updateBridge.available; height: 34; text: qsTr("Update to ") + updateBridge.version; icon: "refresh"; anchors.verticalCenter: parent.verticalCenter; onClicked: updateDialog.open() }
                        Item { visible: updateBridge.available; width: 8; height: 1 }
                        Rectangle { width: 6; height: 6; radius: 3; color: Theme.success; anchors.verticalCenter: parent.verticalCenter }
                        Text { anchors.verticalCenter: parent.verticalCenter; textFormat: Text.PlainText; text: appState && appState.cloudEnabled ? (appState.cloudTeamName || qsTr("Team workspace")) : qsTr("This computer"); font.pixelSize: 11; color: Theme.muted }
                    }
                }
                Loader {
                    id: pageLoader
                    anchors.fill: parent
                    anchors.topMargin: workspaceBar.height
                    objectName: "pageLoader"
                    visible: appState.currentPage !== "ScenarioAI"
                    sourceComponent: {
                        if (!appState) return dashboardPage
                        if (appState.currentPage === "User") return userPage
                        if (appState.currentPage === "Profiles") return profilesPage
                        if (appState.currentPage === "Browser") return browserPage
                        if (appState.currentPage === "Proxies") return proxiesPage
                        if (appState.currentPage === "Extensions") return extensionsPage
                        if (appState.currentPage === "Marketplace") return marketplacePage
                        if (appState.currentPage === "Tasks") return tasksPage
                        if (appState.currentPage === "Assignments") return assignmentsPage
                        if (appState.currentPage === "ScenarioAI") return null
                        if (appState.currentPage === "Scenarios" || appState.currentPage === "ScenarioRuns" || appState.currentPage === "ScenarioRecord") return scenariosPage
                        if (appState.currentPage === "Logs") return logsPage
                        if (appState.currentPage === "Settings") return settingsPage
                        return dashboardPage
                    }
                }
                Loader {
                    id: aiPageLoader
                    anchors.fill: parent
                    anchors.topMargin: workspaceBar.height
                    property bool visited: appState.currentPage === "ScenarioAI"
                    active: visited
                    visible: appState.currentPage === "ScenarioAI"
                    sourceComponent: aiPage
                    Connections { target: appState; function onCurrentPageChanged() { if (appState.currentPage === "ScenarioAI") aiPageLoader.visited = true } }
                }
            }
        }
    }

    WelcomeDialog {}
    Component { id: tasksPage; TasksPage {} }
    Component { id: assignmentsPage; AssignmentsPage {} }

    Rectangle {
        id: appToast
        objectName: "appToast"
        parent: Overlay.overlay
        z: 100
        property string text: ""
        visible: text !== ""
        // In the empty middle of the top strip: at the bottom right it covered Install and the buttons of windows.
        anchors.top: parent.top
        anchors.topMargin: 8
        x: Math.max(18, Math.round(updateBridge.available && parent.width < 1300 ? 240 : 228 + (parent.width - 228 - width) / 2))  // Update to ... stands in the strip, too
        width: Math.min(440, parent.width - 36)
        height: Math.max(40, toastText.implicitHeight + 20)
        radius: 10
        color: "#222e25"

        Row {
            id: toastRow
            width: parent.width - 30
            anchors.centerIn: parent
            spacing: 9
            Rectangle { width: 7; height: 7; radius: 4; color: "#d1f366"; anchors.verticalCenter: parent.verticalCenter }
            Text {
                id: toastText
                textFormat: Text.PlainText
                text: appToast.text
                color: "#edf4e6"
                font.pixelSize: 12
                wrapMode: Text.WordWrap
                width: parent.width - 16
            }
        }

        Timer { id: toastTimer; interval: 4000; onTriggered: appToast.text = "" }

        Connections {
            target: appState
            function onMessageChanged() {
                if (appState && appState.message !== "") {
                    appToast.text = language.shown(appState.message, language.current)
                    toastTimer.restart()
                }
            }
        }
    }

    Component { id: dashboardPage; DashboardPage {} }
    Component { id: userPage; UserPage {} }
    Component { id: profilesPage; ProfilesPage {} }
    Component { id: browserPage; BrowserPage {} }
    Component { id: proxiesPage; ProxiesPage {} }
    Component { id: extensionsPage; ExtensionsPage {} }
    UpdateDialog { id: updateDialog }
    Component { id: marketplacePage; MarketplacePage {} }
    Component { id: scenariosPage; ScenariosWorkspacePage {} }
    Component { id: aiPage; AIAssistantPanel {} }
    Component { id: logsPage; LogsPage {} }
    Component { id: settingsPage; SettingsPage {} }
    SharedIpDialog {}  // a profile may be waiting for the answer while another page is shown
    ProxyTroubleDialog {}
}
