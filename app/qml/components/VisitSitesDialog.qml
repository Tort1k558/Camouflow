import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import theme 1.0

WorkspaceDialog {
    id: root
    objectName: "visitDialog"
    property var names: []
    property string error: ""
    readonly property var paces: ["quick", "normal", "slow"]
    readonly property int minutes: operationsBridge.visitMinutes(sites.text, paces[pace.currentIndex])
    function openFor(selection) { names = selection.slice(); error = ""; open() }
    modal: true
    width: Math.min(560, Overlay.overlay.width - 80)
    height: Math.min(body.implicitHeight + 48, Overlay.overlay.height - 60)
    anchors.centerIn: Overlay.overlay
    padding: 0
    closePolicy: Popup.CloseOnEscape
    background: Rectangle { color: Theme.card; radius: Theme.radiusLg; border.color: Theme.border }
    contentItem: ColumnLayout {
        id: body
        anchors.fill: parent; anchors.margins: 24; spacing: 12
        Text { Layout.fillWidth: true; text: qsTr("Warm up: visit sites"); color: Theme.text; font.pixelSize: 20; font.weight: Font.DemiBold }
        Text { Layout.fillWidth: true; wrapMode: Text.WordWrap; color: Theme.muted; font.pixelSize: 13; lineHeight: 1.25; text: qsTr("A new profile has no cookies and no history. Every selected profile opens these sites in its own order, scrolls and reads for a while. Nothing is clicked or written.") }
        Rectangle {
            Layout.fillWidth: true; Layout.fillHeight: true; Layout.preferredHeight: 170; Layout.maximumHeight: 170; Layout.minimumHeight: 56  // on a small screen the buttons below went out of the window
            radius: Theme.radiusSm; color: Theme.input; border.color: sites.activeFocus ? Theme.primaryInk : Theme.border
            ScrollView { anchors.fill: parent; anchors.margins: 4; TextArea { id: sites; objectName: "visitText"; color: Theme.text; font.family: Theme.monoFamily; font.pixelSize: 12; placeholderText: "wikipedia.org\nbbc.com\nebay.com"; placeholderTextColor: Theme.dim; background: Item {} onTextChanged: root.error = "" } }
        }
        RowLayout {
            Layout.fillWidth: true; spacing: 12
            PrimaryButton { objectName: "visitExamples"; secondary: true; text: qsTr("Insert examples"); onClicked: sites.text = operationsBridge.visitExamples(language.current) }
            Text { Layout.fillWidth: true; wrapMode: Text.WordWrap; color: Theme.dim; font.pixelSize: 11; text: qsTr("Better sites of the country where the proxy is. A walk does not promise that a site will trust the profile.") }
        }
        RowLayout {
            Layout.fillWidth: true; spacing: 10
            Text { text: qsTr("Stay on a site"); color: Theme.muted; font.pixelSize: 12 }
            PlainComboBox { id: pace; objectName: "visitPace"; Layout.preferredWidth: 190; model: ["5-12 seconds", "15-40 seconds", "40-90 seconds"]; currentIndex: 1; Accessible.name: qsTr("Stay on a site") }
            Item { Layout.fillWidth: true }
            Text { visible: root.minutes > 0; text: qsTr("Minutes for one profile, about: ") + root.minutes; color: Theme.dim; font.pixelSize: 12 }
        }
        PlainCheckBox { id: light; objectName: "visitLight"; text: qsTr("Do not load pictures and videos: saves the traffic of your proxy"); checked: true }
        PlainCheckBox { id: hidden; objectName: "visitHidden"; text: qsTr("Work without windows. Some sites can notice it"); checked: false }
        Text { objectName: "visitError"; visible: text !== ""; Layout.fillWidth: true; wrapMode: Text.WordWrap; textFormat: Text.PlainText; text: language.shown(root.error, language.current); color: Theme.danger; font.pixelSize: 12 }
        Text { Layout.fillWidth: true; wrapMode: Text.WordWrap; color: Theme.dim; font.pixelSize: 11; text: qsTr("How many browsers work at once is set on the Runs page. Sites that did not open are listed in the files of the run.") }
        RowLayout {
            Layout.fillWidth: true; spacing: 8
            Text { text: qsTr("Selected profiles: ") + root.names.length; color: Theme.muted; font.pixelSize: 12 }
            Item { Layout.fillWidth: true }
            PrimaryButton { text: qsTr("Cancel"); secondary: true; onClicked: root.close() }
            PrimaryButton {
                objectName: "visitStart"; text: qsTr("Start"); icon: "play"; enabled: root.names.length > 0 && sites.text.trim() !== ""
                onClicked: { root.error = operationsBridge.visitSites(root.names, sites.text, root.paces[pace.currentIndex], light.checked, hidden.checked); if (root.error === "") { root.close(); operationsBridge.clearSelection(); appState.setPage("ScenarioRuns") } }
            }
        }
    }
}
