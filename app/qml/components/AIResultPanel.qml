import QtQuick
import QtQuick.Controls
import QtQuick.Dialogs
import QtQuick.Layouts
import theme 1.0

GlassCard {
    id: root
    objectName: "aiResultPanel"
    padding: 22
    implicitHeight: content.implicitHeight + 44
    property bool detailsOpen: false
    property int outputIndex: 0
    readonly property var every: aiBridge.outputPreviews
    readonly property var texts: every.filter(item => item.format !== "table")
    readonly property var outputs: every.filter(item => item.format === "table")
    function titled(name) { var text = name.replace(/_/g, " "); return text.charAt(0).toUpperCase() + text.slice(1) }
    readonly property var preview: outputs.length > 0 ? outputs[Math.min(outputIndex, outputs.length - 1)] : null
    Connections { target: aiBridge; function onChanged() { if (root.outputIndex >= root.outputs.length) root.outputIndex = 0 } }
    FileDialog { id: exportDialog; title: qsTr("Export results"); fileMode: FileDialog.SaveFile; nameFilters: root.preview && root.preview.format === "table" ? ["Excel (*.xlsx)", "CSV (*.csv)", "JSON (*.json)"] : root.preview && root.preview.format === "text" ? [qsTr("Text") + " (*.txt)", "JSON (*.json)"] : ["JSON (*.json)"]; onAccepted: aiBridge.exportResults(selectedFile.toString(), root.preview ? root.preview.name : "") }

    ColumnLayout {
        id: content; anchors.left: parent.left; anchors.right: parent.right; spacing: 16
        RowLayout {
            Layout.fillWidth: true
            Text { Layout.fillWidth: true; text: qsTr("Result"); color: Theme.text; font.pixelSize: 20; font.weight: Font.DemiBold }
            PrimaryButton { objectName: "aiExportButton"; text: root.preview && root.preview.format === "table" ? qsTr("Save the table") : qsTr("Save the result"); icon: "save"; secondary: true; visible: root.outputs.length > 0 || root.detailsOpen && root.every.length > 0; tooltip: qsTr("Excel and CSV take the table you see. JSON takes all results."); onClicked: exportDialog.open() }
        }
        TextEdit {
            objectName: "aiAnswer"; Layout.fillWidth: true; visible: text !== ""
            text: aiBridge.outcome === "error" ? language.shown(aiBridge.answerText, language.current) : aiBridge.answerText; textFormat: TextEdit.PlainText; readOnly: true; selectByMouse: true; wrapMode: TextEdit.Wrap; color: Theme.text; font.pixelSize: 15
        }
        Repeater {
            model: root.texts
            delegate: RowLayout {
                required property var modelData
                Layout.fillWidth: true; spacing: 14
                Text { Layout.preferredWidth: 150; Layout.alignment: Qt.AlignTop; topPadding: 9; text: root.titled(modelData.name); color: Theme.muted; font.pixelSize: 12; font.weight: Font.DemiBold; elide: Text.ElideRight }
                Rectangle {
                    Layout.fillWidth: true; Layout.preferredHeight: Math.min(200, value.implicitHeight); color: Theme.input; radius: Theme.radiusSm; clip: true
                    ScrollView {
                        anchors.fill: parent
                        TextArea { id: value; objectName: "aiTextResult"; text: modelData.text; readOnly: true; selectByMouse: true; wrapMode: TextEdit.Wrap; color: Theme.text; font.pixelSize: 13; padding: 9; background: null }
                    }
                }
            }
        }
        PlainComboBox { plain: true;
            objectName: "aiOutputSelector"; Layout.fillWidth: true; visible: root.outputs.length > 1
            model: root.outputs; textRole: "name"; currentIndex: root.outputIndex
            onActivated: function(index) { root.outputIndex = index }
        }
        RowLayout {
            visible: root.preview !== null; Layout.fillWidth: true
            Text { text: root.preview ? root.preview.name : ""; color: Theme.muted; font.pixelSize: 12; font.weight: Font.DemiBold }
            Item { Layout.fillWidth: true }
            Text { text: root.preview && root.preview.format === "table" ? language.counted(root.preview.count, "row", language.current) + " · " + language.counted(root.preview.columns.length, "column", language.current) : qsTr("Text"); color: Theme.dim; font.pixelSize: 11 }
        }
        Rectangle {
            Layout.fillWidth: true
            Layout.preferredHeight: root.preview && root.preview.format === "table" ? Math.min(258, 42 + Math.min(30, root.preview.count) * 54) : 0
            visible: root.preview !== null && root.preview.format === "table"
            color: Theme.input; border.color: Theme.border; radius: Theme.radiusSm; clip: true
            Flickable {
                id: tableScroll; objectName: "aiResultTable"
                anchors.fill: parent; anchors.margins: 1; clip: true
                contentWidth: table.implicitWidth; contentHeight: table.implicitHeight
                boundsBehavior: Flickable.StopAtBounds
                ScrollBar.vertical: ScrollBar {}
                ScrollBar.horizontal: ScrollBar {}
                GridLayout {
                    id: table
                    columns: root.preview ? Math.max(1, root.preview.columns.length) : 1
                    columnSpacing: 1; rowSpacing: 1
                    readonly property real cellWidth: Math.max(160, (tableScroll.width - 2) / columns)
                    Repeater {
                        model: root.preview ? root.preview.columns : []
                        delegate: Rectangle {
                            required property var modelData
                            Layout.preferredWidth: table.cellWidth; Layout.preferredHeight: 40; color: Theme.subtle
                            Text { anchors.fill: parent; anchors.margins: 10; text: modelData; color: Theme.text; font.pixelSize: 12; font.weight: Font.DemiBold; elide: Text.ElideRight; verticalAlignment: Text.AlignVCenter }
                        }
                    }
                    Repeater {
                        model: root.preview ? root.preview.cells : []
                        delegate: TextArea {
                            required property var modelData
                            Layout.preferredWidth: table.cellWidth; Layout.preferredHeight: 53
                            text: modelData; readOnly: true; selectByMouse: true; wrapMode: TextEdit.Wrap; clip: true
                            color: Theme.text; font.pixelSize: 12; padding: 10
                            background: Rectangle { color: Theme.card }
                        }
                    }
                }
            }
        }
        Text { visible: root.preview !== null && root.preview.format === "table" && root.preview.count > 30; text: qsTr("Preview shows the first 30 rows. Export includes every row."); color: Theme.dim; font.pixelSize: 11 }
        Text {
            Layout.fillWidth: true; readonly property string source: root.every.length > 0 ? root.every[0].source : ""; visible: source !== ""
            text: qsTr("Source: ") + source; textFormat: Text.PlainText
            color: Theme.dim; font.pixelSize: 11; wrapMode: Text.WrapAnywhere
        }
        PrimaryButton { objectName: "aiResultDetails"; text: root.detailsOpen ? qsTr("Hide technical details") : qsTr("Technical details"); secondary: true; onClicked: root.detailsOpen = !root.detailsOpen }
        ColumnLayout {
            Layout.fillWidth: true; visible: root.detailsOpen; spacing: 10
            Text { Layout.fillWidth: true; text: aiBridge.resultText; textFormat: Text.PlainText; color: Theme.muted; font.pixelSize: 12; wrapMode: Text.WordWrap; visible: root.every.length > 0 }
            ScrollView {
                Layout.fillWidth: true; Layout.preferredHeight: 200; visible: aiBridge.outputsJson !== ""
                TextArea { text: aiBridge.outputsJson; readOnly: true; selectByMouse: true; wrapMode: TextEdit.Wrap; color: Theme.text; font.family: Theme.monoFamily; font.pixelSize: 12 }
            }
        }
    }
}
