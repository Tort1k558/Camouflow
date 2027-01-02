import QtQuick
import QtQuick.Layouts
import QtQuick.Controls
import QtQuick.Dialogs
import theme 1.0
import "../components"

Item {
    id: root
    property var bridge: typeof logsBridge !== "undefined" ? logsBridge : null

    component FilterChip: Rectangle {
        id: chip
        property string label: qsTr("All")
        property string value: "all"
        property int count: 0
        readonly property bool active: root.bridge && root.bridge.levelFilter === chip.value
        height: 34
        radius: Theme.radiusSm
        implicitWidth: chipRow.implicitWidth + 30
        color: active ? Theme.selection : "transparent"
        border.color: active ? Theme.primary : Theme.border
        Row {
            id: chipRow
            anchors.centerIn: parent
            spacing: 7
            Text { anchors.verticalCenter: parent.verticalCenter; text: chip.label; color: chip.active ? Theme.primaryLight : Theme.muted; font.pixelSize: 12; font.weight: Font.DemiBold }
            Rectangle {
                visible: chip.count > 0
                width: countText.implicitWidth + 14; height: 20; radius: 10
                anchors.verticalCenter: parent.verticalCenter
                color: chip.active ? Theme.primary : Theme.subtle
                Text { id: countText; anchors.centerIn: parent; text: chip.count; color: chip.active ? Theme.primaryText : Theme.dim; font.pixelSize: 11; font.weight: Font.DemiBold }
            }
        }
        MouseArea { anchors.fill: parent; cursorShape: Qt.PointingHandCursor; enabled: root.bridge; onClicked: root.bridge.setLevelFilter(chip.value) }
    }

    ConfirmDialog { id: confirmDialog }
    FileDialog { id: diagnosticsDialog; title: qsTr("Save diagnostics"); fileMode: FileDialog.SaveFile; nameFilters: ["ZIP archive (*.zip)"]; defaultSuffix: "zip"; onAccepted: root.bridge.exportDiagnostics(selectedFile.toString()) }

    ColumnLayout {
        anchors.fill: parent
        anchors.margins: 28
        spacing: 14

        RowLayout {
            Layout.fillWidth: true
            PageHeader { Layout.fillWidth: true; height: 72; title: qsTr("Activity log"); subtitle: qsTr("What happened on this computer") }
            PrimaryButton { objectName: "diagnosticsButton"; tooltip: qsTr("Packs versions and redacted logs for support, without profiles or settings"); text: qsTr("Save diagnostics"); icon: "logs"; secondary: true; enabled: root.bridge; onClicked: diagnosticsDialog.open(); }
            PrimaryButton { text: qsTr("Reload"); icon: "refresh"; secondary: true; enabled: root.bridge; onClicked: root.bridge.refresh() }
            PrimaryButton { text: qsTr("Clear view"); icon: "trash"; danger: true; enabled: root.bridge && root.bridge.totalCount > 0; onClicked: confirmDialog.ask(qsTr("Clear this view? The log file is kept; Reload shows it again."), function() { root.bridge.clear() }, qsTr("Clear")) }
        }

        RowLayout {
            Layout.fillWidth: true
            spacing: 10
            FilterChip { label: qsTr("All events"); value: "all"; count: root.bridge ? root.bridge.totalCount : 0 }
            FilterChip { label: qsTr("Errors"); value: "errors"; count: root.bridge ? root.bridge.errorCount : 0 }
            FilterChip { label: qsTr("Warnings + errors"); value: "warnings"; count: root.bridge ? root.bridge.warningCount : 0 }
            Item { Layout.fillWidth: true }
            Text { text: logList.count + qsTr(" events shown"); color: Theme.dim; font.pixelSize: 11 }
        }

        GlassCard {
            Layout.fillWidth: true
            Layout.fillHeight: true
            padding: 0

            Rectangle {
                anchors.left: parent.left; anchors.right: parent.right; anchors.top: parent.top
                height: 40
                color: Theme.subtle
                radius: Theme.radiusSm
                Rectangle { anchors.left: parent.left; anchors.right: parent.right; anchors.bottom: parent.bottom; height: 1; color: Theme.borderSubtle }
                Text { anchors.left: parent.left; anchors.leftMargin: 16; anchors.verticalCenter: parent.verticalCenter; text: qsTr("LEVEL"); color: Theme.dim; font.pixelSize: 10; font.weight: Font.DemiBold; font.letterSpacing: 0.8 }
                Text { anchors.left: parent.left; anchors.leftMargin: 118; anchors.verticalCenter: parent.verticalCenter; text: qsTr("TIME"); color: Theme.dim; font.pixelSize: 10; font.weight: Font.DemiBold; font.letterSpacing: 0.8 }
                Text { anchors.left: parent.left; anchors.leftMargin: 252; anchors.verticalCenter: parent.verticalCenter; text: qsTr("EVENT"); color: Theme.dim; font.pixelSize: 10; font.weight: Font.DemiBold; font.letterSpacing: 0.8 }
            }

            ListView {
                id: logList
                anchors.fill: parent
                anchors.topMargin: 40
                model: root.bridge ? root.bridge.model : null
                spacing: 0
                clip: true
                boundsBehavior: Flickable.StopAtBounds
                ScrollBar.vertical: ScrollBar {}
                EmptyState { anchors.centerIn: parent; width: Math.min(360, parent.width); visible: logList.count === 0; title: !root.bridge || root.bridge.levelFilter === "all" ? qsTr("A clear activity log") : qsTr("No events at this level"); description: !root.bridge || root.bridge.levelFilter === "all" ? qsTr("Application and automation events will appear here.") : qsTr("Switch the filter to see more events."); icon: "logs" }
                delegate: Rectangle {
                    width: ListView.view.width
                    height: Math.max(44, line.implicitHeight + 22)
                    radius: 0
                    color: index % 2 === 0 ? "transparent" : Theme.input
                    border.color: Theme.borderSubtle
                    Text {
                        id: levelText
                        anchors.left: parent.left; anchors.leftMargin: 16
                        anchors.verticalCenter: parent.verticalCenter
                        width: 86
                        text: language.shown(model.level, language.current)
                        color: model.level === "ERROR" ? Theme.danger : model.level === "WARNING" ? Theme.warning : Theme.success
                        font.pixelSize: 11; font.weight: Font.DemiBold
                    }
                    Text {
                        anchors.left: parent.left; anchors.leftMargin: 118
                        anchors.verticalCenter: parent.verticalCenter
                        width: 116
                        text: language.current === "ru" ? model.time.replace(/^(\d\d)-(\d\d)/, "$2.$1") : model.time
                        color: Theme.dim
                        elide: Text.ElideRight
                        font.family: Theme.monoFamily
                        font.pixelSize: 11
                    }
                    Text {
                        id: line
                        anchors.left: parent.left; anchors.leftMargin: 252
                        anchors.right: parent.right; anchors.rightMargin: 16
                        anchors.verticalCenter: parent.verticalCenter
                        text: language.lines(model.message, language.current)  // the file stays as it is: support reads it
                        textFormat: Text.PlainText
                        color: Theme.muted
                        font.family: Theme.monoFamily
                        font.pixelSize: 12
                        wrapMode: Text.Wrap
                    }
                }
            }
        }
    }
}
