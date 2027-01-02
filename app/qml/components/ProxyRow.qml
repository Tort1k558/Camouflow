import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import theme 1.0
import "."

Rectangle {
    id: root
    property string pool: ""
    property int proxyIndex: -1
    property string name: "Proxy"
    property string location: ""
    property string address: "0.0.0.0:0"
    property string type: "HTTP"
    property string latency: "?"
    property string status: "Active"
    property string error: ""
    property string network: ""
    property string owner: ""
    property color accent: Theme.success
    property bool selected: false
    property bool last: false
    property bool canRun: true
    property bool canManage: true
    property bool canAdmin: true
    readonly property bool wide: width >= 1050
    readonly property bool tight: width < 880  // a small screen: the button Check was pressed flat
    signal settingsClicked(string pool, int index)
    signal checkClicked(string pool, int index)
    signal selectionToggled(string pool, int index, bool selected)
    signal deleteClicked(string pool, int index)
    property bool changesIp: false
    property bool changingIp: false
    signal changeIpClicked()

    height: 54
    color: root.selected ? Theme.selection : rowHover.hovered ? Theme.input : Theme.card
    HoverHandler { id: rowHover }
    Rectangle { visible: !root.last; anchors.bottom: parent.bottom; width: parent.width; height: 1; color: Theme.borderSubtle }

    RowLayout {
        anchors.fill: parent; anchors.leftMargin: 14; anchors.rightMargin: 12; spacing: 14
        PlainCheckBox {
            Layout.preferredWidth: 30
            checked: root.selected
            Accessible.name: qsTr("Select ") + root.name
            onClicked: root.selectionToggled(root.pool, root.proxyIndex, checked)
        }
        Column {
            Layout.preferredWidth: root.wide ? 170 : root.tight ? 110 : 120; Layout.maximumWidth: root.wide ? 170 : root.tight ? 110 : 120; spacing: 2
            Text { width: parent.width; textFormat: Text.PlainText; text: root.name; color: Theme.text; font.pixelSize: 14; font.weight: Font.DemiBold; elide: Text.ElideRight }
            Text { width: parent.width; textFormat: Text.PlainText; text: root.pool === "Default" ? qsTr("Default") : root.pool; color: Theme.muted; font.pixelSize: 11; elide: Text.ElideRight }
        }
        Text { Layout.fillWidth: true; Layout.minimumWidth: root.tight ? 110 : 130; textFormat: Text.PlainText; text: language.shown(root.address, language.current); color: root.address === "Invalid proxy" ? Theme.danger : Theme.text; font.pixelSize: 13; elide: Text.ElideMiddle }
        Text { visible: root.wide; Layout.preferredWidth: 140; textFormat: Text.PlainText; text: language.place(root.location, language.current) || qsTr("Unknown"); color: root.location ? Theme.text : Theme.dim; font.pixelSize: 13; elide: Text.ElideRight }
        Text { Layout.preferredWidth: root.wide ? 60 : root.tight ? 48 : 52; textFormat: Text.PlainText; text: root.latency === "?" ? "" : root.latency.replace("ms", qsTr(" ms")); color: Theme.muted; font.pixelSize: 13; horizontalAlignment: Text.AlignRight }
        RowLayout {
            Layout.preferredWidth: root.tight ? 136 : 204; Layout.minimumWidth: root.tight ? 136 : 204; Layout.maximumWidth: root.tight ? 136 : 204; spacing: 8
            Rectangle { Layout.preferredWidth: 7; Layout.preferredHeight: 7; radius: 4; color: root.accent }
            Column {
                Layout.fillWidth: true; spacing: 1
                Text {
                    id: statusLabel
                    width: parent.width
                    textFormat: Text.PlainText
                    text: language.shown(root.status === "Failed" && root.error ? root.error : root.status, language.current)
                    color: root.status === "Failed" ? Theme.danger : root.status === "Active" ? Theme.success : Theme.muted
                    font.pixelSize: 13; elide: Text.ElideRight
                    HoverHandler { id: statusHover }
                    ToolTip.visible: statusHover.hovered && (truncated || root.status === "Reachable")
                    ToolTip.text: root.status === "Reachable" ? qsTr("The port answers, but internet access through it was not confirmed.") : text
                    ToolTip.delay: 400
                }
                Text {
                    objectName: "networkLabel"; visible: root.network !== ""; width: parent.width; textFormat: Text.PlainText
                    text: root.network === "hosting" ? qsTr("Data center") : qsTr("Home or mobile"); color: root.network === "hosting" ? Theme.warning : Theme.muted; font.pixelSize: 11; elide: Text.ElideRight
                    HoverHandler { id: networkHover }
                    ToolTip.visible: networkHover.hovered; ToolTip.delay: 400
                    ToolTip.text: (root.owner ? root.owner + ". " : "") + (root.network === "hosting" ? qsTr("Sites can see that this is the address of a data center. Social networks and advertising often trust it less than a home one.") : qsTr("Sites see the address of an ordinary internet provider."))
                }
            }
        }
        RowLayout {
            Layout.preferredWidth: root.tight ? 216 : 220; Layout.minimumWidth: root.tight ? 216 : 0; Layout.maximumWidth: root.tight ? 216 : 220; spacing: 6
            PrimaryButton { Layout.fillWidth: true; Layout.preferredHeight: 34; text: qsTr("Check"); secondary: true; enabled: root.canRun && root.status !== "Checking"; onClicked: root.checkClicked(root.pool, root.proxyIndex) }
            PrimaryButton { objectName: "changeIpButton"; visible: root.changesIp; Layout.preferredWidth: 34; Layout.preferredHeight: 34; icon: "refresh"; text: ""; tooltip: root.changingIp ? qsTr("Changing IP...") : qsTr("Change IP"); secondary: true; enabled: root.canRun && !root.changingIp; onClicked: root.changeIpClicked() }
            PrimaryButton { Layout.preferredWidth: 34; Layout.preferredHeight: 34; icon: "settings"; text: ""; tooltip: qsTr("Edit proxy"); secondary: true; enabled: root.canManage; onClicked: root.settingsClicked(root.pool, root.proxyIndex) }
            PrimaryButton { Layout.preferredWidth: 34; Layout.preferredHeight: 34; icon: "trash"; text: ""; tooltip: qsTr("Delete proxy"); secondary: true; enabled: root.canAdmin; onClicked: root.deleteClicked(root.pool, root.proxyIndex) }
        }
    }
}
