import QtQuick
import QtQuick.Controls
import QtQuick.Dialogs
import QtQuick.Layouts
import theme 1.0

WorkspaceDialog {
    id: root
    objectName: "moveInDialog"
    readonly property var engines: ["native", "camoufox", "cloakbrowser"]
    function openNew() { proxies.text = ""; moveBridge.clear(); engine.currentIndex = Math.max(0, engines.indexOf(browserSettingsBridge.engine)); open() }
    modal: true
    width: Math.min(720, Overlay.overlay.width - 80)
    height: Math.min(660, Overlay.overlay.height - 40)
    anchors.centerIn: Overlay.overlay
    padding: 0
    closePolicy: Popup.CloseOnEscape
    background: Rectangle { color: Theme.card; radius: Theme.radiusLg; border.color: Theme.border }
    FolderDialog { id: folderDialog; title: qsTr("Folder with cookies"); onAccepted: moveBridge.open([selectedFolder]) }
    FileDialog { id: filesDialog; title: qsTr("Files with cookies"); fileMode: FileDialog.OpenFiles; nameFilters: [qsTr("Cookies and lists (*.json *.txt *.xlsx)")]; onAccepted: moveBridge.open(selectedFiles) }
    Connections { target: moveBridge; function onDone() { root.close() } }
    contentItem: DropArea {
        id: dropArea
        enabled: !moveBridge.reading && !profilesBridge.busy
        onDropped: function(drop) { if (drop.hasUrls) moveBridge.open(drop.urls) }
        ColumnLayout {
            anchors.fill: parent; anchors.margins: 24; spacing: 12
            Text { Layout.fillWidth: true; text: qsTr("Move from another browser"); color: Theme.text; font.pixelSize: 20; font.weight: Font.DemiBold }
            Text { Layout.fillWidth: true; wrapMode: Text.WordWrap; color: Theme.muted; font.pixelSize: 13; lineHeight: 1.25; text: qsTr("Export the cookies of every account from the old browser into its own file and put the files into one folder. The name of a file becomes the name of a profile. JSON and cookies.txt are understood. From AdsPower one file is enough: select the profiles there, press Export and choose Text file. It holds all profiles with their proxies.") + " " + qsTr("In Dolphin select the profiles and press Export cookies; it needs their Starter plan. A table filled in by the template of Dolphin is read as well.") }
            RowLayout {
                Layout.fillWidth: true; spacing: 8
                PrimaryButton { objectName: "moveFolder"; text: qsTr("Choose folder"); icon: "plus"; secondary: moveBridge.ready > 0; onClicked: folderDialog.open() }
                PrimaryButton { text: qsTr("Choose files"); secondary: true; onClicked: filesDialog.open() }
                BusyIndicator { objectName: "moveBusy"; Layout.preferredWidth: 28; Layout.preferredHeight: 28; running: moveBridge.reading || profilesBridge.busy; visible: running }
                Item { Layout.fillWidth: true }
                Text { visible: moveBridge.model.count > 0; text: qsTr("Ready: ") + moveBridge.ready + qsTr(" of ") + moveBridge.model.count; color: Theme.muted; font.pixelSize: 12 }
            }
            Rectangle {
                Layout.fillWidth: true; Layout.fillHeight: true; Layout.minimumHeight: 120
                visible: moveBridge.model.count > 0
                radius: Theme.radiusSm; color: Theme.input; border.color: Theme.border; clip: true
                ListView {
                    objectName: "moveRows"
                    anchors.fill: parent; anchors.margins: 1
                    model: moveBridge.model
                    clip: true; boundsBehavior: Flickable.StopAtBounds
                    ScrollBar.vertical: ScrollBar {}
                    delegate: Item {
                        required property string name
                        required property string file
                        required property int count
                        required property string sites
                        required property string problem
                        required property bool exists
                        required property string proxy
                        required property string tag
                        width: ListView.view.width; height: 44
                        Column {
                            anchors.left: parent.left; anchors.right: parent.right; anchors.leftMargin: 14; anchors.rightMargin: 14; anchors.verticalCenter: parent.verticalCenter; spacing: 2
                            Text { width: parent.width; text: name + (tag ? "  #" + tag : ""); textFormat: Text.PlainText; elide: Text.ElideRight; color: problem ? Theme.dim : Theme.text; font.pixelSize: 13; font.weight: Font.DemiBold }
                            Text {
                                width: parent.width; textFormat: Text.PlainText; elide: Text.ElideRight; font.pixelSize: 11; color: problem ? Theme.danger : Theme.muted
                                text: problem ? file + ": " + language.shown(problem, language.current) : qsTr("Cookies: ") + count + (sites ? " · " + sites : "") + (proxy ? " · " + qsTr("proxy ") + proxy : "") + (exists ? qsTr(" · added to your existing profile") : "")
                            }
                        }
                        Rectangle { anchors.bottom: parent.bottom; width: parent.width; height: 1; color: Theme.border }
                    }
                }
            }
            Rectangle {
                objectName: "moveDrop"
                visible: moveBridge.model.count === 0
                Layout.fillWidth: true; Layout.fillHeight: true; Layout.minimumHeight: 90
                radius: Theme.radiusSm; color: dropArea.containsDrag ? Theme.selection : Theme.input; border.color: dropArea.containsDrag ? Theme.primaryInk : Theme.border
                Text { anchors.centerIn: parent; width: parent.width - 48; horizontalAlignment: Text.AlignHCenter; wrapMode: Text.WordWrap; text: qsTr("Drag the folder or the files here"); color: Theme.muted; font.pixelSize: 15 }
            }
            ColumnLayout {
                visible: moveBridge.ready > 0
                Layout.fillWidth: true; spacing: 6
                Text { text: qsTr("Proxies, if you need them: one per line in the same order, or name;proxy"); color: Theme.muted; font.pixelSize: 11; font.weight: Font.DemiBold }
                Rectangle {
                    Layout.fillWidth: true; Layout.preferredHeight: 76
                    radius: Theme.radiusSm; color: Theme.input; border.color: proxies.activeFocus ? Theme.primaryInk : Theme.border
                    ScrollView { anchors.fill: parent; anchors.margins: 4; TextArea { id: proxies; objectName: "moveProxies"; color: Theme.text; font.family: Theme.monoFamily; font.pixelSize: 12; placeholderText: "203.0.113.10:1080:user:password"; placeholderTextColor: Theme.dim; background: Item {} onTextChanged: moveBridge.forgetError() } }
                }
            }
            Text { objectName: "moveError"; visible: text !== ""; Layout.fillWidth: true; wrapMode: Text.WordWrap; textFormat: Text.PlainText; text: language.shown(moveBridge.error, language.current); color: Theme.danger; font.pixelSize: 12 }
            Text { Layout.fillWidth: true; wrapMode: Text.WordWrap; color: Theme.dim; font.pixelSize: 11; text: qsTr("The fingerprint is not moved: every profile gets a new one, and a site may ask to confirm the sign-in. Try one account first.") }
            Text { visible: appState.cloudEnabled; Layout.fillWidth: true; wrapMode: Text.WordWrap; color: Theme.warning; font.pixelSize: 12; text: qsTr("The profiles will appear in your team. Colleagues get a sign-in after you have opened and closed the profile once, if shared sign-ins are turned on (Account page).") }
            RowLayout {
                Layout.fillWidth: true; spacing: 8
                PlainComboBox { id: engine; objectName: "moveEngine"; Layout.preferredWidth: 170; Layout.preferredHeight: 38; model: ["Glint", "Camoufox", "CloakBrowser"]; plain: true; Accessible.name: qsTr("Browser") }
                Item { Layout.fillWidth: true }
                PrimaryButton { text: qsTr("Cancel"); secondary: true; onClicked: root.close() }
                PrimaryButton { objectName: "moveStart"; text: moveBridge.ready > 0 ? qsTr("Move ") + moveBridge.ready : qsTr("Move"); enabled: moveBridge.ready > 0 && !moveBridge.reading && !profilesBridge.busy; onClicked: moveBridge.start(root.engines[engine.currentIndex], proxies.text) }
            }
        }
    }
}
