import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import theme 1.0

WorkspaceDialog {
    id: root
    objectName: "trashDialog"
    modal: true
    width: Math.min(680, Overlay.overlay.width - 80)
    height: Math.min(540, Overlay.overlay.height - 60)
    anchors.centerIn: Overlay.overlay
    padding: 0
    closePolicy: Popup.CloseOnEscape
    onOpened: trashBridge.refresh()
    readonly property int several: trashBridge.items.filter(function(item) { return !item.leftover }).length
    background: Rectangle { color: Theme.card; radius: Theme.radiusLg; border.color: Theme.border }
    ConfirmDialog { id: foreverDialog; width: Math.min(460, root.width - 48) }
    contentItem: ColumnLayout {
        anchors.fill: parent; anchors.margins: 24; spacing: 14
        Text { text: qsTr("Deleted profiles"); color: Theme.text; font.pixelSize: 20; font.weight: Font.DemiBold }
        Text { Layout.fillWidth: true; wrapMode: Text.WordWrap; color: Theme.muted; font.pixelSize: 13; text: qsTr("A deleted profile stays here for 30 days with its cookies, tabs and settings.") }
        Text { visible: trashBridge.items.length === 0; Layout.fillWidth: true; Layout.topMargin: 24; horizontalAlignment: Text.AlignHCenter; text: qsTr("Nothing here"); color: Theme.dim; font.pixelSize: 13 }
        ListView {
            objectName: "trashList"
            Layout.fillWidth: true; Layout.fillHeight: true
            clip: true; spacing: 8
            model: trashBridge.items
            ScrollBar.vertical: ScrollBar {}
            delegate: Rectangle {
                required property var modelData
                width: ListView.view.width; height: 62
                radius: Theme.radiusSm; color: Theme.input; border.color: Theme.border
                RowLayout {
                    anchors.fill: parent; anchors.leftMargin: 14; anchors.rightMargin: 12; spacing: 8
                    ColumnLayout {
                        Layout.fillWidth: true; spacing: 3
                        Text { Layout.fillWidth: true; textFormat: Text.PlainText; text: modelData.name; elide: Text.ElideRight; color: Theme.text; font.pixelSize: 14; font.weight: Font.DemiBold }
                        Text { Layout.fillWidth: true; textFormat: Text.PlainText; text: language.shown(modelData.detail, language.current); elide: Text.ElideRight; color: Theme.dim; font.pixelSize: 12 }
                    }
                    PrimaryButton { objectName: "trashRestore"; text: qsTr("Restore"); enabled: !profilesBridge.busy; onClicked: trashBridge.restore(modelData.id) }
                    PrimaryButton { objectName: "trashForever"; text: qsTr("Delete forever"); secondary: true; enabled: !profilesBridge.busy; onClicked: { var id = modelData.id; foreverDialog.ask(qsTr('Delete "') + modelData.name + qsTr('" forever? Its cookies and files will be gone.'), function() { trashBridge.remove(id) }, qsTr("Delete forever")) } }
                }
            }
        }
        RowLayout { Layout.fillWidth: true; PrimaryButton { objectName: "trashRestoreAll"; visible: root.several > 1; text: qsTr("Restore all: ") + root.several; secondary: true; enabled: !profilesBridge.busy; onClicked: trashBridge.restoreAll() } Item { Layout.fillWidth: true } PrimaryButton { text: qsTr("Close"); secondary: true; onClicked: root.close() } }
    }
}
