import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import theme 1.0
import "../components"

Item {
    id: root
    objectName: "marketplacePage"
    property bool showJson: false
    Component.onCompleted: scenariosBridge.ensureMarketLoaded()
    Column {
            anchors.fill: parent
            anchors.margins: 28
            spacing: 16

            RowLayout {
                width: parent.width
                height: 72
                PageHeader { height: 72; title: qsTr("Scenario market"); subtitle: qsTr("Read what a scenario does before installing it. Destination: ") + (appState.cloudEnabled ? (appState.cloudTeamName || qsTr("current team")) : qsTr("this computer")); Layout.fillWidth: true }
                PrimaryButton { Layout.preferredWidth: 108; text: scenariosBridge.marketLoading ? qsTr("Loading...") : qsTr("Refresh"); enabled: !scenariosBridge.marketLoading; icon: "refresh"; secondary: true; onClicked: scenariosBridge.refreshMarket() }
                PrimaryButton { Layout.preferredWidth: 132; text: qsTr("My scenarios"); secondary: true; onClicked: appState.setPage("Scenarios") }
            }

            RowLayout {
                width: parent.width
                height: 44
                spacing: 12
                SearchBox { id: marketSearch; Layout.fillWidth: true; text: scenariosBridge.marketQuery; placeholder: qsTr("Search scenarios, tags, category..."); Keys.onReturnPressed: scenariosBridge.searchMarket(text) }
                PrimaryButton { Layout.preferredWidth: 96; text: qsTr("Search"); icon: "search"; onClicked: scenariosBridge.searchMarket(marketSearch.text) }
                PrimaryButton { Layout.preferredWidth: 96; text: qsTr("Popular"); secondary: scenariosBridge.marketSort !== "popular"; onClicked: scenariosBridge.setMarketSort("popular") }
                PrimaryButton { Layout.preferredWidth: 76; text: qsTr("New"); secondary: scenariosBridge.marketSort !== "new"; onClicked: scenariosBridge.setMarketSort("new") }
            }

            ListView {
                width: parent.width
                height: 38
                orientation: ListView.Horizontal
                spacing: 8
                clip: true
                model: scenariosBridge.marketCategoriesModel
                delegate: PrimaryButton {
                    width: Math.max(74, implicitWidth)
                    text: language.shown(model.name, language.current)
                    secondary: !model.selected
                    onClicked: scenariosBridge.setMarketCategory(model.name)
                }
            }

            RowLayout {
                width: parent.width
                height: parent.height - y
                spacing: 16

                ListView {
                    id: marketList
                    Layout.preferredWidth: parent.width * 0.48
                    Layout.fillHeight: true
                    model: scenariosBridge.marketModel
                    BusyIndicator { anchors.centerIn: parent; running: scenariosBridge.marketLoading; visible: running }
                    ScrollBar.vertical: ScrollBar {}
                    EmptyState { anchors.centerIn: parent; width: parent.width - 40; visible: marketList.count === 0 && !scenariosBridge.marketLoading; icon: "workflow"; title: qsTr("No scenarios to show"); description: qsTr("Try another search or refresh the catalog.") }
                    spacing: 10
                    clip: true
                    delegate: Rectangle {
                        width: ListView.view.width
                        height: Math.max(120, marketInfo.implicitHeight + 32)
                        radius: 15
                        color: model.selected ? Theme.selection : Theme.card
                        border.color: model.selected ? Theme.primary : Theme.border

                        MouseArea {
                            anchors.fill: parent
                            cursorShape: Qt.PointingHandCursor
                            onClicked: scenariosBridge.selectMarketScenario(model.id)
                        }

                        Column {
                            id: marketInfo
                            anchors.left: parent.left
                            anchors.leftMargin: 14
                            anchors.right: installBtn.left
                            anchors.rightMargin: 12
                            anchors.verticalCenter: parent.verticalCenter
                            spacing: 6
                            Text { textFormat: Text.PlainText; text: language.scenario(model.title, language.current); color: Theme.text; font.pixelSize: 14; font.weight: Font.DemiBold; elide: Text.ElideRight; width: parent.width }
                            Text { textFormat: Text.PlainText; text: language.scenario(model.description, language.current) || qsTr("No description"); color: Theme.muted; font.pixelSize: 12; elide: Text.ElideRight; width: parent.width }
                            Flow {
                                width: parent.width
                                spacing: 8
                                Text { textFormat: Text.PlainText; text: language.shown(model.category, language.current); color: Theme.primaryLight; font.pixelSize: 11; font.weight: Font.DemiBold }
                                Text { textFormat: Text.PlainText; text: language.counted(model.steps, "step", language.current); color: Theme.dim; font.pixelSize: 11 }
                                Text { visible: model.downloads > 0; textFormat: Text.PlainText; text: language.counted(model.downloads, "download", language.current); color: Theme.dim; font.pixelSize: 11 }
                            }
                            Text { textFormat: Text.PlainText; text: model.tags; visible: model.tags !== "" && (language.current === "en" || /[а-яё]/i.test(model.tags));  // English words under a Russian text explain nothing
                                color: Theme.dim; font.pixelSize: 11; elide: Text.ElideRight; width: parent.width }
                        }

                        PrimaryButton {
                            id: installBtn
                            anchors.right: parent.right
                            anchors.rightMargin: 12
                            anchors.verticalCenter: parent.verticalCenter
                            width: 86
                            enabled: !scenariosBridge.marketLoading
                            text: qsTr("View")
                            secondary: true
                            tooltip: qsTr("See the steps before installing")
                            onClicked: scenariosBridge.selectMarketScenario(model.id)
                        }
                    }
                }

                Rectangle {
                    Layout.fillWidth: true
                    Layout.fillHeight: true
                    radius: 16
                    color: Theme.card
                    border.color: Theme.border

                    Column {
                        anchors.fill: parent
                        anchors.margins: 16
                        spacing: 12
                        Text { textFormat: Text.PlainText; text: language.scenario(scenariosBridge.selectedMarketTitle, language.current) || qsTr("Nothing selected"); color: Theme.text; font.pixelSize: 20; font.weight: Font.DemiBold; elide: Text.ElideRight; width: parent.width }
                        Text { visible: scenariosBridge.selectedMarketTitle !== ""; textFormat: Text.PlainText; text: language.shown(scenariosBridge.selectedMarketMeta, language.current); color: Theme.primaryLight; font.pixelSize: 12; font.weight: Font.DemiBold; elide: Text.ElideRight; width: parent.width }
                        Text { textFormat: Text.PlainText; text: language.scenario(scenariosBridge.selectedMarketDescription, language.current) || qsTr("Choose a scenario on the left to see what it does."); color: Theme.muted; font.pixelSize: 13; wrapMode: Text.Wrap; maximumLineCount: 3; elide: Text.ElideRight; width: parent.width }
                        Column {
                            width: parent.width; spacing: 4
                            visible: scenariosBridge.selectedMarketWarnings.length > 0
                            Repeater {
                                model: scenariosBridge.selectedMarketWarnings
                                delegate: Text { required property string modelData; text: "\u2022 " + language.shown(modelData, language.current); color: Theme.warning; font.pixelSize: 12; font.weight: Font.DemiBold }
                            }
                        }
                        RowLayout {
                            width: parent.width
                            visible: scenariosBridge.selectedMarketTitle !== ""
                            Text { Layout.fillWidth: true; text: qsTr("What it does"); color: Theme.text; font.pixelSize: 13; font.weight: Font.DemiBold }
                            PrimaryButton { Layout.preferredHeight: 30; text: root.showJson ? qsTr("Show steps") : qsTr("Show JSON"); secondary: true; onClicked: root.showJson = !root.showJson }
                        }
                        ListView {
                            objectName: "marketSteps"
                            visible: !root.showJson
                            width: parent.width; height: parent.height - y - 50
                            clip: true; spacing: 8
                            model: scenariosBridge.selectedMarketSteps
                            ScrollBar.vertical: ScrollBar {}
                            delegate: Rectangle {
                                id: marketStep
                                required property var modelData
                                width: ListView.view.width; height: stepText.implicitHeight + 20
                                radius: Theme.radiusSm; color: Theme.subtle
                                Row {
                                    x: 12; y: 10; width: parent.width - 24; spacing: 12
                                    Text { width: 18; text: marketStep.modelData.number; color: Theme.primaryLight; font.pixelSize: 12; font.weight: Font.DemiBold }
                                    Column {
                                        id: stepText
                                        width: parent.width - 30; spacing: 3
                                        Text { textFormat: Text.PlainText; text: language.shown(marketStep.modelData.title, language.current); color: Theme.text; font.pixelSize: 13; font.weight: Font.DemiBold }
                                        Text { width: parent.width; visible: text !== ""; textFormat: Text.PlainText; text: marketStep.modelData.detail; color: Theme.muted; font.pixelSize: 12; wrapMode: Text.WrapAnywhere; maximumLineCount: 8; elide: Text.ElideRight }
                                    }
                                }
                            }
                        }
                        Rectangle {
                            visible: root.showJson
                            width: parent.width
                            height: parent.height - y - 50
                            radius: 12
                            color: Theme.subtle
                            border.color: Theme.border
                            ScrollView {
                                anchors.fill: parent
                                anchors.margins: 10
                                TextArea {
                                    text: scenariosBridge.selectedMarketStepsJson
                                    readOnly: true
                                    color: Theme.muted
                                    font.family: Theme.monoFamily
                                    font.pixelSize: 11
                                    wrapMode: TextArea.Wrap
                                    background: Item {}
                                }
                            }
                        }
                        PrimaryButton {
                            width: 150
                            objectName: "marketInstall"
                            readonly property string ready: scenariosBridge.selectedMarketInstalled
                            text: scenariosBridge.marketInstalling ? qsTr("Installing…") : ready ? qsTr("Open the task") : qsTr("Install")
                            enabled: !scenariosBridge.marketInstalling && (ready !== "" || !scenariosBridge.marketLoading && scenariosBridge.selectedMarketTitle !== "")
                            icon: ready ? "play" : "plus"
                            onClicked: {
                                if (!ready) { scenariosBridge.installMarketScenario(""); return }
                                tasksBridge.select(ready)
                                appState.setPage("Tasks")
                            }
                        }
                    }
                }
            }
        }
}
