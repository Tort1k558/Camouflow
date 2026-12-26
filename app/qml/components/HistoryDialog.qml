import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import theme 1.0

WorkspaceDialog {
    id: root
    objectName: "historyDialog"
    readonly property var shown: historyBridge.data
    readonly property var groups: ["", "address", "work", "change"]
    readonly property var rows: (shown.rows || []).filter(function(row) { return filter.currentIndex === 0 || row.group === root.groups[filter.currentIndex] })
    function duration(seconds) {
        var hours = Math.floor(seconds / 3600), minutes = Math.floor(seconds % 3600 / 60)
        return hours ? hours + qsTr(" h ") + minutes + qsTr(" min") : minutes ? minutes + qsTr(" min") : seconds + qsTr(" s")
    }
    function openFor(name) { filter.currentIndex = 0; historyBridge.load(name); open() }
    width: Math.min(820, Overlay.overlay.width - 80)
    height: Math.min(680, Overlay.overlay.height - 60)
    anchors.centerIn: Overlay.overlay
    padding: 0
    closePolicy: Popup.CloseOnEscape
    contentItem: ColumnLayout {
        anchors.fill: parent; anchors.margins: 24; spacing: 12
        Text { Layout.fillWidth: true; elide: Text.ElideRight; textFormat: Text.PlainText; text: qsTr("History: ") + (root.shown.name || ""); color: Theme.text; font.pixelSize: 20; font.weight: Font.DemiBold }
        Text { objectName: "historySummary"; Layout.fillWidth: true; color: Theme.muted; font.pixelSize: 13; text: root.shown.loading ? qsTr("Loading...") : qsTr("Openings: ") + (root.shown.openings || 0) + qsTr(". Time open: ") + root.duration(root.shown.worked || 0) }
        Text { visible: (root.shown.addresses || []).length > 0; text: qsTr("Addresses that sites have seen"); color: Theme.dim; font.pixelSize: 11; font.bold: true }
        ListView {
            objectName: "historyAddresses"
            visible: count > 0
            Layout.fillWidth: true; Layout.preferredHeight: Math.min(contentHeight, 116)
            clip: true; spacing: 4; model: root.shown.addresses || []
            ScrollBar.vertical: ScrollBar {}
            delegate: RowLayout {
                required property var modelData
                width: ListView.view.width - 12; spacing: 12
                Text { Layout.preferredWidth: 200; textFormat: Text.PlainText; text: modelData.exit; elide: Text.ElideRight; color: Theme.text; font.pixelSize: 13 }
                Text { Layout.preferredWidth: 130; text: modelData.last; color: Theme.muted; font.pixelSize: 12 }
                Text { Layout.fillWidth: true; textFormat: Text.PlainText; elide: Text.ElideRight; font.pixelSize: 12; color: modelData.others ? Theme.danger : Theme.dim; text: modelData.others ? qsTr("Also used by: ") + modelData.others : qsTr("Only this profile") }
            }
        }
        PlainComboBox { id: filter; objectName: "historyFilter"; Layout.preferredWidth: 220; model: ["Everything", "Proxy and IP", "Openings", "Changes"]; Accessible.name: qsTr("Filter") }
        Text { visible: !root.shown.loading && root.rows.length === 0; Layout.fillWidth: true; Layout.topMargin: 20; horizontalAlignment: Text.AlignHCenter; wrapMode: Text.WordWrap; text: qsTr("Nothing here yet. The history is kept since version 0.10.8."); color: Theme.dim; font.pixelSize: 13 }
        ListView {
            objectName: "historyRows"
            Layout.fillWidth: true; Layout.fillHeight: true
            clip: true; model: root.rows
            ScrollBar.vertical: ScrollBar {}
            delegate: Item {
                required property var modelData
                width: ListView.view.width - 12; height: 40
                Rectangle { anchors.bottom: parent.bottom; width: parent.width; height: 1; color: Theme.borderSubtle }
                RowLayout {
                    anchors.fill: parent; spacing: 12
                    Text { Layout.preferredWidth: 120; text: modelData.time; color: Theme.muted; font.pixelSize: 12 }
                    Text { Layout.preferredWidth: 190; text: language.shown(modelData.title, language.current) + (modelData.program ? qsTr(" by a scenario") : ""); elide: Text.ElideRight; color: Theme.text; font.pixelSize: 13; font.weight: Font.DemiBold }
                    Text {
                        id: value
                        Layout.fillWidth: true; textFormat: Text.PlainText; elide: Text.ElideRight; color: Theme.text; font.pixelSize: 13
                        text: modelData.change ? (modelData.before || qsTr("empty")) + "  →  " + (modelData.after || qsTr("empty")) : modelData.seconds >= 0 ? root.duration(modelData.seconds) : language.shown(modelData.after, language.current)
                        HoverHandler { id: over }
                        ToolTip.visible: over.hovered && truncated; ToolTip.text: text; ToolTip.delay: 400
                    }
                }
            }
        }
        RowLayout {
            Layout.fillWidth: true
            Text { Layout.fillWidth: true; wrapMode: Text.WordWrap; color: Theme.dim; font.pixelSize: 11; text: appState.cloudEnabled ? qsTr("Openings on this computer. Changes of colleagues are in the log of the team.") : qsTr("Passwords and cookies are never written here.") }
            PrimaryButton { text: qsTr("Close"); secondary: true; onClicked: root.close() }
        }
    }
}
