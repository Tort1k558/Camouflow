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
        PrimaryButton { visible: panel.action !== ""; anchors.right: parent.right; anchors.rightMargin: 10; y: 10; height: 34; text: panel.action; secondary: true; onClicked: appState.setPage(panel.page) }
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
                    x: 38; width: parent.width - 38 - 110; anchors.verticalCenter: parent.verticalCenter; spacing: 2
                    Text { width: parent.width; textFormat: Text.PlainText; text: model.title; color: Theme.text; font.pixelSize: 13; font.weight: Font.DemiBold; elide: Text.ElideRight }
                    Text { width: parent.width; textFormat: Text.PlainText; text: model.desc; color: Theme.muted; font.pixelSize: 12; elide: Text.ElideRight }
                }
                Text { anchors.right: parent.right; anchors.rightMargin: 18; anchors.verticalCenter: parent.verticalCenter; textFormat: Text.PlainText; text: model.meta; color: Theme.dim; font.pixelSize: 12 }
            }
        }
    }

    ColumnLayout {
        id: content
        x: 28; y: 24; width: parent.width - 56; spacing: 16

        RowLayout {
            Layout.fillWidth: true; spacing: 8
            PageHeader { Layout.fillWidth: true; height: 64; title: "Overview"; subtitle: root.cloud ? root.bridge.operatorSummary : "What is running and what needs your attention" }
            PrimaryButton { visible: root.started; text: "Open profiles"; icon: "user"; secondary: true; onClicked: appState.setPage("Profiles") }
            PrimaryButton { visible: root.started; text: "New run"; icon: "play"; onClicked: { operationsBridge.clearSelection(); appState.setPage("ScenarioRuns") } }
        }

        Rectangle {
            objectName: "overviewStart"
            Layout.fillWidth: true; Layout.preferredHeight: startColumn.implicitHeight + 48
            visible: !root.started && !root.cloud
            radius: Theme.radius; color: Theme.sidebar
            ColumnLayout {
                id: startColumn
                x: 26; y: 24; width: parent.width - 52; spacing: 10
                Text { text: "See it work in a minute"; color: Theme.sidebarText; font.pixelSize: 22; font.weight: Font.DemiBold }
                Text { Layout.fillWidth: true; text: "The demo creates a profile and a ready scenario that saves a sample table to a file. No accounts and no network access."; color: Theme.sidebarText; opacity: 0.8; font.pixelSize: 13; wrapMode: Text.WordWrap }
                RowLayout {
                    Layout.topMargin: 6; spacing: 8
                    PrimaryButton { objectName: "dashboardDemoButton"; text: "Try the demo"; icon: "play"; onClicked: aiBridge.openStarterDemo() }
                    PrimaryButton { text: "Create my own profile"; secondary: true; onClicked: appState.setPage("Profiles") }
                }
            }
        }

        RowLayout {
            Layout.fillWidth: true; spacing: 12
            Counter { label: "Profiles"; value: root.bridge ? root.bridge.profiles : 0; note: root.bridge && root.bridge.locked > 0 ? root.bridge.locked + " locked" : ""; page: "Profiles" }
            Counter { label: "Open now"; value: root.bridge ? root.bridge.running : 0; page: "Profiles" }
            Counter { label: "Failed runs"; value: root.bridge ? root.bridge.failedRuns : 0; alert: value > 0; page: "ScenarioRuns" }
            Counter { label: "Proxies"; value: root.bridge ? root.bridge.proxies : 0; note: root.bridge && root.bridge.failedProxies > 0 ? root.bridge.failedProxies + " not working" : ""; alert: !!root.bridge && root.bridge.failedProxies > 0; page: "Proxies" }
        }

        RowLayout {
            Layout.fillWidth: true; spacing: 12
            Panel { objectName: "overviewIssues"; title: "Needs attention"; model: root.bridge ? root.bridge.issuesModel : null; empty: "Nothing. No failed runs and no failed proxy checks." }
            Panel { objectName: "overviewRuns"; title: "Recent runs"; action: "All runs"; page: "ScenarioRuns"; model: root.bridge ? root.bridge.operatorModel : null; empty: "Runs of your scenarios will appear here." }
        }
        Panel { objectName: "overviewTeam"; visible: root.cloud; title: "Team activity"; model: root.bridge ? root.bridge.activityModel : null; empty: "No team activity yet." }
    }
}
