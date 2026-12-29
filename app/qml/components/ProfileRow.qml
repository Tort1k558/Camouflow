import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import theme 1.0
import "."

Rectangle {
    id: root
    property string name: "Profile"
    property string note: ""
    property string label: ""
    property string labelTone: ""
    property string ident: "#0000"
    property string browser: "Camoufox"
    property string proxy: "None"
    property string exitAddress: ""
    property string exitShared: ""
    property string health: "Not checked"
    property string healthTooltip: ""
    property string lastActive: "idle"
    property string status: "Stopped"
    property string tags: "#profile"
    property string lockedBy: ""
    property string lockExpires: ""
    property bool chosen: false
    signal selectionToggled(bool selected)
    property bool running: false
    property bool startAllowed: false
    property bool stopAllowed: false
    property bool canRun: true
    property bool canManage: true
    property bool canAdmin: true
    property bool last: false
    signal startClicked()
    signal stopClicked()
    signal settingsClicked()
    signal deleteClicked()
    signal contextRequested(real x, real y)
    readonly property bool direct: proxy === "None" || proxy === ""
    height: 54
    color: chosen ? Theme.selection : hover.hovered ? Theme.input : Theme.card

    ProfileColumns { id: columns; available: root.width }
    HoverHandler { id: hover }
    Rectangle { visible: root.running; width: 3; height: parent.height; color: Theme.success }
    Rectangle { visible: !root.last; anchors.bottom: parent.bottom; width: parent.width; height: 1; color: Theme.borderSubtle }

    MouseArea {
        anchors.fill: parent
        acceptedButtons: Qt.LeftButton | Qt.RightButton
        onClicked: function(mouse) { if (mouse.button === Qt.RightButton) root.contextRequested(mouse.x, mouse.y) }
        onDoubleClicked: function(mouse) { if (mouse.button === Qt.LeftButton && root.canManage) root.settingsClicked() }
    }

    RowLayout {
        anchors.fill: parent
        anchors.leftMargin: 14; anchors.rightMargin: 12
        spacing: columns.spacing

        PlainCheckBox {
            Layout.preferredWidth: columns.check
            checked: root.chosen
            Accessible.name: qsTr("Select ") + root.name
            onClicked: root.selectionToggled(checked)
        }
        Column {
            Layout.fillWidth: true
            Layout.minimumWidth: 110
            spacing: 2
            Text { textFormat: Text.PlainText; text: root.name; color: Theme.text; font.pixelSize: 14; font.weight: Font.DemiBold; elide: Text.ElideRight; width: parent.width }
            RowLayout {
                visible: tagText.text !== "" || root.note !== "" || root.label !== ""
                width: parent.width; spacing: 8
                Row {
                    visible: root.label !== ""; spacing: 5
                    Rectangle { width: 7; height: 7; radius: 4; anchors.verticalCenter: parent.verticalCenter; color: root.labelTone === "good" ? Theme.success : root.labelTone === "bad" ? Theme.danger : root.labelTone === "warn" ? Theme.warning : root.labelTone === "busy" ? Theme.primaryLight : Theme.border }
                    Text { textFormat: Text.PlainText; text: root.label; color: root.labelTone === "bad" ? Theme.danger : Theme.muted; font.pixelSize: 11; font.weight: Font.DemiBold }
                }
                Text { id: tagText; visible: text !== ""; textFormat: Text.PlainText; text: root.tags === "#profile" ? "" : root.tags; color: Theme.primaryLight; font.pixelSize: 11 }
                Text {
                    Layout.fillWidth: true
                    visible: root.note !== ""
                    textFormat: Text.PlainText; text: root.note.replace(/\s+/g, " "); color: Theme.muted; font.pixelSize: 11; elide: Text.ElideRight
                    HoverHandler { id: noteHover }
                    ToolTip.visible: noteHover.hovered
                    ToolTip.text: root.note.length > 600 ? root.note.slice(0, 600) + "..." : root.note
                    ToolTip.delay: 400
                }
                Item { Layout.fillWidth: true; visible: root.note === "" }
            }
        }
        Text {
            Layout.preferredWidth: columns.browser
            textFormat: Text.PlainText; text: root.browser; color: Theme.text; font.pixelSize: 13; elide: Text.ElideRight
        }
        Text {
            Layout.preferredWidth: columns.proxy
            textFormat: Text.PlainText; text: root.direct ? qsTr("No proxy") : root.exitAddress || root.proxy
            color: root.exitShared ? Theme.danger : root.direct ? Theme.dim : Theme.text; font.pixelSize: 13; elide: Text.ElideRight
            HoverHandler { id: proxyHover }
            ToolTip.visible: proxyHover.hovered && (truncated || root.direct || root.exitAddress !== "" || root.exitShared !== "")
            ToolTip.text: root.direct && !root.exitShared ? qsTr("Without a proxy, sites see your own address.") : root.direct && root.exitShared ? qsTr("Sites see the address of this computer") + "\n" + qsTr("Also used by: ") + root.exitShared : root.exitAddress ? qsTr("Sites see this address: ") + root.exitAddress + "\n" + qsTr("Proxy: ") + root.proxy + (root.exitShared ? "\n" + qsTr("Also used by: ") + root.exitShared : "") : root.proxy
            ToolTip.delay: 500
        }
        Text {
            visible: columns.health > 0
            Layout.preferredWidth: columns.health
            textFormat: Text.PlainText; text: language.shown(root.health, language.current)
            color: root.health === "Not checked" ? Theme.dim : Theme.text; font.pixelSize: 13; elide: Text.ElideRight
            HoverHandler { id: healthHover }
            ToolTip.visible: healthHover.hovered && root.healthTooltip !== ""
            ToolTip.text: root.healthTooltip.split("\n").map(function(line) { return language.shown(line, language.current) }).join("\n")
            ToolTip.delay: 500
        }
        Row {
            Layout.preferredWidth: columns.status
            spacing: 8
            Rectangle { width: 7; height: 7; radius: 4; color: root.running ? Theme.success : root.lockedBy ? Theme.warning : Theme.border; anchors.verticalCenter: parent.verticalCenter }
            Column {
                readonly property bool taken: root.lockedBy !== "" && !root.running
                width: parent.width - 15
                spacing: 2
                Text {
                    width: parent.width
                    text: parent.taken ? qsTr("Busy") : language.shown(root.status, language.current)
                    color: root.running ? Theme.success : Theme.muted
                    font.pixelSize: 13
                    font.weight: root.running ? Font.DemiBold : Font.Normal
                    elide: Text.ElideRight
                }
                Text { objectName: "busyWith"; visible: parent.taken; width: parent.width; text: root.lockedBy; textFormat: Text.PlainText; color: Theme.text; font.pixelSize: 12; elide: Text.ElideRight }
            }
        }
        RowLayout {
            Layout.preferredWidth: columns.actions
            Layout.maximumWidth: columns.actions
            spacing: 6
            PrimaryButton {
                Layout.fillWidth: true
                Layout.preferredHeight: 34
                text: root.stopAllowed ? qsTr("Close") : qsTr("Open")
                icon: root.stopAllowed ? "stop" : "play"
                secondary: root.stopAllowed
                tooltip: root.stopAllowed ? qsTr("Stop browser") : qsTr("Open browser")
                enabled: root.startAllowed || root.stopAllowed
                onClicked: root.stopAllowed ? root.stopClicked() : root.startClicked()
            }
            PrimaryButton { Layout.preferredWidth: 34; Layout.preferredHeight: 34; icon: "settings"; text: ""; secondary: true; tooltip: qsTr("Profile settings"); enabled: root.canManage; onClicked: root.settingsClicked() }
            PrimaryButton { Layout.preferredWidth: 34; Layout.preferredHeight: 34; text: "\u22ef"; tooltip: qsTr("Profile actions"); secondary: true; onClicked: root.contextRequested(root.width - 220, root.height) }
        }
    }
}
