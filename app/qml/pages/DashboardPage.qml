import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import theme 1.0
import "../components"

Flickable {
    id: root
    objectName: "overviewPage"
    property var bridge: typeof dashboardBridge !== "undefined" ? dashboardBridge : null
    readonly property bool cloud: !!appState && appState.cloudEnabled
    readonly property bool started: !!bridge && bridge.profiles > 0
    contentWidth: width
    contentHeight: content.implicitHeight + 56
    clip: true
    ScrollBar.vertical: ScrollBar { policy: ScrollBar.AsNeeded }

    component Step: RowLayout {
        id: step
        property bool done: false
        property string title: ""
        property string description: ""
        property string action: ""
        property string button: ""
        signal clicked()
        Layout.fillWidth: true; Layout.topMargin: 4; spacing: 14
        Rectangle {
            Layout.preferredWidth: 24; Layout.preferredHeight: 24; radius: 12
            color: step.done ? Theme.primary : "transparent"; border.width: step.done ? 0 : 1; border.color: Theme.sidebarMuted
            LineIcon { anchors.centerIn: parent; visible: step.done; name: "check"; size: 14; color: Theme.primaryText }
        }
        Column {
            Layout.fillWidth: true; spacing: 2
            Text { width: parent.width; text: step.title; color: Theme.sidebarText; font.pixelSize: 14; font.weight: Font.DemiBold; wrapMode: Text.WordWrap }
            Text { width: parent.width; text: step.description; color: Theme.sidebarText; opacity: 0.75; font.pixelSize: 12; wrapMode: Text.WordWrap }
        }
        PrimaryButton { objectName: step.button; visible: !step.done; text: step.action; onClicked: step.clicked() }
        Text { visible: step.done; text: qsTr("Done"); color: Theme.primary; font.pixelSize: 12; font.weight: Font.DemiBold }
    }
    component Counter: Rectangle {
        id: counter
        property string label: ""
        property int value: 0
        property string note: ""
        property string page: ""
        property bool alert: false
        Layout.fillWidth: true; Layout.preferredWidth: 1; Layout.preferredHeight: 92
        radius: Theme.radius
        color: counterHover.hovered ? Theme.input : Theme.card
        border.width: activeFocus ? 2 : 1
        border.color: activeFocus ? Theme.primaryInk : alert ? Theme.danger : Theme.border
        activeFocusOnTab: true
        Accessible.role: Accessible.Button
        Accessible.name: label + ": " + value + (note ? ", " + note : "")
        Keys.onSpacePressed: appState.setPage(page)
        HoverHandler { id: counterHover; cursorShape: Qt.PointingHandCursor }
        TapHandler { onTapped: appState.setPage(counter.page) }
        Column {
            x: 18; anchors.verticalCenter: parent.verticalCenter; spacing: 4
            Text { text: counter.label; color: Theme.muted; font.pixelSize: 13 }
            Row {
                spacing: 10
                Text { id: number; text: counter.value; color: counter.alert && counter.note === "" ? Theme.danger : Theme.text; font.pixelSize: 28; font.weight: Font.DemiBold }
                Text { anchors.baseline: number.baseline; text: counter.note; color: counter.alert ? Theme.danger : Theme.muted; font.pixelSize: 12 }
            }
        }
    }
    component Panel: Rectangle {
        id: panel
        property string title: ""
        property string action: ""
        property string page: ""
        property string empty: ""
        property alias model: list.model
        property int rows: 6
        Layout.fillWidth: true; Layout.preferredWidth: 1; Layout.alignment: Qt.AlignTop
        Layout.preferredHeight: 56 + (list.count ? Math.min(rows, list.count) * 54 : 84)
        radius: Theme.radius; color: Theme.card; border.color: Theme.border; clip: true
        Text { x: 18; y: 18; text: panel.title; color: Theme.text; font.pixelSize: 15; font.weight: Font.DemiBold }
        PrimaryButton { visible: panel.action !== ""; anchors.right: parent.right; anchors.rightMargin: 10; y: 10; height: 34; text: language.shown(panel.action, language.current); secondary: true; onClicked: appState.setPage(panel.page) }
        Text { visible: list.count === 0; x: 18; y: 62; width: parent.width - 36; text: panel.empty; color: Theme.muted; font.pixelSize: 13; wrapMode: Text.WordWrap }
        ListView {
            id: list
            x: 1; y: 55; width: parent.width - 2; height: parent.height - 56
            clip: true
            boundsBehavior: Flickable.StopAtBounds
            delegate: Item {
                width: ListView.view.width; height: 54
                Rectangle { width: parent.width; height: 1; color: Theme.borderSubtle }
                Rectangle { x: 18; width: 8; height: 8; radius: 4; anchors.verticalCenter: parent.verticalCenter; color: model.accent }
                Column {
                    x: 38; width: parent.width - 38 - Math.max(110, meta.implicitWidth + 30); anchors.verticalCenter: parent.verticalCenter; spacing: 2
                    Text { width: parent.width; textFormat: Text.PlainText; text: language.shown(model.title, language.current); color: Theme.text; font.pixelSize: 13; font.weight: Font.DemiBold; elide: Text.ElideRight }
                    Text { width: parent.width; textFormat: Text.PlainText; text: language.shown(model.desc, language.current); color: Theme.muted; font.pixelSize: 12; elide: Text.ElideRight }
                }
                Text { id: meta; anchors.right: parent.right; anchors.rightMargin: 18; anchors.verticalCenter: parent.verticalCenter; textFormat: Text.PlainText; text: model.seconds ? model.seconds + qsTr(" s") : model.type === "proxy" && model.meta === "Default" ? qsTr("Default") : model.meta; color: Theme.dim; font.pixelSize: 12 }
            }
        }
    }

    ColumnLayout {
        id: content
        x: 28; y: 24; width: parent.width - 56; spacing: 16

        RowLayout {
            Layout.fillWidth: true; spacing: 8
            PageHeader { Layout.fillWidth: true; height: 64; title: qsTr("Overview"); subtitle: root.cloud ? (appState.cloudTeamName || qsTr("No team")) + " · " + language.role(appState.cloudRole, language.current) : qsTr("What is running and what needs your attention") }
            PrimaryButton { visible: root.started; text: qsTr("Open profiles"); icon: "user"; secondary: true; onClicked: appState.setPage("Profiles") }
            PrimaryButton { visible: root.started; text: qsTr("New run"); icon: "play"; onClicked: { operationsBridge.clearSelection(); appState.setPage("ScenarioRuns") } }
        }

        Rectangle {
            objectName: "overviewStart"
            Layout.fillWidth: true; Layout.preferredHeight: startColumn.implicitHeight + 48
            // Until the first profile has something to work with; people with several profiles know the way.
            visible: !root.cloud && !!root.bridge && (root.bridge.profiles === 0 || root.bridge.profiles <= 2 && root.bridge.proxies === 0)
            radius: Theme.radius; color: Theme.sidebar
            ColumnLayout {
                id: startColumn
                x: 26; y: 24; width: parent.width - 52; spacing: 10
                Text { text: qsTr("First steps"); color: Theme.sidebarText; font.pixelSize: 22; font.weight: Font.DemiBold }
                Step { objectName: "stepProfile"; done: !!root.bridge && root.bridge.profiles > 0; title: qsTr("Create a profile"); description: qsTr("A separate browser for one account: its own cookies and fingerprint."); action: qsTr("Create"); onClicked: { appState.setPage("Profiles"); profilesBridge.createProfile("") } }
                Step { objectName: "stepProxy"; done: !!root.bridge && root.bridge.proxies > 0; title: qsTr("Add a proxy"); description: qsTr("Then sites see the address of the proxy. The language and time zone follow it."); action: qsTr("Add"); onClicked: appState.setPage("Proxies") }
                Step { objectName: "stepDemo"; done: false; button: "dashboardDemoButton"; title: qsTr("See a task done for you"); description: qsTr("The example reads a table from a built-in page and saves it for Excel."); action: qsTr("Try the demo"); onClicked: aiBridge.openStarterDemo() }
            }
        }

        ColumnLayout {
            objectName: "overviewWays"
            Layout.fillWidth: true; spacing: 10
            visible: !root.cloud && !!root.bridge && !root.bridge.automated
            Text { Layout.fillWidth: true; Layout.topMargin: 4; text: qsTr("Automate your own site, without code"); color: Theme.text; font.pixelSize: 17; font.weight: Font.DemiBold; wrapMode: Text.WordWrap }
            RowLayout {
                Layout.fillWidth: true; spacing: 12
                ChoiceCard { objectName: "wayReady"; Layout.preferredWidth: 1; Layout.fillHeight: true; icon: "globe"; title: qsTr("Take a ready one"); description: qsTr("A price, stock, a table for Excel. Enter the address of your page."); onClicked: appState.setPage("Marketplace") }
                ChoiceCard { objectName: "wayRecord"; Layout.preferredWidth: 1; Layout.fillHeight: true; icon: "plus"; title: qsTr("Show it with the mouse"); description: qsTr("Do it once in the browser. Your actions become steps."); onClicked: appState.setPage("ScenarioRecord") }
                ChoiceCard { objectName: "wayWords"; Layout.preferredWidth: 1; Layout.fillHeight: true; icon: "zap"; title: qsTr("Describe it in words"); description: qsTr("AI does it and saves the steps. You need a key of an AI provider."); onClicked: appState.setPage("ScenarioAI") }
            }
        }

        RowLayout {
            Layout.fillWidth: true; spacing: 12
            Counter { label: qsTr("Profiles"); value: root.bridge ? root.bridge.profiles : 0; note: root.bridge && root.bridge.locked > 0 ? root.bridge.locked + qsTr(" locked") : ""; page: "Profiles" }
            Counter { label: qsTr("Open now"); value: root.bridge ? root.bridge.running : 0; page: "Profiles" }
            Counter { label: qsTr("Failed runs"); value: root.bridge ? root.bridge.failedRuns : 0; alert: value > 0; page: "ScenarioRuns" }
            Counter { label: qsTr("Proxies"); value: root.bridge ? root.bridge.proxies : 0; note: root.bridge && root.bridge.failedProxies > 0 ? root.bridge.failedProxies + qsTr(" not working") : ""; alert: !!root.bridge && root.bridge.failedProxies > 0; page: "Proxies" }
        }

        RowLayout {
            Layout.fillWidth: true; spacing: 12
            Panel { objectName: "overviewIssues"; title: qsTr("Needs attention"); model: root.bridge ? root.bridge.issuesModel : null; empty: qsTr("Nothing. No failed runs, no failed proxy checks and no profiles with a common IP.") }
            Panel { objectName: "overviewRuns"; title: qsTr("Recent runs"); action: "All runs"; page: "ScenarioRuns"; model: root.bridge ? root.bridge.operatorModel : null; empty: qsTr("Runs of your scenarios will appear here.") }
        }
        Panel { objectName: "overviewTeam"; visible: root.cloud; title: qsTr("Team activity"); model: root.bridge ? root.bridge.activityModel : null; empty: qsTr("No team activity yet.") }
    }
}
