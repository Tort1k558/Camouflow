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
        title: qsTr("Review selector repair")
        property string preview: ""
        contentItem: ScrollView {
            implicitHeight: Math.min(300, root.height - 180)
            TextArea { text: selectorRepairConfirmation.preview; textFormat: TextEdit.PlainText; readOnly: true; wrapMode: TextEdit.Wrap; color: Theme.text; font.pixelSize: 13; background: null }
        }
        footer: DialogActions {
            acceptText: qsTr("Save selector")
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
    readonly property var chosen: operationsBridge.selectedProfiles === "" ? [] : operationsBridge.selectedProfiles.split("\n")
    readonly property var policies: ["unchanged", "check", "replace_failed"]
    function submit(now) {
        var policy_ = policies[policy.currentIndex]
        function go() {
            var ok = now ? operationsBridge.runNow(operationsBridge.selectedProfiles, scenario.currentText, policy_, pool.text)
                         : operationsBridge.addToQueue(operationsBridge.selectedProfiles, scenario.currentText, scheduled.text, policy_, pool.text)
            if (ok) root.schedulingExpanded = false
        }
        var notes = []
        if (now && operationsBridge.paused && operationsBridge.waitingJobs > 0)
            notes.push(operationsBridge.waitingJobs + (operationsBridge.waitingJobs === 1 ? " earlier job is" : " earlier jobs are") + " waiting in the queue and will start too.")
        if (policy.currentIndex === 2)
            notes.push("A failed proxy will be replaced from the pool, and the profile keeps the new one.")
        if (notes.length) confirmation.ask(notes.join("\n\n"), go, now ? qsTr("Run now") : qsTr("Add to queue"))
        else go()
    }
    component StatusChip: Rectangle {
        property string status: ""
        readonly property color tone: status === "success" ? Theme.success : status === "running" ? Theme.blue : status === "failed" || status === "interrupted" ? Theme.danger : Theme.muted
        implicitWidth: 92; implicitHeight: 24; radius: 12
        color: Qt.rgba(tone.r, tone.g, tone.b, 0.12)
        Text { anchors.centerIn: parent; text: language.shown(parent.status.charAt(0).toUpperCase() + parent.status.slice(1), language.current); textFormat: Text.PlainText; color: parent.tone; font.pixelSize: 11; font.weight: Font.DemiBold }
    }
    component RunRow: Rectangle {
        id: runRow
        property bool inQueue: false  // dates stay in one column with and without the Cancel button
        property string jobId: ""
        property string scenarioName: ""
        property string profileName: ""
        property string status: ""
        property string moment: ""
        property string duration: ""
        property string error: ""
        property string page: ""  // of a list of pages
        readonly property string place: [page.replace(/^https?:\/\/(www\.)?/, ""), profileName].filter(part => part !== "").join(" · ")
        property int files: 0
        property bool first: false
        height: 56
        color: root.selectedJob === jobId ? Theme.selection : rowHover.hovered ? Theme.input : Theme.card
        HoverHandler { id: rowHover }
        Rectangle { visible: !runRow.first; width: parent.width; height: 1; color: Theme.borderSubtle }
        RowLayout {
            anchors.fill: parent; anchors.leftMargin: 14; anchors.rightMargin: 12; spacing: 14
            StatusChip { status: runRow.status }
            ColumnLayout {
                Layout.fillWidth: true; spacing: 2
                Text { Layout.fillWidth: true; text: language.scenario(runRow.scenarioName, language.current); textFormat: Text.PlainText; color: Theme.text; font.pixelSize: 14; font.weight: Font.DemiBold; elide: Text.ElideRight }
                Text { Layout.fillWidth: true; objectName: "runPlace"; text: runRow.place + (runRow.error ? " · " + language.shown(runRow.error, language.current) : ""); textFormat: Text.PlainText; color: runRow.error ? Theme.danger : Theme.muted; font.pixelSize: 11; elide: Text.ElideRight }
            }
            PrimaryButton { objectName: "openRunResult"; Layout.preferredHeight: 32; visible: runRow.files > 0; icon: "folder"; text: qsTr("Open result"); onClicked: operationsBridge.openResults(runRow.jobId) }
            Text { text: runRow.moment; textFormat: Text.PlainText; color: Theme.muted; font.pixelSize: 12 }
            Text { Layout.preferredWidth: 72; horizontalAlignment: Text.AlignRight; text: language.took(runRow.duration, language.current); textFormat: Text.PlainText; color: Theme.muted; font.pixelSize: 12 }
            PrimaryButton { Layout.preferredHeight: 32; text: qsTr("Details"); secondary: true; onClicked: operationsBridge.selectJob(runRow.jobId) }
            PrimaryButton { Layout.preferredHeight: 32; text: qsTr("Cancel"); secondary: true; readonly property bool possible: runRow.status === "queued" || runRow.status === "running"; visible: possible || runRow.inQueue; opacity: possible ? 1 : 0; enabled: possible; onClicked: operationsBridge.cancel(runRow.jobId) }
        }
    }
    PlainMenu {
        id: queueMenu
        parent: queueMenuButton; y: queueMenuButton.height
        PlainMenuItem { text: qsTr("Cancel all jobs"); onTriggered: confirmation.ask(qsTr("Cancel waiting jobs and ask running jobs to stop?"), function() { operationsBridge.cancel("") }, qsTr("Cancel jobs")) }
        PlainMenuItem { text: qsTr("Clear finished jobs"); onTriggered: confirmation.ask(qsTr("Remove finished jobs from the queue? Result files are kept."), function() { operationsBridge.clearFinished() }, qsTr("Clear")) }
        PlainMenuItem { text: qsTr("Clear history"); onTriggered: confirmation.ask(qsTr("Clear the run history of this workspace? Result files are kept."), function() { operationsBridge.clearHistory() }, qsTr("Clear history")) }
    }
    ColumnLayout {
        id: body
        x: 28; y: 20; width: parent.width - 56; spacing: 14
        RowLayout {
            Layout.fillWidth: true; spacing: 8
            PageHeader { Layout.fillWidth: true; height: 64; title: qsTr("Runs"); subtitle: qsTr("Run a scenario on one or many profiles. Keep the app open while jobs run.") }
            PrimaryButton {
                objectName: "toggleRunScheduling"
                text: root.schedulingExpanded ? qsTr("Close") : qsTr("New run")
                icon: root.schedulingExpanded ? "" : "plus"
                secondary: root.schedulingExpanded
                onClicked: root.schedulingExpanded = !root.schedulingExpanded
            }
        }
        Rectangle {
            objectName: "runSchedulingForm"
            Layout.fillWidth: true
            visible: root.schedulingExpanded
            implicitHeight: form.implicitHeight + 36
            radius: Theme.radius; color: Theme.card; border.color: Theme.border
            property bool advanced: false
            id: runForm
            ColumnLayout {
                id: form
                x: 18; y: 18; width: parent.width - 36; spacing: 14
                RowLayout {
                    Layout.fillWidth: true; spacing: 24
                    ColumnLayout {
                        Layout.fillWidth: true; Layout.preferredWidth: 1; Layout.alignment: Qt.AlignTop; spacing: 6
                        Text { text: qsTr("Scenario"); color: Theme.text; font.pixelSize: 13; font.weight: Font.DemiBold }
                        PlainComboBox { scenarios: true; plain: true; id: scenario; objectName: "runScenario"; Layout.fillWidth: true; model: scenariosBridge.model; textRole: "name"; onCountChanged: { var selected = find(scenariosBridge.selectedName); if (selected >= 0) currentIndex = selected } }
                        PrimaryButton { Layout.topMargin: 6; text: runForm.advanced ? qsTr("Fewer options") : qsTr("Schedule, proxy and debug options"); secondary: true; onClicked: runForm.advanced = !runForm.advanced }
                    }
                    ColumnLayout {
                        Layout.fillWidth: true; Layout.preferredWidth: 1; Layout.alignment: Qt.AlignTop; spacing: 6
                        RowLayout {
                            Layout.fillWidth: true
                            Text { Layout.fillWidth: true; text: root.chosen.length ? qsTr("Selected profiles: ") + root.chosen.length : qsTr("Profiles"); color: Theme.text; font.pixelSize: 13; font.weight: Font.DemiBold }
                            Text { visible: root.chosen.length > 0; text: qsTr("Clear"); color: Theme.primaryLight; font.pixelSize: 12; font.weight: Font.DemiBold; MouseArea { anchors.fill: parent; cursorShape: Qt.PointingHandCursor; onClicked: operationsBridge.clearSelection() } }
                        }
                        Rectangle {
                            Layout.fillWidth: true; Layout.preferredHeight: 132
                            radius: Theme.radiusSm; color: Theme.input; border.color: Theme.border
                            ListView {
                                id: runProfiles
                                anchors.fill: parent; anchors.margins: 6; clip: true
                                model: profilesBridge.selectionModel
                                ScrollBar.vertical: ScrollBar {}
                                NoProfilesHint { anchors.centerIn: parent; width: parent.width - 16; count: runProfiles.count }
                                delegate: PlainCheckBox {
                                    width: ListView.view.width
                                    text: model.name
                                    checked: root.chosen.indexOf(model.name) >= 0
                                    onClicked: operationsBridge.selectProfile(model.name, checked)
                                }
                            }
                        }
                    }
                }
                GridLayout {
                    visible: runForm.advanced
                    Layout.fillWidth: true; columns: 3; columnSpacing: 16; rowSpacing: 12
                    FormField { id: scheduled; Layout.fillWidth: true; label: qsTr("Start at (empty = as soon as possible)"); placeholder: qsTr("YYYY-MM-DD HH:MM") }
                    ColumnLayout {
                        Layout.fillWidth: true; spacing: 6
                        Text { text: qsTr("Proxy before start"); color: Theme.text; font.pixelSize: 12; font.weight: Font.DemiBold }
                        PlainComboBox { id: policy; Layout.fillWidth: true; model: ["Use the assigned proxy", "Check it, stop if it fails", "Replace it from a pool if it fails"] }
                    }
                    FormField { id: pool; Layout.fillWidth: true; label: qsTr("Pool for replacement"); enabled: policy.currentIndex === 2 }
                    PlainCheckBox { Layout.columnSpan: 3; text: qsTr("Debug step by step in a separate window"); checked: operationsBridge.debugEnabled; onToggled: operationsBridge.setDebugEnabled(checked) }
                }
                Text {
                    objectName: "runsOneAddress"
                    readonly property int bare: several ? profilesBridge.openWithoutProxy(root.chosen) : 0
                    readonly property bool several: root.chosen.length > 1
                    visible: bare > 0; Layout.fillWidth: true; wrapMode: Text.WordWrap; textFormat: Text.PlainText; color: Theme.warning; font.pixelSize: 12
                    text: qsTr("Profiles without a proxy: ") + bare + qsTr(". Sites will see one address for all of them and can connect the accounts.")
                }
                RowLayout {
                    Layout.fillWidth: true; spacing: 8
                    Item { Layout.fillWidth: true }
                    readonly property bool ready: scenariosBridge.canRun && root.chosen.length > 0 && scenario.currentIndex >= 0
                    PrimaryButton { objectName: "addToQueue"; text: scheduled.text.trim() !== "" ? qsTr("Schedule") : qsTr("Add to queue"); secondary: scheduled.text.trim() === ""; enabled: parent.ready; onClicked: root.submit(false) }
                    PrimaryButton { objectName: "runNow"; visible: scheduled.text.trim() === ""; text: root.chosen.length > 1 ? qsTr("Run on ") + language.counted(root.chosen.length, "profile", language.current) : qsTr("Run now"); icon: "play"; enabled: parent.ready; onClicked: root.submit(true) }
                }
            }
        }
        Repeater {
            model: operationsBridge.repeats
            delegate: Rectangle {
                id: repeatRow
                required property var modelData
                objectName: "repeatRow"
                readonly property bool shownCheck: modelData.checked !== "" && modelData.failedIn === ""
                Layout.fillWidth: true; Layout.preferredHeight: 56 + (modelData.news ? 20 : 0) + (modelData.failedIn ? 18 : 0) + (repeatRow.shownCheck ? 18 : 0)
                radius: Theme.radiusSm; color: modelData.news ? Theme.selection : Theme.card; border.color: modelData.news ? Theme.primary : Theme.border
                RowLayout {
                    anchors.fill: parent; anchors.leftMargin: 16; anchors.rightMargin: 10; spacing: 10
                    ColumnLayout {
                        Layout.fillWidth: true; spacing: 2
                        Text { Layout.fillWidth: true; text: language.scenario(repeatRow.modelData.scenario, language.current) + " · " + (repeatRow.modelData.addresses > 1 ? language.counted(repeatRow.modelData.addresses, "address", language.current) : language.counted(repeatRow.modelData.profiles, "profile", language.current)); textFormat: Text.PlainText; color: Theme.text; font.pixelSize: 14; font.weight: Font.DemiBold; elide: Text.ElideRight }
                        Text { objectName: "repeatNews"; Layout.fillWidth: true; visible: repeatRow.modelData.news !== ""; text: qsTr("Changed ") + repeatRow.modelData.newsTime + " · " + language.answer(repeatRow.modelData.scenario, repeatRow.modelData.news, language.current); textFormat: Text.PlainText; color: Theme.text; font.pixelSize: 13; elide: Text.ElideRight }
                        Text { Layout.fillWidth: true; text: language.shown(repeatRow.modelData.every, language.current) + (repeatRow.modelData.next ? qsTr(", next at ") + repeatRow.modelData.next : "") + (repeatRow.modelData.note ? ". " + language.shown(repeatRow.modelData.note, language.current) : ""); textFormat: Text.PlainText; color: repeatRow.modelData.note ? Theme.warning : Theme.muted; font.pixelSize: 12; elide: Text.ElideRight }
                        Text { objectName: "repeatChecked"; Layout.fillWidth: true; visible: repeatRow.shownCheck; text: qsTr("Checked at ") + repeatRow.modelData.checked + (repeatRow.modelData.answer ? ": " + language.answer(repeatRow.modelData.scenario, language.shown(repeatRow.modelData.answer, language.current), language.current) : ""); textFormat: Text.PlainText; color: Theme.success; font.pixelSize: 12; elide: Text.ElideRight }
                        Text { objectName: "repeatFailed"; Layout.fillWidth: true; visible: repeatRow.modelData.failedIn !== ""; text: qsTr("The last run did not work in ") + repeatRow.modelData.failedIn + (repeatRow.modelData.failedWhy ? ": " + language.shown(repeatRow.modelData.failedWhy, language.current) : ""); textFormat: Text.PlainText; color: Theme.danger; font.pixelSize: 12; elide: Text.ElideRight }
                    }
                    PrimaryButton { objectName: "openRepeat"; Layout.preferredHeight: 36; visible: repeatRow.modelData.table; icon: "folder"; text: qsTr("Open the table"); onClicked: operationsBridge.openRepeat(repeatRow.modelData.id) }
                    PrimaryButton { objectName: "editRepeat"; Layout.preferredHeight: 36; secondary: true; text: qsTr("Change"); onClicked: if (tasksBridge.editRepeat(repeatRow.modelData.id)) appState.setPage("Tasks") }
                    PrimaryButton { objectName: "stopRepeat"; Layout.preferredHeight: 36; secondary: true; text: qsTr("Stop repeating"); onClicked: operationsBridge.stopRepeat(repeatRow.modelData.id) }
                }
            }
        }
        PlainCheckBox {
            objectName: "repeatWithWindows"
            visible: autostartBridge.available && operationsBridge.repeats.length > 0
            text: qsTr("Open CamouFlow together with Windows, so that tasks go on after a restart")
            checked: autostartBridge.enabled
            onToggled: autostartBridge.setEnabled(checked)
        }
        PlainCheckBox {
            objectName: "repeatAwake"
            visible: operationsBridge.repeats.length > 0
            text: qsTr("Do not let the computer fall asleep while tasks repeat")
            checked: awakeBridge.enabled
            onToggled: awakeBridge.setEnabled(checked)
        }
        Rectangle {
            objectName: "launchBar"
            readonly property var launch: operationsBridge.lastLaunch
            Layout.fillWidth: true; Layout.preferredHeight: 56
            visible: launch.total > 1
            radius: Theme.radiusSm; color: Theme.selection; border.color: Theme.primary
            RowLayout {
                anchors.fill: parent; anchors.leftMargin: 16; anchors.rightMargin: 10; spacing: 10
                ColumnLayout {
                    Layout.fillWidth: true; spacing: 2
                    Text { Layout.fillWidth: true; text: language.scenario(parent.parent.parent.launch.scenario, language.current) + " · " + (parent.parent.parent.launch.addresses > 1 ? language.counted(parent.parent.parent.launch.addresses, "address", language.current) : language.counted(parent.parent.parent.launch.total, "profile", language.current)); textFormat: Text.PlainText; color: Theme.text; font.pixelSize: 14; font.weight: Font.DemiBold; elide: Text.ElideRight }
                    Text { objectName: "launchState"; Layout.fillWidth: true; readonly property var launch: parent.parent.parent.launch; text: [qsTr("ready: ") + launch.ready, launch.failed ? qsTr("with an error: ") + launch.failed : "", launch.waiting ? qsTr("still going: ") + launch.waiting : ""].filter(function(part) { return part !== "" }).join(", "); color: launch.failed ? Theme.danger : Theme.muted; font.pixelSize: 12; elide: Text.ElideRight }
                }
                PrimaryButton {
                    objectName: "retryFailed"; Layout.preferredHeight: 36; secondary: true; icon: "refresh"
                    readonly property var launch: parent.parent.launch
                    visible: launch.again > 0 && launch.waiting === 0; text: qsTr("Repeat what failed: ") + launch.again
                    onClicked: confirmation.ask(qsTr("Run once more only what did not work? What it managed to do on the site before the error will be done again."), function() { operationsBridge.retryFailed() }, qsTr("Run again"))
                }
                PrimaryButton { objectName: "openLaunch"; Layout.preferredHeight: 36; visible: parent.parent.launch.files > 0; icon: "folder"; text: qsTr("Open the result of all"); onClicked: operationsBridge.openLaunch() }
            }
        }
        Rectangle {
            objectName: "queuePausedBar"
            Layout.fillWidth: true; Layout.preferredHeight: 46
            visible: operationsBridge.paused && operationsBridge.waitingJobs > 0
            radius: Theme.radiusSm; color: Theme.sidebar
            RowLayout {
                anchors.fill: parent; anchors.leftMargin: 16; anchors.rightMargin: 6
                Text { Layout.fillWidth: true; text: qsTr("Queue is paused. ") + operationsBridge.waitingJobs + (operationsBridge.waitingJobs === 1 ? qsTr(" job is waiting.") : qsTr(" jobs are waiting.")); color: Theme.sidebarText; font.pixelSize: 13; elide: Text.ElideRight }
                PrimaryButton { objectName: "resumeQueue"; Layout.preferredHeight: 34; text: qsTr("Resume"); icon: "play"; onClicked: operationsBridge.configure(operationsBridge.parallelism, false) }
            }
        }
        RowLayout {
            Layout.fillWidth: true; spacing: 8
            SearchBox {
                objectName: "runSearch"
                Layout.fillWidth: true; Layout.preferredHeight: 40
                placeholder: qsTr("Search scenario, profile or error")
                text: operationsBridge.runQuery
                onTextChanged: operationsBridge.setRunFilters(text, operationsBridge.runStatus)
            }
            PlainComboBox {
                objectName: "runStatusFilter"
                Layout.preferredWidth: 150
                model: ["All statuses", "queued", "running", "success", "failed", "canceled", "interrupted"]
                currentIndex: Math.max(0, model.indexOf(operationsBridge.runStatus))
                onActivated: operationsBridge.setRunFilters(operationsBridge.runQuery, currentIndex === 0 ? "" : currentText)
            }
            PrimaryButton { text: qsTr("Reset"); secondary: true; visible: root.filtersActive; onClicked: operationsBridge.setRunFilters("", "") }
            PlainComboBox {
                id: parallel
                objectName: "parallelLimit"
                Layout.preferredWidth: 172
                model: ["1 browser at once", "2 browsers at once", "3 browsers at once", "4 browsers at once", "5 browsers at once", "6 browsers at once", "7 browsers at once", "8 browsers at once"]
                currentIndex: operationsBridge.parallelism - 1
                onActivated: function(index) { operationsBridge.configure(index + 1, operationsBridge.paused) }
            }
            PrimaryButton { visible: !operationsBridge.paused; text: qsTr("Pause"); secondary: true; tooltip: qsTr("Running jobs finish; new ones wait"); onClicked: operationsBridge.configure(operationsBridge.parallelism, true) }
            PrimaryButton { id: queueMenuButton; text: "\u22ef"; secondary: true; tooltip: qsTr("Queue actions"); onClicked: queueMenu.open() }
        }
        Rectangle {
            Layout.fillWidth: true
            Layout.preferredHeight: queueList.count === 0 ? 190 : Math.min(338, queueList.count * 56 + 2)
            radius: Theme.radius; color: Theme.card; border.color: Theme.border; clip: true
            ListView {
                id: queueList
                Component.onDestruction: model = null
                anchors.fill: parent; anchors.margins: 1; clip: true
                model: operationsBridge.jobsModel
                ScrollBar.vertical: ScrollBar {}
                EmptyState { anchors.centerIn: parent; width: Math.min(380, parent.width); visible: queueList.count === 0; title: root.filtersActive ? qsTr("No matching jobs") : qsTr("Nothing is running"); description: root.filtersActive ? qsTr("Change or reset the filters.") : qsTr("Press New run to start a scenario on your profiles."); icon: "play" }
                delegate: RunRow {
                    width: ListView.view.width; first: index === 0
                    jobId: model.id; scenarioName: model.scenario; profileName: model.profile; status: model.status
                    inQueue: true; moment: model.due; duration: model.duration; error: model.error || ""; files: model.files || 0; page: model.launch_item || ""
                }
            }
        }
        Rectangle {
            Layout.fillWidth: true
            visible: root.selectedJob !== ""
            implicitHeight: detail.implicitHeight + 28
            radius: Theme.radius; color: Theme.card; border.color: Theme.border
            ColumnLayout {
                id: detail
                x: 16; y: 14; width: parent.width - 32; spacing: 10
                RowLayout {
                    Layout.fillWidth: true; spacing: 8
                    Text { Layout.fillWidth: true; text: qsTr("Run details"); color: Theme.text; font.pixelSize: 15; font.weight: Font.DemiBold }
                    PrimaryButton { text: qsTr("Screenshot"); secondary: true; onClicked: operationsBridge.openResultFile(root.selectedJob, "screenshot") }
                    PrimaryButton { text: qsTr("Trace"); secondary: true; tooltip: qsTr("Open the step-by-step Playwright trace"); onClicked: operationsBridge.openResultFile(root.selectedJob, "trace") }
                    PrimaryButton { text: qsTr("Files"); secondary: true; onClicked: operationsBridge.openArtifacts(root.selectedJob) }
                    PrimaryButton { text: qsTr("Run again"); onClicked: confirmation.ask(qsTr("Repeat the whole scenario on this profile? Actions that already succeeded, such as payments or submitted forms, will happen again."), function() { operationsBridge.retry(root.selectedJob) }, qsTr("Run again")) }
                    PrimaryButton { objectName: "closeRunDetails"; icon: "close"; text: ""; tooltip: qsTr("Close details"); secondary: true; onClicked: operationsBridge.selectJob("") }
                }
                RowLayout {
                    Layout.fillWidth: true
                    visible: operationsBridge.selectorRepairAvailable
                    Text { Layout.fillWidth: true; wrapMode: Text.WordWrap; text: qsTr("A replacement selector was verified on the failed page. Review it before saving."); textFormat: Text.PlainText; color: Theme.muted; font.pixelSize: 12 }
                    PrimaryButton { objectName: "reviewSelectorRepair"; text: qsTr("Review repair"); onClicked: operationsBridge.requestSelectorRepair(root.selectedJob) }
                }
                ScrollView {
                    visible: operationsBridge.details !== ""
                    Layout.fillWidth: true; Layout.preferredHeight: Math.min(320, detailText.implicitHeight)
                    TextArea { id: detailText; text: language.details(operationsBridge.details, language.current); textFormat: TextEdit.PlainText; readOnly: true; selectByMouse: true; color: Theme.text; font.family: Theme.monoFamily; font.pixelSize: 12; wrapMode: TextEdit.Wrap; background: Rectangle { color: Theme.input; radius: Theme.radiusSm } }
                }
                Text { Layout.fillWidth: true; text: qsTr("Screenshots and traces can show signed-in pages. Do not share them with people you do not trust."); color: Theme.dim; font.pixelSize: 11; wrapMode: Text.WordWrap }
            }
        }
        Text { visible: historyCard.visible; Layout.topMargin: 6; text: qsTr("History"); color: Theme.text; font.pixelSize: 16; font.weight: Font.DemiBold }
        Rectangle {
            id: historyCard
            Layout.fillWidth: true
            visible: historyList.count > 0
            Layout.preferredHeight: Math.min(450, historyList.count * 56 + 2)
            radius: Theme.radius; color: Theme.card; border.color: Theme.border; clip: true
            ListView {
                id: historyList
                Component.onDestruction: model = null
                anchors.fill: parent; anchors.margins: 1; clip: true
                model: operationsBridge.historyModel
                ScrollBar.vertical: ScrollBar {}
                delegate: RunRow {
                    width: ListView.view.width; first: index === 0
                    jobId: model.id; scenarioName: model.scenario; profileName: model.profile; status: model.status
                    moment: model.finished; duration: model.duration; error: model.error || ""; files: model.files || 0; page: model.launch_item || (model.batch_row ? qsTr("Row ") + model.batch_row : "")
                }
            }
        }
    }
}
