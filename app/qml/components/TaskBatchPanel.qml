import QtQuick
import QtQuick.Controls
import QtQuick.Dialogs
import QtQuick.Layouts
import theme 1.0

ColumnLayout {
    id: root
    objectName: "taskBatchPanel"
    property string profileName: ""
    property bool canRun: false
    property bool expanded: false
    readonly property var rows: tasksBridge.csvRows
    readonly property int duplicateCount: rows.filter(function(row) { return row.duplicate > 0 }).length
    readonly property int runCount: rows.length - (skipDuplicates.checked ? duplicateCount : 0)
    readonly property string delimiter: separator.currentIndex === 0 ? "," : ";"
    Layout.fillWidth: true
    spacing: 12

    FileDialog { id: importDialog; title: qsTr("Import task inputs"); nameFilters: [qsTr("Tables") + " (*.xlsx *.xlsm *.csv *.txt)"]; onAccepted: tasksBridge.importCsv(selectedFile.toString(), root.delimiter) }
    FileDialog { id: templateDialog; title: qsTr("Save CSV template"); fileMode: FileDialog.SaveFile; nameFilters: ["CSV (*.csv)"]; onAccepted: tasksBridge.exportCsvTemplate(selectedFile.toString(), root.delimiter) }
    ConfirmDialog { id: confirmation; objectName: "taskBatchConfirmation"; destructive: false }

    Rectangle { Layout.fillWidth: true; implicitHeight: 1; color: Theme.border }
    PrimaryButton { objectName: "expandTaskBatch"; text: root.expanded ? qsTr("Hide the table") : qsTr("Run from a table"); secondary: true; onClicked: root.expanded = !root.expanded }
    ColumnLayout {
        Layout.fillWidth: true; visible: root.expanded; spacing: 12
        Text { Layout.fillWidth: true; text: qsTr("One row, one run"); color: Theme.text; font.pixelSize: 16; font.weight: Font.DemiBold }
        Text { Layout.fillWidth: true; text: qsTr("Take a table from Excel: its first line has the names of the fields, every other line is one run. Save the template to see the names. Up to 200 lines, and every line is checked before the start."); color: Theme.muted; font.pixelSize: 12; wrapMode: Text.WordWrap }
        RowLayout {
            Layout.fillWidth: true
            PlainComboBox { id: separator; objectName: "taskCsvSeparator"; model: ["Comma (,)", "Semicolon (;)"]; enabled: root.rows.length === 0; Component.onCompleted: currentIndex = tasksBridge.excelDivider() === ";" ? 1 : 0 }
            PrimaryButton { text: qsTr("Save the template"); secondary: true; onClicked: templateDialog.open() }
            PrimaryButton { text: root.rows.length ? qsTr("Choose another table") : qsTr("Choose a table"); secondary: true; onClicked: importDialog.open() }
        }
        Text { Layout.fillWidth: true; visible: root.rows.length > 0; text: tasksBridge.csvName + " · " + language.counted(root.rows.length, "row", language.current) + " · " + root.duplicateCount + qsTr(" duplicates"); textFormat: Text.PlainText; color: Theme.text; wrapMode: Text.WordWrap }
        ListView {
            objectName: "taskCsvPreview"
            Layout.fillWidth: true; Layout.preferredHeight: Math.min(180, root.rows.length * 42)
            model: root.rows; clip: true; ScrollBar.vertical: ScrollBar {}
            delegate: Text {
                required property var modelData
                width: ListView.view.width; height: 42
                text: qsTr("Row ") + modelData.row + (modelData.duplicate ? qsTr(" (same as ") + modelData.duplicate + ")" : "") + "  " + modelData.summary
                textFormat: Text.PlainText; elide: Text.ElideRight; verticalAlignment: Text.AlignVCenter
                color: modelData.duplicate ? Theme.muted : Theme.text; font.pixelSize: 12
            }
        }
        PlainCheckBox { id: skipDuplicates; objectName: "taskCsvSkipDuplicates"; visible: root.duplicateCount > 0; text: qsTr("Skip rows with identical inputs"); checked: false }
        Text { Layout.fillWidth: true; visible: root.rows.length > 0; text: qsTr("Rows run sequentially on this profile. A failed row does not stop other rows; nothing is automatically retried. Write file results get separate run folders. Scripts and website changes are not isolated."); color: Theme.muted; font.pixelSize: 12; wrapMode: Text.WordWrap }
        PrimaryButton {
            objectName: "queueTaskBatch"; visible: root.rows.length > 0
            text: qsTr("Queue ") + language.counted(root.runCount, "row", language.current); icon: "play"; enabled: root.canRun && root.runCount > 0
            onClicked: {
                var profile = root.profileName
                var skip = skipDuplicates.checked
                confirmation.ask(qsTr("Queue ") + language.counted(root.runCount, "row", language.current) + qsTr(" on “") + profile + qsTr("”? Website changes may be irreversible. Other rows continue after a failure. Inputs are saved in the local queue. Resume the queue separately; keep the app open."), function() {
                    if (tasksBridge.runBatch(profile, skip)) appState.setPage("ScenarioRuns")
                }, qsTr("Queue batch"))
            }
        }
    }
    ColumnLayout {
        Layout.fillWidth: true; visible: tasksBridge.batchRuns.length > 0; spacing: 8
        RowLayout {
            Layout.fillWidth: true
            Text { Layout.fillWidth: true; text: qsTr("Latest batch · ") + tasksBridge.batchRuns.filter(function(row) { return ["success", "failed", "canceled", "interrupted"].indexOf(row.status) >= 0 }).length + "/" + tasksBridge.batchRuns.length + qsTr(" finished"); color: Theme.text; font.pixelSize: 14 }
            PrimaryButton { text: qsTr("Results folder"); secondary: true; onClicked: tasksBridge.openBatchOutputs() }
        }
        ListView {
            objectName: "taskBatchRuns"
            Layout.fillWidth: true; Layout.preferredHeight: Math.min(240, tasksBridge.batchRuns.length * 48)
            model: tasksBridge.batchRuns; clip: true; ScrollBar.vertical: ScrollBar {}
            delegate: RowLayout {
                required property var modelData
                width: ListView.view.width; height: 48
                Text { Layout.fillWidth: true; text: qsTr("Row ") + modelData.batch_row + " · " + language.shown(modelData.status, language.current) + (modelData.error ? " — " + language.shown(modelData.error, language.current) : ""); textFormat: Text.PlainText; elide: Text.ElideRight; color: modelData.status === "failed" ? Theme.warning : Theme.muted; font.pixelSize: 12 }
                PrimaryButton { text: qsTr("Details"); secondary: true; onClicked: tasksBridge.inspectBatchRun(modelData.id) }
            }
        }
    }
}
