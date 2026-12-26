import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import theme 1.0
import "../components"

Item {
    id: root
    objectName: "tasksPage"
    property string inputSignature: ""
    readonly property var pickWords: ({hint: qsTr("Click the element you need. Esc: cancel. To use the page as usual, hold Ctrl."),
                                       frame: qsTr("This part of the page is a separate document and cannot be chosen here. Record the task instead."),
                                       none: qsTr("This element cannot be found again. Click something next to it.")})
    function inputs() {
        var filled = {}
        for (var i = 0; i < fields.count; i++) filled[fields.get(i).name] = fields.get(i).value
        return filled
    }
    function syncInputs() {
        var signature = tasksBridge.selectedName + JSON.stringify(tasksBridge.inputFields)
        if (signature === inputSignature) return
        inputSignature = signature
        fields.clear()
        for (var field of tasksBridge.inputFields) fields.append(field)
    }
    Component.onCompleted: {
        if (tasksBridge.selectedName === "" && scenariosBridge.selectedName !== "") tasksBridge.select(scenariosBridge.selectedName)
        syncInputs()
    }
    Connections { target: tasksBridge; function onChanged() { root.syncInputs() } }
    ListModel { id: fields }
    ConfirmDialog { id: confirmation; objectName: "taskRunConfirmation"; width: Math.min(540, root.width - 48) }
    ColumnLayout {
        anchors.fill: parent; anchors.margins: 28; spacing: 20
        ColumnLayout {
            Layout.fillWidth: true
            PageHeader { Layout.fillWidth: true; title: qsTr("Your tasks"); subtitle: qsTr("Choose a saved task, fill its inputs and queue it. No editor or AI request needed.") }
            RowLayout {
                Layout.fillWidth: true
                PrimaryButton { text: qsTr("Record a task"); icon: "plus"; onClicked: appState.setPage("ScenarioRecord") }
                PrimaryButton { text: qsTr("Runs"); secondary: true; onClicked: appState.setPage("ScenarioRuns") }
                PrimaryButton { objectName: "openHostedTasks"; visible: appState.cloudEnabled; text: qsTr("Hosted tasks"); secondary: true; onClicked: tasksBridge.openHostedTasks() }
                PrimaryButton { objectName: "openTeamCenter"; visible: appState.cloudEnabled; text: qsTr("Team center"); secondary: true; onClicked: tasksBridge.openTeamCenter() }
                Item { Layout.fillWidth: true }
            }
        }
        RowLayout {
            Layout.fillWidth: true; Layout.fillHeight: true; spacing: 24
            ColumnLayout {
                Layout.preferredWidth: 380; Layout.maximumWidth: 380; Layout.fillHeight: true; spacing: 12
                SearchBox {
                    objectName: "savedTaskSearch"
                    Layout.fillWidth: true
                    Layout.preferredHeight: 44
                    placeholder: qsTr("Search tasks")
                    text: tasksBridge.searchQuery
                    onTextChanged: tasksBridge.setSearch(text)
                }
                ListView {
                    id: taskList
                    objectName: "savedTaskList"
                    // Cancel pending delegates before the page's Loader context is destroyed.
                    Component.onDestruction: model = null
                    Layout.fillWidth: true; Layout.fillHeight: true; clip: true; spacing: 10
                    model: tasksBridge.model
                    ScrollBar.vertical: ScrollBar {}
                    EmptyState { anchors.centerIn: parent; width: parent.width - 24; visible: taskList.count === 0; title: tasksBridge.searchQuery.trim() ? qsTr("No matching tasks") : qsTr("No saved tasks"); description: tasksBridge.searchQuery.trim() ? qsTr("Try another name or description.") : qsTr("Record your browser actions or save an AI workflow. Existing scenarios appear here too."); icon: "workflow" }
                    delegate: Rectangle {
                        width: ListView.view.width; height: cardContent.implicitHeight + 32; radius: Theme.radius
                        color: tasksBridge.selectedName === model.name ? Theme.subtle : Theme.card
                        border.color: tasksBridge.selectedName === model.name ? Theme.primary : Theme.border
                        ColumnLayout {
                            id: cardContent
                            anchors.left: parent.left; anchors.right: parent.right; anchors.top: parent.top; anchors.margins: 16; spacing: 8
                            Text { Layout.fillWidth: true; text: language.scenario(model.name, language.current); textFormat: Text.PlainText; color: Theme.text; font.pixelSize: 15; font.weight: Font.DemiBold; wrapMode: Text.WordWrap }
                            Text { Layout.fillWidth: true; text: language.counted(model.steps, "step", language.current) + " · " + language.shown(model.status, language.current) + (model.profile ? " · " + model.profile : ""); textFormat: Text.PlainText; color: Theme.muted; font.pixelSize: 11; wrapMode: Text.WordWrap }
                            PrimaryButton { text: tasksBridge.selectedName === model.name ? qsTr("Selected") : qsTr("Open task"); secondary: true; onClicked: tasksBridge.select(model.name) }
                        }
                    }
                }
            }
            Rectangle {
                Layout.fillWidth: true; Layout.fillHeight: true; radius: Theme.radius; color: Theme.card; border.color: Theme.border
                EmptyState { anchors.centerIn: parent; width: Math.min(380, parent.width - 48); visible: tasksBridge.selectedName === ""; title: qsTr("Select a task"); description: qsTr("Its input form and run controls will appear here."); icon: "play" }
                ScrollView {
                    anchors.fill: parent; anchors.margins: 24; visible: tasksBridge.selectedName !== ""; clip: true
                    contentWidth: availableWidth
                    ColumnLayout {
                        width: parent.width; spacing: 18
                        Text { Layout.fillWidth: true; text: language.scenario(tasksBridge.selectedName, language.current); textFormat: Text.PlainText; color: Theme.text; font.pixelSize: 22; font.weight: Font.DemiBold; wrapMode: Text.WordWrap }
                        RowLayout {
                            Layout.fillWidth: true; visible: tasksBridge.lastRun.id !== ""
                            Text { Layout.fillWidth: true; text: qsTr("Last run: ") + language.shown(tasksBridge.lastRun.status, language.current) + " · " + tasksBridge.lastRun.profile; textFormat: Text.PlainText; color: Theme.muted; wrapMode: Text.WordWrap }
                            PrimaryButton { text: qsTr("Run details"); secondary: true; onClicked: tasksBridge.inspect() }
                        }
                        ColumnLayout {
                            Layout.fillWidth: true; spacing: 6
                            Text { text: qsTr("Browser profile"); color: Theme.muted; font.pixelSize: 12 }
                            PlainComboBox { plain: true; id: profile; objectName: "taskProfileSelector"; visible: count > 0; Layout.fillWidth: true; model: profilesBridge.selectionModel; textRole: "name" }
                            NoProfilesHint { Layout.fillWidth: true; count: profile.count }
                        }
                        Repeater {
                            model: fields
                            ColumnLayout {
                                id: input
                                required property int index
                                required property var model
                                property string shown: ""  // the text of the chosen element
                                visible: !batch.expanded
                                Layout.fillWidth: true; spacing: 6
                                RowLayout {
                                    Layout.fillWidth: true; spacing: 8
                                    FormField {
                                        id: inputField
                                        objectName: "taskInput_" + input.model.name
                                        Layout.fillWidth: true
                                        label: language.scenario(input.model.label, language.current)
                                        text: input.model.value
                                        placeholder: qsTr("Required")
                                        onTextChanged: { fields.setProperty(input.index, "value", text); input.shown = "" }
                                    }
                                    PrimaryButton {
                                        objectName: "pick_" + input.model.name
                                        readonly property bool choosing: pickerBridge.busyWith === input.model.name
                                        visible: input.model.element
                                        Layout.alignment: Qt.AlignBottom
                                        secondary: true; icon: choosing ? "" : "globe"
                                        text: choosing ? qsTr("Cancel") : qsTr("Show on the page")
                                        enabled: choosing || pickerBridge.busyWith === "" && scenariosBridge.canRun && profile.currentIndex >= 0
                                        onClicked: choosing ? pickerBridge.cancel() : pickerBridge.start(input.model.name, profile.currentText, tasksBridge.firstAddress(root.inputs()), root.pickWords)
                                    }
                                }
                                Text { visible: input.shown !== ""; Layout.fillWidth: true; text: qsTr("Chosen: ") + input.shown; textFormat: Text.PlainText; color: Theme.success; font.pixelSize: 12; elide: Text.ElideRight }
                                Connections {
                                    target: pickerBridge
                                    function onPicked(name, selector, text) { if (name === input.model.name) { inputField.text = selector; input.shown = text || selector } }
                                }
                            }
                        }
                        Text { Layout.fillWidth: true; visible: fields.count === 0; text: qsTr("No changing inputs. This task uses its saved steps and profile variables."); color: Theme.muted; wrapMode: Text.WordWrap }
                        Text { Layout.fillWidth: true; text: language.lines(tasksBridge.review, language.current); textFormat: Text.PlainText; color: Theme.muted; font.pixelSize: 12; wrapMode: Text.WordWrap }
                        Text { Layout.fillWidth: true; visible: tasksBridge.problem !== ""; text: language.shown(tasksBridge.problem, language.current); textFormat: Text.PlainText; color: Theme.warning; wrapMode: Text.WordWrap }
                        RowLayout {
                            visible: !batch.expanded
                            PrimaryButton {
                                objectName: "queueSavedTask"
                                text: qsTr("Queue task"); icon: "play"
                                enabled: scenariosBridge.canRun && profile.currentIndex >= 0 && tasksBridge.problem === ""
                                onClicked: {
                                    var inputs = root.inputs()
                                    var selectedProfile = profile.currentText
                                    confirmation.ask(qsTr("Queue “") + tasksBridge.selectedName + qsTr("” on “") + selectedProfile + qsTr("”? Website changes may be irreversible. The queue must be resumed separately; keep the application open."), function() {
                                        if (tasksBridge.run(selectedProfile, inputs)) appState.setPage("ScenarioRuns")
                                    }, qsTr("Queue task"))
                                }
                            }
                            PrimaryButton { text: qsTr("Review in editor"); secondary: true; onClicked: tasksBridge.edit() }
                        }
                        TaskBatchPanel {
                            id: batch
                            visible: fields.count > 0
                            profileName: profile.currentText
                            canRun: scenariosBridge.canRun && profile.currentIndex >= 0 && tasksBridge.problem === ""
                        }
                    }
                }
            }
        }
    }
}
