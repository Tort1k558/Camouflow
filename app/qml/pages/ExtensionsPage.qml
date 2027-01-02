import QtQuick
import QtQuick.Controls
import QtQuick.Dialogs
import QtQuick.Layouts
import theme 1.0
import "../components"

Item {
    id: root
    objectName: "extensionsPage"
    ConfirmDialog { id: confirmDialog }
    FileDialog {
        id: fileDialog
        title: qsTr("Choose an extension")
        nameFilters: ["Extensions (*.crx *.xpi *.zip manifest.json)"]
        onAccepted: extensionsBridge.addFile(selectedFile.toString())
    }
    Connections { target: extensionsBridge; function onAdded() { link.text = "" } }

    ColumnLayout {
        anchors.fill: parent; anchors.margins: 28; spacing: 14
        PageHeader { Layout.fillWidth: true; height: 64; title: qsTr("Extensions"); subtitle: qsTr("Add once. Every profile of a suitable browser loads it the next time it opens.") }
        Rectangle {
            Layout.fillWidth: true
            implicitHeight: addForm.implicitHeight + 36
            radius: Theme.radius; color: Theme.card; border.color: Theme.border
            ColumnLayout {
                id: addForm
                x: 18; y: 18; width: parent.width - 36; spacing: 10
                RowLayout {
                    Layout.fillWidth: true; spacing: 10
                    FormField {
                        id: link
                        objectName: "extensionLink"
                        Layout.fillWidth: true
                        enabled: !extensionsBridge.busy
                        label: qsTr("Link from the Chrome Web Store or Firefox Add-ons")
                        placeholder: "https://chromewebstore.google.com/detail/..."
                    }
                    PrimaryButton { objectName: "extensionAdd"; Layout.alignment: Qt.AlignBottom; text: extensionsBridge.busy ? qsTr("Adding...") : qsTr("Add"); icon: "plus"; enabled: !extensionsBridge.busy && link.text.trim() !== ""; onClicked: extensionsBridge.addLink(link.text) }
                    PrimaryButton { Layout.alignment: Qt.AlignBottom; text: qsTr("From a file"); icon: "folder"; secondary: true; enabled: !extensionsBridge.busy; onClicked: fileDialog.open() }
                }
                Text {
                    objectName: "extensionError"
                    Layout.fillWidth: true; wrapMode: Text.WordWrap; textFormat: Text.PlainText; font.pixelSize: 12
                    color: extensionsBridge.error !== "" ? Theme.danger : Theme.muted
                    text: extensionsBridge.error !== "" ? language.shown(extensionsBridge.error, language.current)
                          : qsTr("Chrome extensions work in CloakBrowser and Glint, Firefox add-ons in Camoufox. An extension can read the pages you open, and some sites can detect it, so add only what you need and trust.")
                }
            }
        }
        ListView {
            id: list
            objectName: "extensionList"
            Layout.fillWidth: true; Layout.fillHeight: true
            clip: true; spacing: 10
            model: extensionsBridge.items
            ScrollBar.vertical: ScrollBar {}
            EmptyState { anchors.centerIn: parent; width: 360; icon: "blocks"; visible: list.count === 0; title: qsTr("No extensions yet"); description: qsTr("Find one in the store, copy the address of its page and paste it above.")
                PrimaryButton { objectName: "openStore"; text: qsTr("Open the Chrome store"); secondary: true; onClicked: Qt.openUrlExternally("https://chromewebstore.google.com/category/extensions") }
            }
            delegate: Rectangle {
                id: row
                required property var modelData
                width: list.width; height: row.modelData.changesProxy ? 98 : 78
                radius: Theme.radius; color: Theme.card; border.color: Theme.border
                RowLayout {
                    anchors.fill: parent; anchors.leftMargin: 18; anchors.rightMargin: 14; spacing: 14
                    PlainCheckBox {
                        objectName: "extensionToggle"
                        checked: row.modelData.enabled
                        Accessible.name: qsTr("Use ") + row.modelData.name
                        ToolTip.visible: hovered; ToolTip.delay: 600; ToolTip.text: checked ? qsTr("Loaded in profiles") : qsTr("Not loaded")
                        onToggled: extensionsBridge.setEnabled(row.modelData.id, checked)
                    }
                    ColumnLayout {
                        Layout.fillWidth: true; spacing: 4
                        opacity: row.modelData.enabled ? 1 : 0.55
                        Text { Layout.fillWidth: true; textFormat: Text.PlainText; text: row.modelData.name + "  " + row.modelData.version; color: Theme.text; font.pixelSize: 14; font.weight: Font.DemiBold; elide: Text.ElideRight }
                        Text { Layout.fillWidth: true; visible: text !== ""; textFormat: Text.PlainText; text: row.modelData.description.replace(/\s+/g, " "); color: Theme.muted; font.pixelSize: 12; elide: Text.ElideRight }
                        Text { objectName: "changesProxy"; Layout.fillWidth: true; visible: row.modelData.changesProxy; text: qsTr("It can change the proxy, so it does not load in profiles that have their own"); color: Theme.warning; font.pixelSize: 12; elide: Text.ElideRight }
                    }
                    Text { textFormat: Text.PlainText; text: row.modelData.browsers; color: Theme.primaryLight; font.pixelSize: 12 }
                    PrimaryButton { visible: row.modelData.source !== ""; text: qsTr("Update"); secondary: true; tooltip: qsTr("Download the current version from the store"); enabled: !extensionsBridge.busy; onClicked: extensionsBridge.addLink(row.modelData.source) }
                    PrimaryButton { icon: "trash"; text: ""; tooltip: qsTr("Remove"); secondary: true; onClicked: confirmDialog.ask(qsTr('Remove "') + row.modelData.name + qsTr('" from all profiles?'), function() { extensionsBridge.remove(row.modelData.id) }, qsTr("Remove")) }
                }
            }
        }
    }
}
