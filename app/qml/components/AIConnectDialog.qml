import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import theme 1.0

WorkspaceDialog {
    id: root
    objectName: "aiConnectDialog"
    readonly property var chosen: aiConnectBridge.providers[provider.currentIndex] || ({name: "", url: "", keys: ""})
    readonly property bool other: chosen.name === ""
    readonly property string address: other ? otherUrl.text : chosen.url
    readonly property bool needsKey: chosen.keys !== ""
    property string model: ""
    readonly property var shown: aiConnectBridge.models.filter(function(name) { return name.toLowerCase().indexOf(filter.text.trim().toLowerCase()) >= 0 })
    function openNew() { provider.currentIndex = 0; key.text = ""; otherUrl.text = ""; restart(); open() }
    function restart() { filter.text = ""; model = ""; aiConnectBridge.clear() }
    modal: true
    width: Math.min(600, Overlay.overlay.width - 80)
    height: Math.min(620, Overlay.overlay.height - 24)
    anchors.centerIn: Overlay.overlay
    padding: 26
    closePolicy: Popup.CloseOnEscape
    background: Rectangle { color: Theme.card; radius: Theme.radiusLg; border.color: Theme.border }
    onClosed: { key.text = ""; aiConnectBridge.clear() }
    Connections {
        target: aiConnectBridge
        function onChanged() { if (root.model === "" && aiConnectBridge.models.length > 0) root.model = aiConnectBridge.models[0] }
        function onConnected() { settingsBridge.refresh(); aiBridge.refresh(); appState.notify(qsTr("AI is connected")); root.close() }
    }
    contentItem: ColumnLayout {
        spacing: 12
        Text { Layout.fillWidth: true; text: qsTr("Connect AI"); color: Theme.text; font.pixelSize: 20; font.weight: Font.DemiBold }
        Text { Layout.fillWidth: true; wrapMode: Text.WordWrap; color: Theme.muted; font.pixelSize: 13; lineHeight: 1.25; text: qsTr("The program works with the AI provider that you choose. The provider may charge for requests. OpenRouter also has free models, with the word free in the name.") }
        RowLayout {
            Layout.fillWidth: true; spacing: 10
            PlainComboBox {
                id: provider; objectName: "aiConnectProvider"; Layout.fillWidth: true; Layout.preferredHeight: 40; plain: true; enabled: !aiConnectBridge.busy
                model: aiConnectBridge.providers.map(function(row) { return row.name === "" ? qsTr("Another address") : row.name })
                onActivated: { key.text = ""; root.restart() }
            }
            PrimaryButton { objectName: "aiConnectKeys"; visible: root.needsKey; secondary: true; icon: "globe"; text: qsTr("Get a key"); onClicked: aiConnectBridge.openKeys(provider.currentIndex) }
        }
        FormField { id: otherUrl; objectName: "aiConnectUrl"; visible: root.other; Layout.fillWidth: true; label: qsTr("Address of the API"); placeholder: "https://example.com/v1"; onTextChanged: root.restart() }
        FormField { id: key; objectName: "aiConnectKey"; visible: root.needsKey || root.other; Layout.fillWidth: true; label: qsTr("Key of the provider, stays on this computer"); placeholder: "sk-…"; echoMode: TextInput.Password; onTextChanged: root.restart() }
        Text { Layout.fillWidth: true; visible: !root.needsKey && !root.other; wrapMode: Text.WordWrap; color: Theme.muted; font.pixelSize: 13; text: qsTr("Ollama runs a model on this computer, without a key. Start it first.") }
        ColumnLayout {
            Layout.fillWidth: true; Layout.fillHeight: true; spacing: 6; visible: aiConnectBridge.models.length > 0
            FormField { id: filter; objectName: "aiConnectFilter"; Layout.fillWidth: true; label: qsTr("Model"); placeholder: qsTr("Search by name") }
            Rectangle {
                Layout.fillWidth: true; Layout.fillHeight: true; Layout.minimumHeight: 70; radius: Theme.radiusSm; color: Theme.input; border.color: Theme.border
                ListView {
                    objectName: "aiConnectModels"; anchors.fill: parent; anchors.margins: 1; clip: true; model: root.shown; ScrollBar.vertical: ScrollBar {}
                    delegate: Rectangle {
                        required property string modelData
                        width: ListView.view.width; height: 32; radius: Theme.radiusSm
                        color: modelData === root.model ? Theme.selection : area.containsMouse ? Theme.subtle : "transparent"
                        Text { anchors.verticalCenter: parent.verticalCenter; x: 12; width: parent.width - 24; textFormat: Text.PlainText; text: modelData; color: Theme.text; font.pixelSize: 13; font.weight: modelData === root.model ? Font.DemiBold : Font.Normal; elide: Text.ElideRight }
                        MouseArea { id: area; anchors.fill: parent; hoverEnabled: true; onClicked: root.model = modelData }
                    }
                }
            }
        }
        Item { Layout.fillHeight: true; visible: aiConnectBridge.models.length === 0 }
        Text { objectName: "aiConnectError"; Layout.fillWidth: true; visible: text !== ""; wrapMode: Text.WordWrap; textFormat: Text.PlainText; text: language.shown(aiConnectBridge.error, language.current); color: Theme.danger; font.pixelSize: 13 }
        Text { Layout.fillWidth: true; wrapMode: Text.WordWrap; color: Theme.dim; font.pixelSize: 11; text: qsTr("While a task runs, the provider gets the text and addresses of the pages. What you type into forms is not sent.") }
        RowLayout {
            Layout.fillWidth: true; spacing: 10
            BusyIndicator { implicitWidth: 28; implicitHeight: 28; running: aiConnectBridge.busy; visible: running }
            Text { Layout.fillWidth: true; text: aiConnectBridge.busy ? (aiConnectBridge.models.length ? qsTr("The model is answering a test question…") : qsTr("Asking the provider…")) : ""; color: Theme.muted; font.pixelSize: 12 }
            PrimaryButton { text: qsTr("Cancel"); secondary: true; onClicked: root.close() }
            PrimaryButton {
                objectName: "aiConnectGo"
                text: aiConnectBridge.models.length ? qsTr("Connect") : qsTr("Next")
                enabled: !aiConnectBridge.busy && root.address.trim() !== "" && (!root.needsKey || key.text.trim() !== "") && (aiConnectBridge.models.length === 0 || root.model !== "")
                onClicked: aiConnectBridge.models.length ? aiConnectBridge.connectTo(root.address, key.text, root.model) : aiConnectBridge.findModels(root.address, key.text)
            }
        }
    }
}
