import QtQuick
import QtQuick.Controls
import theme 1.0

WorkspaceDialog {
    id: root
    objectName: "sharedIpDialog"
    readonly property var asked: sharedIpBridge.question
    property bool answered: false
    function show() {
        if (asked.name) { answered = false; remember.checked = false; open() }
        else close()
    }
    onAskedChanged: show()
    anchors.centerIn: Overlay.overlay
    width: Math.min(500, Overlay.overlay.width - 48)
    padding: 24
    closePolicy: Popup.CloseOnEscape
    contentItem: Column {
        spacing: 14
        Text { width: parent.width; elide: Text.ElideRight; textFormat: Text.PlainText; text: qsTr("Another profile had this IP"); color: Theme.text; font.pixelSize: 22; font.weight: Font.Medium }
        Text { objectName: "sharedIpText"; width: parent.width; wrapMode: Text.WordWrap; textFormat: Text.PlainText; color: Theme.muted; font.pixelSize: 13; text: (root.asked.name || "") + qsTr(" is about to open from ") + (root.asked.exit || "") + qsTr(". Sites have already seen this address from:") }
        Column {
            width: parent.width; spacing: 4
            Repeater {
                model: root.asked.others || []
                Text { required property var modelData; width: parent.width; elide: Text.ElideRight; textFormat: Text.PlainText; color: Theme.danger; font.pixelSize: 13; text: language.shown(modelData.name, language.current) + ", " + language.shown(modelData.when, language.current) }
            }
        }
        Text { width: parent.width; wrapMode: Text.WordWrap; color: Theme.muted; font.pixelSize: 13; text: root.asked.direct ? qsTr("The profile has no proxy, so sites see the address of this computer. For accounts of one site give each profile its own proxy. Nothing has been opened yet.") : qsTr("If both are accounts of one site, it can link them. Nothing has been opened yet.") }
        PrimaryButton {
            objectName: "sharedIpChange"
            readonly property string proxy: ipChangeBridge.revision >= 0 && root.asked.name ? ipChangeBridge.proxyOf(root.asked.name) : ""
            readonly property bool running: ipChangeBridge.revision >= 0 && proxy !== "" && ipChangeBridge.isRunning(proxy)
            visible: proxy !== ""; secondary: true; icon: "refresh"; enabled: !running
            text: running ? qsTr("Changing IP...") : qsTr("Change IP and open")
            onClicked: ipChangeBridge.change(proxy)
        }
        PrimaryButton {
            objectName: "sharedIpChooseProxy"
            visible: !!root.asked.direct && profilesBridge.canManage; secondary: true; icon: "settings"; text: qsTr("Choose a proxy")
            onClicked: { root.answered = true; sharedIpBridge.chooseProxy() }
        }
        PlainCheckBox { id: remember; objectName: "sharedIpRemember"; visible: !root.asked.direct; width: parent.width; text: qsTr("Do not ask about this IP again") }
    }
    footer: DialogActions {
        acceptText: qsTr("Open anyway"); cancelText: qsTr("Do not open")
        onRejected: root.reject()
        onAccepted: root.accept()
    }
    onAccepted: if (!answered) { answered = true; sharedIpBridge.answer(true, remember.checked) }
    onRejected: if (!answered) { answered = true; sharedIpBridge.answer(false, false) }
}
