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
    property bool many: false
    property bool listed: false  // a list of addresses instead of one
    property string addressList: ""
    readonly property var addresses: listed && tasksBridge.addressField !== "" ? tasksBridge.addressesIn(addressList) : ({count: 0, first: "", error: ""})
    readonly property int runs: targets.length * (listed ? addresses.count : 1)
    readonly property var chosen: operationsBridge.selectedProfiles === "" ? [] : operationsBridge.selectedProfiles.split("\n")
    readonly property var targets: many ? chosen : profile.currentIndex >= 0 ? [profile.currentText] : []
    function shownProfiles(words) {
        var found = [], wanted = words.trim().toLowerCase()
        for (var i = 0; i < profile.count; i++) if (profile.textAt(i).toLowerCase().indexOf(wanted) >= 0) found.push(profile.textAt(i))
        return found
    }
    // Up to five are all in sight, so they are ticked at once; in a longer list somebody could miss what was chosen for him.
    function toggleMany() {
        many = !many
        if (!many) return
        batch.expanded = false
        if (chosen.length === 0 && profile.count <= 5) operationsBridge.selectProfiles(shownProfiles(""), true)
    }
    // A field may lie below the edge while the button is in sight: go to it instead of only complaining.
    function emptyField() {
        for (var i = 0; i < fields.count; i++) if (fields.get(i).value.trim() === "" && !(listed && fields.get(i).name === tasksBridge.addressField)) return i
        return -1
    }
    function showField(number) {
        var row = inputRows.itemAt(number), view = taskScroll.contentItem
        if (!row) return
        var y = row.mapToItem(view.contentItem, 0, 0).y
        view.contentY = Math.max(0, Math.min(y - 12, view.contentHeight - view.height))
        row.take()
    }
    function inputs() {
        var filled = {}
        for (var i = 0; i < fields.count; i++) filled[fields.get(i).name] = fields.get(i).value
        return filled
    }
    function pageToShow() {  // with a list, the first page of it: the field of one address is empty then
        var filled = inputs()
        if (listed && tasksBridge.addressField !== "") filled[tasksBridge.addressField] = addresses.first
        return tasksBridge.firstAddress(filled)
    }
    function syncInputs() {
        var signature = tasksBridge.selectedName + JSON.stringify(tasksBridge.inputFields)
        if (signature === inputSignature) return
        inputSignature = signature
        fields.clear()
        listed = false
        addressList = ""
        for (var field of tasksBridge.inputFields) fields.append(field)
    }
    property string editingId: ""
    // The fields come from the bridge; here are the profiles and how often.
    function applyEditing() {
        var row = tasksBridge.editing, id = row.id || ""
        if (id === editingId) return
        editingId = id
        operationsBridge.clearSelection()
        if (id === "") { many = false; listed = false; repeatEvery.currentIndex = 0; return }
        many = row.profiles.length > 1
        if (many) operationsBridge.selectProfiles(row.profiles, true)
        else profile.currentIndex = profile.find(row.profiles[0])
        repeatEvery.currentIndex = Math.max(0, repeatEvery.minutes.indexOf(row.minutes))
        addressList = row.addresses
        listed = row.addresses !== ""
    }
    Component.onCompleted: {
        if (tasksBridge.selectedName === "" && scenariosBridge.selectedName !== "") tasksBridge.select(scenariosBridge.selectedName)
        syncInputs()
        applyEditing()
    }
    Connections { target: tasksBridge; function onChanged() { root.syncInputs(); root.applyEditing() } }
    ListModel { id: fields }
    function oneAddress() {  // added to the question before a run on several profiles
        var bare = targets.length > 1 ? profilesBridge.openWithoutProxy(targets) : 0
        return bare ? "\n\n" + qsTr("Profiles without a proxy: ") + bare + qsTr(". Sites will see one address for all of them and can connect the accounts.") : ""
    }
    ConfirmDialog { id: confirmation; objectName: "taskRunConfirmation"; destructive: false; width: Math.min(540, root.width - 48) }
    ColumnLayout {
        anchors.fill: parent; anchors.margins: 28; spacing: 20
        ColumnLayout {
            Layout.fillWidth: true
            PageHeader { Layout.fillWidth: true; title: qsTr("Your tasks"); subtitle: qsTr("Choose a saved task, fill in its fields and run it, on one profile or on all of them.") }
            RowLayout {
                Layout.fillWidth: true
                PrimaryButton { text: qsTr("Record a task"); icon: "plus"; onClicked: appState.setPage("ScenarioRecord") }
                PrimaryButton { text: qsTr("Runs"); secondary: true; onClicked: appState.setPage("ScenarioRuns") }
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
                ColumnLayout {
                    anchors.fill: parent; anchors.margins: 24; spacing: 14; visible: tasksBridge.selectedName !== ""
                    ScrollView {
                        id: taskScroll; objectName: "taskScroll"
                        Layout.fillWidth: true; Layout.fillHeight: true; clip: true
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
                                RowLayout {
                                    Layout.fillWidth: true
                                    Text { Layout.fillWidth: true; text: root.many ? qsTr("Selected profiles: ") + root.chosen.length : qsTr("Browser profile"); color: Theme.muted; font.pixelSize: 12 }
                                    PrimaryButton { objectName: "taskAddProfile"; visible: profile.count > 0 && profilesBridge.canManage; Layout.preferredHeight: 28; secondary: true; icon: "plus"; text: qsTr("New Profile"); enabled: !profilesBridge.busy; onClicked: profilesBridge.createProfile("") }
                                    PrimaryButton { objectName: "taskManyProfiles"; visible: profile.count > 1; Layout.preferredHeight: 28; secondary: true; text: root.many ? qsTr("One profile") : qsTr("Several profiles"); onClicked: root.toggleMany() }
                                }
                                PlainComboBox { plain: true; takeOnly: true; id: profile; objectName: "taskProfileSelector"; visible: count > 0 && !root.many; Layout.fillWidth: true; model: profilesBridge.selectionModel; textRole: "name" }
                                Rectangle {
                                    visible: root.many
                                    Layout.fillWidth: true; Layout.preferredHeight: Math.min(216, 60 + profile.count * 32)
                                    radius: Theme.radiusSm; color: Theme.input; border.color: Theme.border
                                    ColumnLayout {
                                        anchors.fill: parent; anchors.margins: 8; spacing: 6
                                        RowLayout {
                                            Layout.fillWidth: true; spacing: 6
                                            SearchBox { id: profileSearch; objectName: "taskProfileSearch"; Layout.fillWidth: true; Layout.preferredHeight: 36; placeholder: qsTr("Search profiles") }
                                            PrimaryButton { objectName: "taskAllProfiles"; Layout.preferredHeight: 34; secondary: true; text: qsTr("All"); onClicked: operationsBridge.selectProfiles(root.shownProfiles(profileSearch.text), true) }
                                            PrimaryButton { Layout.preferredHeight: 34; secondary: true; visible: root.chosen.length > 0; text: qsTr("Clear"); onClicked: operationsBridge.clearSelection() }
                                        }
                                        ListView {
                                            id: manyProfiles
                                            objectName: "taskProfiles"
                                            Component.onDestruction: model = null
                                            Layout.fillWidth: true; Layout.fillHeight: true; clip: true
                                            model: root.many ? root.shownProfiles(profileSearch.text) : []
                                            ScrollBar.vertical: ScrollBar {}
                                            delegate: PlainCheckBox {
                                                required property string modelData
                                                width: ListView.view.width
                                                text: modelData
                                                checked: root.chosen.indexOf(modelData) >= 0
                                                onClicked: operationsBridge.selectProfile(modelData, checked)
                                            }
                                        }
                                    }
                                }
                                NoProfilesHint { Layout.fillWidth: true; count: profile.count }
                            }
                            RowLayout {
                                objectName: "editingRepeat"
                                visible: root.editingId !== ""
                                Layout.fillWidth: true; spacing: 10
                                Text { Layout.fillWidth: true; text: qsTr("You are changing a repeating task. Its table goes on."); color: Theme.success; font.pixelSize: 13; font.weight: Font.DemiBold; wrapMode: Text.WordWrap }
                                PrimaryButton { objectName: "stopEditing"; Layout.preferredHeight: 28; secondary: true; text: qsTr("Do not change"); onClicked: { tasksBridge.stopEditing(); appState.setPage("ScenarioRuns") } }
                            }
                            Repeater {
                                id: inputRows
                                model: fields
                                ColumnLayout {
                                    id: input
                                    required property int index
                                    required property var model
                                    property string shown: ""  // the text of the chosen element
                                    function take() { inputField.take() }
                                    visible: !batch.expanded
                                    Layout.fillWidth: true; spacing: 6
                                    RowLayout {
                                        visible: input.model.name === tasksBridge.addressField
                                        Layout.fillWidth: true; spacing: 8
                                        Text { Layout.fillWidth: true; text: root.listed ? (root.addressList.trim() === "" ? qsTr("Addresses, one in a line") : root.addresses.error !== "" ? language.shown(root.addresses.error, language.current) : language.counted(root.addresses.count, "address", language.current)) : ""; textFormat: Text.PlainText; color: root.addresses.error !== "" && root.addressList.trim() !== "" ? Theme.warning : Theme.muted; font.pixelSize: 12 }
                                        PrimaryButton { objectName: "manyAddresses"; Layout.preferredHeight: 28; secondary: true; text: root.listed ? qsTr("One address") : qsTr("Several addresses"); onClicked: { root.listed = !root.listed; if (root.listed) { batch.expanded = false; if (root.addressList === "") addressArea.text = input.model.value } } }
                                    }
                                    ScrollView {
                                        visible: root.listed && input.model.name === tasksBridge.addressField
                                        Layout.fillWidth: true; Layout.preferredHeight: 116
                                        TextArea {
                                            id: addressArea; objectName: "addressList"; wrapMode: TextEdit.NoWrap; selectByMouse: true; font.pixelSize: 13; color: Theme.text; padding: 10
                                            placeholderText: "https://example.com/item-1\nhttps://example.com/item-2"
                                            background: Rectangle { radius: Theme.radiusSm; color: Theme.input; border.color: addressArea.activeFocus ? Theme.primaryInk : Theme.border }
                                            onTextChanged: root.addressList = text
                                            Component.onCompleted: text = root.addressList
                                            Connections { target: root; function onAddressListChanged() { if (addressArea.text !== root.addressList) addressArea.text = root.addressList } }
                                        }
                                    }
                                    RowLayout {
                                        visible: !(root.listed && input.model.name === tasksBridge.addressField)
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
                                            enabled: choosing || pickerBridge.busyWith === "" && scenariosBridge.canRun && root.targets.length > 0
                                            onClicked: choosing ? pickerBridge.cancel() : pickerBridge.start(input.model.name, root.targets[0], root.pageToShow(), root.pickWords)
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
                            TaskBatchPanel {
                                id: batch
                                visible: fields.count > 0 && !root.many && !root.listed
                                profileName: profile.currentText
                                canRun: scenariosBridge.canRun && profile.currentIndex >= 0 && tasksBridge.problem === ""
                            }
                        }
                    }
                    // Below the part that scrolls: on a small screen the button to run was out of sight.
                    Rectangle { Layout.fillWidth: true; Layout.preferredHeight: 1; color: Theme.border; visible: taskScroll.contentHeight > taskScroll.height + 1 }
                    Text { Layout.fillWidth: true; visible: tasksBridge.problem !== ""; text: language.shown(tasksBridge.problem, language.current); textFormat: Text.PlainText; color: Theme.warning; wrapMode: Text.WordWrap }
                    Flow {
                        Layout.fillWidth: true; spacing: 6
                        visible: !batch.expanded
                        PlainComboBox {
                            id: repeatEvery; objectName: "taskRepeat"
                            readonly property var minutes: [0, 15, 30, 60, 180, 360, 720, 1440]
                            implicitWidth: 190; implicitHeight: 38
                            model: ["Once", "Every 15 minutes", "Every 30 minutes", "Every hour", "Every 3 hours", "Every 6 hours", "Every 12 hours", "Every day"]
                            Accessible.name: qsTr("How often to run")
                        }
                        PrimaryButton {
                            objectName: "runSavedTask"
                            text: repeatEvery.currentIndex > 0 ? (root.editingId !== "" ? qsTr("Save and run") : qsTr("Run and repeat")) : root.listed && root.addresses.count > 0 ? qsTr("Run for ") + language.counted(root.addresses.count, "address", language.current) : root.targets.length > 1 ? qsTr("Run on ") + language.counted(root.targets.length, "profile", language.current) : qsTr("Run now"); icon: "play"
                            enabled: scenariosBridge.canRun && root.targets.length > 0 && tasksBridge.problem === "" && (!root.listed || root.addresses.count > 0)
                            onClicked: {
                                var empty = root.emptyField()
                            if (empty >= 0) { root.showField(empty); appState.notify(qsTr("Fill in every field of the task")); return }
                            if (root.listed) {
                                var list = root.addressList, filled = root.inputs(), chosenNames = root.targets
                                var often = repeatEvery.minutes[repeatEvery.currentIndex]
                                if (often > 0) {
                                    if (root.editingId !== "") { if (tasksBridge.repeatAddresses(chosenNames, filled, often, list)) appState.setPage("ScenarioRuns"); return }
                                    confirmation.ask(qsTr("Run this task again and again until you stop it? What it changes on sites, it changes every time. It works while CamouFlow is open."), function() {
                                        if (!tasksBridge.repeatAddresses(chosenNames, filled, often, list)) return
                                        operationsBridge.clearSelection()
                                        repeatEvery.currentIndex = 0
                                        appState.setPage("ScenarioRuns")
                                    }, qsTr("Run and repeat"))
                                    return
                                }
                                confirmation.ask(qsTr("Run this task for every address of the list? What it changes on sites, it changes on each of these pages."), function() {
                                    if (!tasksBridge.runAddresses(chosenNames, filled, list)) return
                                    operationsBridge.clearSelection()
                                    appState.setPage("ScenarioRuns")
                                }, qsTr("Run"))
                                return
                            }
                            var inputs = root.inputs(), names = root.targets, minutes = repeatEvery.minutes[repeatEvery.currentIndex]
                                if (minutes > 0 && root.editingId !== "") {  // agreed to when it was started
                                    if (tasksBridge.repeatOn(names, inputs, minutes)) appState.setPage("ScenarioRuns")
                                    return
                                }
                                if (minutes > 0) {
                                    confirmation.ask(qsTr("Run this task again and again until you stop it? What it changes on sites, it changes every time. It works while CamouFlow is open.") + root.oneAddress(), function() {
                                        if (!tasksBridge.repeatOn(names, inputs, minutes)) return
                                        operationsBridge.clearSelection()
                                        repeatEvery.currentIndex = 0
                                        appState.setPage("ScenarioRuns")
                                    }, qsTr("Run and repeat"))
                                    return
                                }
                                if (names.length === 1) { if (tasksBridge.runOn(names, inputs)) appState.setPage("ScenarioRuns"); return }
                                confirmation.ask(qsTr("Run this task on every selected profile? What it changes on sites, it changes in each of them.") + root.oneAddress(), function() {
                                    if (!tasksBridge.runOn(names, inputs)) return
                                    operationsBridge.clearSelection()  // or the page of runs opens a form for another start
                                    appState.setPage("ScenarioRuns")
                                }, qsTr("Run"))
                            }
                        }
                        PrimaryButton {
                            objectName: "queueSavedTask"
                            visible: !root.many && !root.listed && repeatEvery.currentIndex === 0; secondary: true
                            text: qsTr("Add to queue")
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
                }
            }
        }
    }
}
