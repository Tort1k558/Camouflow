import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import QtQuick.Dialogs
import theme 1.0
import "../components"

Flickable {
    id: root
    objectName: "scenarioRunsPanel"
    contentWidth: width
    contentHeight: body.implicitHeight + 56
    clip: true
    ScrollBar.vertical: ScrollBar {}
    property string selectedJob: operationsBridge.selectedJob
    property string schedulingSelection: operationsBridge.selectedProfiles
    property bool schedulingExpanded: schedulingSelection !== ""
    property bool filtersActive: operationsBridge.runQuery.trim() !== "" || operationsBridge.runStatus !== ""
    onSchedulingSelectionChanged: if (schedulingSelection !== "") schedulingExpanded = true
    ConfirmDialog { id: confirmation; width: Math.min(460, root.width - 32) }
    WorkspaceDialog {
        id: selectorRepairConfirmation
        objectName: "selectorRepairConfirmation"
        anchors.centerIn: Overlay.overlay
        width: Math.min(620, root.width - 32)
        padding: 24
        title: "Review selector repair"
        property string preview: ""
        contentItem: ScrollView {
            implicitHeight: Math.min(300, root.height - 180)
            TextArea { text: selectorRepairConfirmation.preview; textFormat: TextEdit.PlainText; readOnly: true; wrapMode: TextEdit.Wrap; color: Theme.text; font.pixelSize: 13; background: null }
        }
        footer: DialogActions {
            acceptText: "Save selector"
            onAccepted: { operationsBridge.approveSelectorRepair(true); selectorRepairConfirmation.close() }
            onRejected: selectorRepairConfirmation.close()
        }
        onClosed: operationsBridge.approveSelectorRepair(false)
    }
    Connections {
        target: operationsBridge
        function onSelectorRepairApprovalRequested(preview) {
            selectorRepairConfirmation.preview = preview
            selectorRepairConfirmation.open()
        }
    }
    ColumnLayout {
        id: body
        x: 28; y: 24; width: parent.width - 56; spacing: 16
        RowLayout {
            Layout.fillWidth: true
            PageHeader { title: "Scenario runs"; subtitle: "Schedule, monitor and inspect your executions"; Layout.fillWidth: true }
            PrimaryButton {
                objectName: "toggleRunScheduling"
                text: root.schedulingExpanded ? "Hide scheduling" : "Add jobs"
                icon: root.schedulingExpanded ? "" : "plus"
                secondary: root.schedulingExpanded
                onClicked: root.schedulingExpanded = !root.schedulingExpanded
            }
        }
        ColumnLayout {
            Layout.fillWidth: true; spacing: 12
            Text { Layout.fillWidth: true; text: "Desktop must remain open. Queue starts paused after restart; interrupted jobs are never retried automatically. Pausing prevents new jobs; running steps continue."; color: Theme.muted; wrapMode: Text.WordWrap }
            ColumnLayout {
                objectName: "runSchedulingForm"
                Layout.fillWidth: true
                spacing: 12
                visible: root.schedulingExpanded
                PlainCheckBox { text: "Debug in separate window"; checked: operationsBridge.debugEnabled; onToggled: operationsBridge.setDebugEnabled(checked) }
                RowLayout {
                    Layout.fillWidth: true
                    ColumnLayout {
                        Layout.fillWidth: true; Layout.preferredWidth: 1
                        Text { text: "Profiles"; color: Theme.muted }
                        ScrollView {
                            Layout.fillWidth: true; Layout.preferredHeight: 120
                            Column {
                                width: parent.width
                                Repeater {
                                    model: profilesBridge.selectionModel
                                    PlainCheckBox {
                                        text: model.name
                                        checked: operationsBridge.selectedProfiles.split("\n").indexOf(model.name) >= 0
                                        onClicked: operationsBridge.selectProfile(model.name, checked)
                                    }
                                }
                            }
                        }
                    }
                    ColumnLayout {
                        Layout.fillWidth: true; Layout.preferredWidth: 1
                        Text { text: "Scenario"; color: Theme.muted }
                        PlainComboBox { id: scenario; Layout.fillWidth: true; model: scenariosBridge.model; textRole: "name"; onCountChanged: { var selected = find(scenariosBridge.selectedName); if (selected >= 0) currentIndex = selected } }
                        FormField { id: scheduled; Layout.fillWidth: true; label: "Local time (empty = now)"; placeholder: "YYYY-MM-DD HH:MM" }
                    }
                }
                RowLayout {
                    Layout.fillWidth: true
                    PlainComboBox { id: policy; Layout.preferredWidth: 260; model: ["Keep assigned proxy", "Check assigned proxy; stop if failed", "Replace failed from selected pool"] }
                    FormField { id: pool; Layout.fillWidth: true; label: "Replacement pool"; enabled: policy.currentIndex === 2 }
                    PrimaryButton { text: "Add to queue"; enabled: scenariosBridge.canRun && operationsBridge.selectedProfiles !== "" && scenario.currentIndex >= 0; onClicked: confirmation.ask("Queue these profiles? Scenario steps are saved with the job. Proxy replacement, if selected, persists the new assignment before launch.", function() { operationsBridge.enqueue(operationsBridge.selectedProfiles, scenario.currentText, scheduled.text, ["unchanged", "check", "replace_failed"][policy.currentIndex], pool.text) }, "Add to queue") }
                }
            }
            RowLayout {
                Text { text: "Parallel browsers"; color: Theme.text }
                SpinBox { id: parallel; from: 1; to: 8; value: operationsBridge.parallelism }
                PrimaryButton { text: operationsBridge.paused ? "Resume queue" : "Pause queue"; onClicked: operationsBridge.configure(parallel.value, !operationsBridge.paused) }
                PrimaryButton { text: "Apply limit"; secondary: true; onClicked: operationsBridge.configure(parallel.value, operationsBridge.paused) }
                PrimaryButton { text: "Cancel all"; danger: true; onClicked: confirmation.ask("Cancel queued jobs and request cooperative cancellation of running jobs?", function() { operationsBridge.cancel("") }, "Cancel jobs") }
                PrimaryButton { text: "Clear finished"; secondary: true; onClicked: confirmation.ask("Remove finished queue records? Artifact files will be retained.", function() { operationsBridge.clearFinished() }, "Clear records") }
            }
            RowLayout {
                Layout.fillWidth: true
                SearchBox {
                    objectName: "runSearch"
                    Layout.fillWidth: true
                    Layout.preferredHeight: 44
                    placeholder: "Search scenario, profile or error"
                    text: operationsBridge.runQuery
                    onTextChanged: operationsBridge.setRunFilters(text, operationsBridge.runStatus)
                }
                PlainComboBox {
                    objectName: "runStatusFilter"
                    Layout.preferredWidth: 180
                    model: ["All statuses", "queued", "running", "success", "failed", "canceled", "interrupted"]
                    currentIndex: Math.max(0, model.indexOf(operationsBridge.runStatus))
                    onActivated: operationsBridge.setRunFilters(operationsBridge.runQuery, currentIndex === 0 ? "" : currentText)
                }
                PrimaryButton { text: "Reset filters"; secondary: true; visible: root.filtersActive; onClicked: operationsBridge.setRunFilters("", "") }
            }
            ListView {
                id: queueList
                Component.onDestruction: model = null
                Layout.fillWidth: true; Layout.preferredHeight: Math.min(260, Math.max(140, queueList.count * 70)); clip: true; spacing: 6
                model: operationsBridge.jobsModel
                ScrollBar.vertical: ScrollBar {}
                EmptyState { anchors.centerIn: parent; width: Math.min(360, parent.width); visible: queueList.count === 0; title: root.filtersActive ? "No matching jobs" : "No queued jobs"; description: root.filtersActive ? "Change or reset the filters. Queue controls still apply to all jobs in this workspace." : "Select profiles and a scenario, then add them to the queue."; icon: "play" }
                delegate: Rectangle {
                    width: ListView.view.width; height: 64; radius: 8
                    color: root.selectedJob === model.id ? Theme.subtle : Theme.card
                    border.color: Theme.border
                    RowLayout {
                        anchors.fill: parent; anchors.margins: 10
                        ColumnLayout {
                            Layout.fillWidth: true
                            Text { Layout.fillWidth: true; text: model.scenario + " / " + model.profile; textFormat: Text.PlainText; color: Theme.text; elide: Text.ElideRight }
                            Text { text: model.status + " · " + model.due + " · " + model.duration; textFormat: Text.PlainText; color: Theme.muted; font.pixelSize: 11 }
                        }
                        PrimaryButton { text: "Details"; secondary: true; onClicked: operationsBridge.selectJob(model.id) }
                        PrimaryButton { text: "Cancel"; secondary: true; visible: model.status === "queued" || model.status === "running"; onClicked: operationsBridge.cancel(model.id) }
                    }
                }
            }
            RowLayout {
                visible: root.selectedJob !== ""
                PrimaryButton { text: "Open artifacts"; secondary: true; enabled: root.selectedJob !== ""; onClicked: operationsBridge.openArtifacts(root.selectedJob) }
                PrimaryButton { text: "Screenshot"; secondary: true; enabled: root.selectedJob !== ""; onClicked: operationsBridge.openResultFile(root.selectedJob, "screenshot") }
                PrimaryButton { text: "Trace viewer"; secondary: true; enabled: root.selectedJob !== ""; onClicked: operationsBridge.openResultFile(root.selectedJob, "trace") }
                PrimaryButton { text: "Retry from start"; secondary: true; enabled: root.selectedJob !== ""; onClicked: confirmation.ask("Repeat the entire scenario on this profile? Previously completed actions, payments or submissions may run again. Review the error and artifacts first.", function() { operationsBridge.retry(root.selectedJob) }, "Retry") }
            }
            Text { Layout.fillWidth: true; text: "Artifacts may contain signed-in pages and sensitive data. Open trace.zip with the local Playwright trace viewer; do not upload it to untrusted services."; color: Theme.muted; wrapMode: Text.WordWrap }
            RowLayout {
                Layout.fillWidth: true
                visible: operationsBridge.selectorRepairAvailable
                Text { Layout.fillWidth: true; wrapMode: Text.WordWrap; text: "A replacement selector was verified on the failed page. Review before saving."; textFormat: Text.PlainText; color: Theme.muted }
                PrimaryButton { objectName: "reviewSelectorRepair"; text: "Review repair"; onClicked: operationsBridge.requestSelectorRepair(root.selectedJob) }
            }
            RowLayout {
                Layout.fillWidth: true
                Text { Layout.fillWidth: true; text: "Local history"; color: Theme.text; font.pixelSize: 16; font.weight: Font.DemiBold }
                PrimaryButton { text: "Clear history"; secondary: true; onClicked: confirmation.ask("Clear local run history for this workspace? Artifact files will be retained.", function() { operationsBridge.clearHistory() }, "Clear history") }
            }
            ListView {
                id: historyList
                Component.onDestruction: model = null
                Layout.fillWidth: true; Layout.preferredHeight: 220; clip: true; spacing: 6
                model: operationsBridge.historyModel
                ScrollBar.vertical: ScrollBar {}
                EmptyState { anchors.centerIn: parent; width: Math.min(360, parent.width); visible: historyList.count === 0; title: root.filtersActive ? "No matching history" : "No local run history"; description: root.filtersActive ? "Search covers retained history; up to 120 matching results are shown." : "Finished queue jobs will appear here even after queue cleanup."; icon: "clock" }
                delegate: Rectangle {
                    width: ListView.view.width; height: 66; radius: 8
                    color: root.selectedJob === model.id ? Theme.subtle : Theme.card
                    border.color: Theme.border
                    RowLayout {
                        anchors.fill: parent; anchors.margins: 10
                        ColumnLayout {
                            Layout.fillWidth: true
                            Text { Layout.fillWidth: true; text: model.scenario + " / " + model.profile; textFormat: Text.PlainText; color: Theme.text; elide: Text.ElideRight }
                            Text { text: model.status + " · " + model.finished + " · " + model.duration; textFormat: Text.PlainText; color: Theme.muted; font.pixelSize: 11 }
                            Text { visible: !!model.error; Layout.fillWidth: true; text: model.error; textFormat: Text.PlainText; color: Theme.danger; font.pixelSize: 11; elide: Text.ElideRight }
                        }
                        PrimaryButton { text: "Details"; secondary: true; onClicked: operationsBridge.selectJob(model.id) }
                        PrimaryButton { text: "Artifacts"; secondary: true; enabled: !!model.artifacts; onClicked: operationsBridge.openArtifacts(model.id) }
                    }
                }
            }
            ScrollView {
                visible: operationsBridge.details !== ""
                Layout.fillWidth: true; Layout.preferredHeight: 250
                TextArea { text: operationsBridge.details; readOnly: true; selectByMouse: true; color: Theme.text; wrapMode: TextEdit.Wrap }
            }
        }
    }
}
