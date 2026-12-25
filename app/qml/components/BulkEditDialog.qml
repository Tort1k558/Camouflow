import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import theme 1.0

WorkspaceDialog {
    id: root
    objectName: "bulkEditDialog"
    property string mode: "tag"
    property var names: []
    property var groups: []
    property string group: ""
    property bool chosen: false  // nothing is preselected: removing proxies by accident shows the real address
    function openFor(kind, selection) {
        mode = kind
        names = selection.slice()
        tagField.text = ""
        groups = kind === "proxy" ? profilesBridge.proxyGroups() : []
        group = ""
        chosen = false
        open()
    }
    modal: true
    width: Math.min(520, Overlay.overlay.width - 80)
    height: Math.min(body.implicitHeight + 48, Overlay.overlay.height - 60)
    anchors.centerIn: Overlay.overlay
    padding: 0
    closePolicy: Popup.CloseOnEscape
    background: Rectangle { color: Theme.card; radius: Theme.radiusLg; border.color: Theme.border }
    component Choice: Rectangle {
        id: choice
        property string title: ""
        property string note: ""
        property bool selected: false
        property bool possible: true
        signal picked()
        Layout.fillWidth: true; Layout.preferredHeight: 40
        radius: Theme.radiusSm
        color: selected ? Theme.primary : choiceMouse.containsMouse && possible ? Theme.subtle : Theme.input
        border.width: activeFocus ? 2 : 1; border.color: activeFocus ? Theme.primaryInk : Theme.border
        opacity: possible ? 1 : 0.55
        activeFocusOnTab: possible
        Accessible.role: Accessible.RadioButton; Accessible.name: title + " " + note; Accessible.checked: selected
        Keys.onSpacePressed: if (possible) picked()
        MouseArea { id: choiceMouse; anchors.fill: parent; hoverEnabled: true; enabled: choice.possible; cursorShape: Qt.PointingHandCursor; onClicked: choice.picked() }
        RowLayout {
            anchors.fill: parent; anchors.leftMargin: 12; anchors.rightMargin: 12
            Text { Layout.fillWidth: true; textFormat: Text.PlainText; text: choice.title; elide: Text.ElideRight; color: choice.selected ? Theme.primaryText : Theme.text; font.pixelSize: 13; font.weight: Font.DemiBold }
            Text { textFormat: Text.PlainText; text: choice.note; color: choice.selected ? Theme.primaryText : Theme.dim; font.pixelSize: 12 }
        }
    }
    contentItem: ColumnLayout {
        id: body
        anchors.fill: parent; anchors.margins: 24; spacing: 12
        Text { text: root.mode === "tag" ? qsTr("Tag") : qsTr("Proxy"); color: Theme.text; font.pixelSize: 20; font.weight: Font.DemiBold }
        Text {
            Layout.fillWidth: true; wrapMode: Text.WordWrap; color: Theme.muted; font.pixelSize: 13
            text: (root.names.length === 1 ? qsTr("For 1 profile. ") : qsTr("For ") + root.names.length + qsTr(" profiles. ")) + (root.mode === "tag" ? qsTr("Leave empty to remove the tag.") : (appState.cloudEnabled ? qsTr("Profiles that already have a proxy keep it.") : qsTr("Each profile gets its own free proxy from the group.")))
        }
        FormField { id: tagField; objectName: "bulkTag"; visible: root.mode === "tag"; Layout.fillWidth: true; label: qsTr("Tag"); placeholder: qsTr("For example, shops") }
        Flow {
            visible: root.mode === "tag"; Layout.fillWidth: true; spacing: 6
            Repeater {
                model: settingsBridge.stagesModel
                delegate: PrimaryButton { required property string name; height: 30; text: name; secondary: true; onClicked: tagField.text = name }
            }
        }
        ColumnLayout {
            visible: root.mode === "proxy"; Layout.fillWidth: true; spacing: 6
            Repeater {
                model: root.groups
                delegate: Choice {
                    required property var modelData
                    objectName: "bulkGroup"
                    title: modelData.name; note: modelData.free + qsTr(" free")
                    selected: root.chosen && root.group === modelData.name; possible: modelData.free > 0
                    onPicked: { root.group = modelData.name; root.chosen = true }
                }
            }
            Choice { objectName: "bulkTeamProxies"; visible: appState.cloudEnabled; title: qsTr("Give free proxies of the team"); note: qsTr("one to each"); selected: root.chosen && root.group === "free"; onPicked: { root.group = "free"; root.chosen = true } }
            Choice { objectName: "bulkNoProxy"; title: qsTr("Remove proxy"); note: qsTr("sites will see your own address"); selected: root.chosen && root.group === ""; onPicked: { root.group = ""; root.chosen = true } }
            Text { visible: root.groups.length === 0 && !appState.cloudEnabled; Layout.fillWidth: true; wrapMode: Text.WordWrap; text: qsTr("There are no proxy groups yet. Add them on the Proxies page."); color: Theme.dim; font.pixelSize: 12 }
        }
        RowLayout {
            Layout.fillWidth: true; Layout.topMargin: 6; spacing: 8
            Item { Layout.fillWidth: true }
            PrimaryButton { text: qsTr("Cancel"); secondary: true; onClicked: root.close() }
            PrimaryButton {
                objectName: "bulkApply"; text: qsTr("Apply"); enabled: !profilesBridge.busy && (root.mode === "tag" || root.chosen)
                onClicked: {
                    if (root.mode === "tag") profilesBridge.tagProfiles(root.names, tagField.text)
                    else profilesBridge.setProfileProxies(root.names, root.group)
                    root.close()
                }
            }
        }
    }
}
