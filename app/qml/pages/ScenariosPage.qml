import QtQuick
import QtQuick.Layouts
import QtQuick.Controls
import theme 1.0
import "../components"

Item {
    id: root
    anchors.fill: parent
    property string lastCanvasScenarioName: ""
    enabled: !scenariosBridge.saving
    Connections { target: scenariosBridge; function onScenarioSaved() { root.markScenarioSaved() } }
    property bool scenarioSaved: false
    property string stepEditorBaseline: ""
    readonly property bool editorHasDrafts: (stepEditorBaseline !== "" && stepEditorSignature() !== stepEditorBaseline)
        || scenarioNameEdit.text !== scenariosBridge.selectedName
        || scenarioDescEdit.text !== scenariosBridge.selectedDescription
    onEditorHasDraftsChanged: operationsBridge.setEditorDraftsPresent(editorHasDrafts)
    Component.onDestruction: operationsBridge.setEditorDraftsPresent(false)

    property var stepValues: ({})
    property string stepError: ""
    property bool stepAdvanced: false
    function stepEditorSignature() {
        return JSON.stringify([stepTag.text, scenariosBridge.stepAction, stepValues, stepNextOk.chosen, stepNextErr.chosen, stepExtra.text])
    }
    function setStepValue(key, value) {
        var next = Object.assign({}, stepValues)
        next[key] = value
        stepValues = next
        stepError = ""
    }
    function saveStep() {
        stepError = scenariosBridge.saveStepForm(stepTag.text, JSON.stringify(stepValues), stepNextOk.chosen, stepNextErr.chosen, stepExtra.text)
    }

    function markScenarioSaved() {
        scenarioSaved = true
        savedTimer.restart()
    }

    function openVariableEditor(key) {
        var payload = key && settingsBridge ? settingsBridge.getVariable(key) : ({})
        sharedVarKey.text = payload.key || key || ""
        sharedVarType.text = payload.type || "string"
        sharedVarValue.text = payload.value || ""
    }

    ConfirmDialog { id: confirmDialog }
    PythonScriptDialog { id: pythonEditor }
    ElementPickDialog { id: elementPick }

    function confirmDeleteStep() {
        var step = scenariosBridge.selectedStep()
        confirmDialog.ask(qsTr('Delete step "') + (step.tag || step.action || "untagged") + qsTr('" from the scenario?'), function() { scenariosBridge.deleteStep() })
    }

    Timer {
        id: savedTimer
        interval: 3000
        repeat: false
        onTriggered: root.scenarioSaved = false
    }

    function loadStepValues() {
        var values = {}
        var form = scenariosBridge.stepForm
        for (var i = 0; i < form.length; ++i) values[form[i].key] = form[i].value
        stepValues = values
        stepExtra.text = scenariosBridge.stepExtra
        stepError = ""
    }
    function reloadStepEditor() {
        var step = scenariosBridge.selectedStep()
        stepTag.text = step.tag || ""
        stepNextOk.chosen = step.next_success_step || ""
        stepNextErr.chosen = step.next_error_step || ""
        loadStepValues()
        stepEditorBaseline = stepEditorSignature()
    }

    Connections {
        target: scenariosBridge
        function onStepLoaded() { root.reloadStepEditor() }
        function onStepDraftChanged() { root.loadStepValues() }
        function onSelectedChanged() {
            if (root.lastCanvasScenarioName !== scenariosBridge.selectedName) {
                root.lastCanvasScenarioName = scenariosBridge.selectedName
                fitTimer.restart()
            }
        }
    }

    RowLayout {
        anchors.fill: parent
        anchors.margins: 0
        spacing: 0

        Rectangle {
            Layout.preferredWidth: root.width < 1100 ? 218 : 250
            Layout.fillHeight: true
            color: Theme.elevated
            border.color: Theme.borderSubtle
            Column {
                anchors.fill: parent
                anchors.margins: 14
                spacing: 14
                Text { text: qsTr("Current scenario"); color: Theme.text; font.pixelSize: 14; font.weight: Font.DemiBold }
                Rectangle {
                    width: parent.width
                    height: 76
                    radius: 14
                    color: Theme.selection
                    border.color: Theme.primary
                    Column {
                        anchors.left: parent.left
                        anchors.right: parent.right
                        anchors.verticalCenter: parent.verticalCenter
                        anchors.margins: 14
                        spacing: 4
                        Text { textFormat: Text.PlainText; text: language.scenario(scenariosBridge.selectedName, language.current) || qsTr("Select scenario"); color: Theme.text; font.pixelSize: 14; font.weight: Font.DemiBold; elide: Text.ElideRight; width: parent.width }
                        Text { textFormat: Text.PlainText; text: language.scenario(scenariosBridge.selectedDescription, language.current) || qsTr("Click to choose/create"); color: Theme.muted; font.pixelSize: 12; elide: Text.ElideRight; width: parent.width }
                    }
                    MouseArea { anchors.fill: parent; cursorShape: Qt.PointingHandCursor; onClicked: scenarioDialog.open() }
                }

                Text {
                    visible: appState && appState.cloudEnabled
                    text: qsTr("Latest runs")
                    color: Theme.text
                    font.pixelSize: 14
                    font.weight: Font.DemiBold
                }
                ListView {
                    width: parent.width
                    visible: appState && appState.cloudEnabled
                    height: visible ? 132 : 0
                    model: scenariosBridge.runsModel
                    Component.onDestruction: model = null
                    spacing: 7
                    clip: true
                    delegate: Rectangle {
                        width: ListView.view.width
                        height: 58
                        radius: 13
                        color: Theme.subtle
                        border.color: Theme.border
                        Rectangle { width: 4; height: parent.height - 18; radius: 2; anchors.left: parent.left; anchors.leftMargin: 8; anchors.verticalCenter: parent.verticalCenter; color: model.accent }
                        Column {
                            anchors.left: parent.left
                            anchors.leftMargin: 20
                            anchors.right: parent.right
                            anchors.rightMargin: 10
                            anchors.verticalCenter: parent.verticalCenter
                            spacing: 3
                            Row {
                                width: parent.width
                                spacing: 8
                                Text { textFormat: Text.PlainText; text: language.shown(model.status, language.current); color: model.accent; font.pixelSize: 11; font.weight: Font.DemiBold }
                                Text { textFormat: Text.PlainText; text: language.took(model.duration, language.current); color: Theme.dim; font.pixelSize: 11 }
                                Text { textFormat: Text.PlainText; text: model.started; color: Theme.dim; font.pixelSize: 11; elide: Text.ElideRight; width: parent.width - 120 }
                            }
                            Text { textFormat: Text.PlainText; text: model.scenario + " / " + model.profile; color: Theme.text; font.pixelSize: 12; font.weight: Font.DemiBold; elide: Text.ElideRight; width: parent.width }
                            Text { visible: model.error !== ""; textFormat: Text.PlainText; text: language.shown(model.error, language.current); color: Theme.danger; font.pixelSize: 11; elide: Text.ElideRight; width: parent.width }
                        }
                    }
                }

                Text { text: qsTr("Action Groups"); color: Theme.text; font.pixelSize: 14; font.weight: Font.DemiBold }
                ListView {
                    width: parent.width
                    objectName: "actionGroups"
                    readonly property bool tight: root.height < 760  // a low window needs the room for the actions below
                    height: contentHeight  // a fixed height hid the last group, the one with conditions
                    interactive: false
                    model: scenariosBridge.categoriesModel
                    Component.onDestruction: model = null
                    spacing: tight ? 4 : 7
                    clip: true
                    delegate: Rectangle {
                        width: ListView.view.width
                        height: ListView.view.tight ? 27 : 34
                        radius: 10
                        color: model.selected ? Theme.selection : Theme.input
                        border.color: model.selected ? Theme.primary : Theme.border
                        Text { anchors.left: parent.left; anchors.leftMargin: 12; anchors.verticalCenter: parent.verticalCenter; textFormat: Text.PlainText; text: language.shown(model.name, language.current); color: model.selected ? Theme.primaryLight : Theme.muted; font.pixelSize: 12; font.weight: Font.DemiBold }
                        Text { anchors.right: parent.right; anchors.rightMargin: 12; anchors.verticalCenter: parent.verticalCenter; textFormat: Text.PlainText; text: model.count; color: Theme.dim; font.pixelSize: 11 }
                        MouseArea { anchors.fill: parent; onClicked: scenariosBridge.setCategory(model.name) }
                    }
                }

                Text { text: qsTr("Action Templates"); color: Theme.text; font.pixelSize: 14; font.weight: Font.DemiBold }
                ListView {
                    width: parent.width
                    height: parent.height - y - 4
                    model: scenariosBridge.templatesModel
                    Component.onDestruction: model = null
                    spacing: 8
                    clip: true
                    delegate: Rectangle {
                        width: ListView.view.width
                        height: words.implicitHeight + 20
                        radius: 13
                        color: Theme.subtle
                        border.color: Theme.border
                        Row { anchors.fill: parent; anchors.margins: 10; spacing: 10
                            Rectangle { width: 28; height: 28; radius: 10; anchors.verticalCenter: parent.verticalCenter; color: Theme.primary; Text { anchors.centerIn: parent; text: "+"; color: Theme.primaryText; font.weight: Font.DemiBold } }
                            Column { id: words; width: parent.width - 38; anchors.verticalCenter: parent.verticalCenter; spacing: 2; Text { width: parent.width; wrapMode: Text.WordWrap; textFormat: Text.PlainText; text: language.shown(model.title, language.current); color: Theme.text; font.weight: Font.DemiBold; font.pixelSize: 13 } Text { width: parent.width; wrapMode: Text.WordWrap; textFormat: Text.PlainText; text: language.shown(model.subtitle, language.current); color: Theme.dim; font.pixelSize: 12 } }
                        }
                        MouseArea { anchors.fill: parent; enabled: scenariosBridge.canManage; onClicked: scenariosBridge.addAction(model.action) }
                    }
                }
            }
        }

        Rectangle {
            Layout.fillWidth: true
            Layout.fillHeight: true
            color: Theme.background
            Column {
                anchors.fill: parent
                Rectangle {
                    width: parent.width
                    height: 58
                    color: Theme.background
                    Rectangle { anchors.bottom: parent.bottom; width: parent.width; height: 1; color: Theme.borderSubtle }
                    RowLayout {
                        id: editorTools
                        readonly property bool tight: parent.width < 440  // a small screen: Save and Run went under the panel on the right
                        anchors.fill: parent; anchors.leftMargin: tight ? 10 : 18; anchors.rightMargin: tight ? 10 : 12; spacing: tight ? 4 : 8
                        Item { visible: editorTools.tight; Layout.fillWidth: true }
                        Text { visible: !editorTools.tight; Layout.fillWidth: true; textFormat: Text.PlainText; text: language.scenario(scenariosBridge.selectedName, language.current) || qsTr("Scenario"); color: Theme.text; font.pixelSize: 16; font.weight: Font.DemiBold; elide: Text.ElideRight }
                        PrimaryButton { objectName: "editorVariables"; Layout.preferredWidth: editorTools.tight ? 38 : implicitWidth; icon: editorTools.tight ? "settings" : ""; text: editorTools.tight ? "" : qsTr("Shared variables"); tooltip: editorTools.tight ? qsTr("Shared variables") : ""; secondary: true; enabled: scenariosBridge.canManage; onClicked: { root.openVariableEditor(""); variablesDialog.open() } }
                        PrimaryButton { objectName: "editorSave"; Layout.preferredWidth: editorTools.tight ? 38 : implicitWidth; text: editorTools.tight ? "" : root.scenarioSaved ? qsTr("Saved") : qsTr("Save"); tooltip: !editorTools.tight ? "" : root.scenarioSaved ? qsTr("Saved") : qsTr("Save"); icon: "save"; secondary: true; enabled: scenariosBridge.canManage; onClicked: scenariosBridge.saveSelected(scenarioNameEdit.text, scenarioDescEdit.text) }
                        PrimaryButton { objectName: "editorRun"; text: qsTr("Run"); icon: "play"; enabled: scenariosBridge.canRun && scenariosBridge.selectedName !== ""; onClicked: operationsBridge.prepareRun(operationsBridge.selectedProfiles) }
                    }
                }
                ScenarioCanvas {
                    id: actionCanvas
                    width: parent.width
                    height: parent.height - 58
                    model: scenariosBridge.stepsModel
                    onNodeSelected: function(row) { scenariosBridge.selectStep(row) }
                    onNodeMoved: function(row, x, y) { scenariosBridge.setStepPosition(row, x, y) }
                    onNodeContextRequested: function(row, x, y) {
                        scenariosBridge.selectStep(row)
                        stepMenu.popup(x, y + 58)
                    }
                    onLinkRequested: function(sourceRow, targetRow, kind) {
                        scenariosBridge.linkSteps(sourceRow, targetRow, kind)
                    }
                    onLinkContextRequested: function(sourceRow, targetRow, kind, x, y) {
                        linkMenu.sourceRow = sourceRow
                        linkMenu.targetRow = targetRow
                        linkMenu.kind = kind
                        linkMenu.popup(x, y + 58)
                    }
                    onDeleteRequested: function(row) {
                        scenariosBridge.selectStep(row)
                        root.confirmDeleteStep()
                    }
                }
            }
        }

        Rectangle {
            Layout.preferredWidth: root.width < 1100 ? 280 : 320
            Layout.fillHeight: true
            color: Theme.elevated
            border.color: Theme.borderSubtle
            Flickable {
    ScrollBar.vertical: ScrollBar { policy: ScrollBar.AsNeeded }
                anchors.fill: parent
                contentWidth: width
                contentHeight: details.height + 44
                clip: true
                Column {
                    id: details
                    width: parent.width - 36
                    x: 18
                    y: 20
                    spacing: 14
                    component Caption: Text { color: Theme.dim; font.pixelSize: 11; font.bold: true }
                    component TargetBox: Column {
                        id: target
                        property string label: ""
                        property string chosen: ""
                        readonly property var targets: scenariosBridge.stepTargets
                        spacing: 7
                        Caption { text: language.shown(target.label, language.current) }
                        PlainComboBox {
                            width: target.width
                            model: target.targets; textRole: "label"
                            Accessible.name: target.label
                            currentIndex: { for (var i = 0; i < target.targets.length; ++i) if (target.targets[i].value === target.chosen) return i; return 0 }
                            onActivated: function(index) { target.chosen = target.targets[index].value }
                        }
                    }
                    RowLayout {
                        width: parent.width; spacing: 6
                        Text { Layout.fillWidth: true; text: qsTr("Step"); elide: Text.ElideRight; color: Theme.text; font.pixelSize: 15; font.weight: Font.DemiBold }
                        PrimaryButton { Layout.preferredHeight: 32; text: qsTr("Copy"); secondary: true; enabled: scenariosBridge.canManage && scenariosBridge.selectedStepIndex > 0; onClicked: scenariosBridge.duplicateStep() }
                        PrimaryButton { Layout.preferredHeight: 32; Layout.preferredWidth: 34; icon: "trash"; text: ""; tooltip: qsTr("Delete step"); secondary: true; enabled: scenariosBridge.canManage && scenariosBridge.selectedStepIndex > 0; onClicked: root.confirmDeleteStep() }
                    }
                    Column {
                        width: parent.width; spacing: 7
                        Caption { text: qsTr("Action") }
                        PlainComboBox {
                            id: actionBox
                            objectName: "stepActionBox"
                            width: parent.width
                            model: scenariosBridge.actionsModel; textRole: "label"; valueRole: "value"
                            Accessible.name: qsTr("Action")
                            enabled: scenariosBridge.canManage && scenariosBridge.selectedStepIndex > 0
                            property string action: scenariosBridge.stepAction
                            function sync() { currentIndex = indexOfValue(action) }
                            onActionChanged: sync()
                            onCountChanged: sync()
                            Component.onCompleted: sync()
                            onActivated: { scenariosBridge.changeStepAction(currentValue); sync() }
                        }
                    }
                    Text { width: parent.width; wrapMode: Text.WordWrap; visible: scenariosBridge.selectedStepIndex === 0; text: qsTr("The scenario begins here. Add actions from the left and connect them with arrows."); color: Theme.muted; font.pixelSize: 12 }
                    PrimaryButton {
                        width: parent.width
                        visible: scenariosBridge.stepAction === "python"
                        text: qsTr("Edit Python script")
                        enabled: scenariosBridge.canManage
                        onClicked: pythonEditor.edit(scenariosBridge.selectedStep())
                    }
                    Repeater {
                        model: scenariosBridge.stepForm
                        delegate: Column {
                            id: fieldRow
                            required property var modelData
                            readonly property bool chooses: modelData.kind === "choice" || modelData.kind === "scenario"
                            readonly property string pickName: "step:" + scenariosBridge.selectedStepIndex  // an answer for another step is not taken
                            property string shown: ""
                            objectName: "stepField-" + modelData.key
                            width: details.width; spacing: 7
                            visible: modelData.hiddenBy === "" || modelData.hiddenValues.indexOf(root.stepValues[modelData.hiddenBy]) < 0
                            FormField {
                                id: stepInput
                                objectName: "stepInput-" + fieldRow.modelData.key
                                visible: !fieldRow.chooses && fieldRow.modelData.kind !== "boolean" && fieldRow.modelData.kind !== "multiline"
                                width: parent.width; label: language.shown(fieldRow.modelData.label, language.current); placeholder: language.shown(fieldRow.modelData.hint, language.current)
                                text: visible ? String(fieldRow.modelData.value) : ""
                                onTextChanged: if (visible && text !== String(root.stepValues[fieldRow.modelData.key])) { root.setStepValue(fieldRow.modelData.key, text); fieldRow.shown = "" }
                            }
                            PrimaryButton {
                                objectName: "pickStepElement"
                                readonly property bool choosing: pickerBridge.busyWith === fieldRow.pickName
                                visible: fieldRow.modelData.key === "selector"
                                Layout.preferredHeight: 32; height: 32
                                secondary: true; icon: choosing ? "" : "globe"; text: choosing ? qsTr("Cancel") : qsTr("Show on the page")
                                enabled: choosing || pickerBridge.busyWith === "" && scenariosBridge.canManage && scenariosBridge.canRun
                                onClicked: choosing ? pickerBridge.cancel() : elementPick.ask(fieldRow.pickName, scenariosBridge.stepAddress())
                            }
                            Text { visible: fieldRow.shown !== ""; width: parent.width; text: qsTr("Chosen: ") + fieldRow.shown; textFormat: Text.PlainText; color: Theme.success; font.pixelSize: 12; elide: Text.ElideRight }
                            Connections {
                                target: pickerBridge
                                function onPicked(name, selector, text) {
                                    if (name !== fieldRow.pickName) return
                                    if (fieldRow.modelData.key === "selector") { stepInput.text = selector; fieldRow.shown = text || selector }
                                    else if (fieldRow.modelData.key === "selector_type") {
                                        root.setStepValue("selector_type", "css")
                                        for (var i = 0; i < fieldRow.modelData.choices.length; ++i) if (fieldRow.modelData.choices[i].value === "css") stepChoice.currentIndex = i
                                    }
                                }
                            }
                            Caption { visible: fieldRow.chooses || fieldRow.modelData.kind === "multiline"; text: language.shown(fieldRow.modelData.label, language.current) }
                            PlainComboBox {
                                id: stepChoice
                                visible: fieldRow.modelData.kind === "choice"
                                width: parent.width; model: visible ? fieldRow.modelData.choices : []; textRole: "label"
                                Accessible.name: fieldRow.modelData.label
                                Component.onCompleted: { for (var i = 0; i < fieldRow.modelData.choices.length; ++i) if (fieldRow.modelData.choices[i].value === fieldRow.modelData.value) currentIndex = i }
                                onActivated: function(index) { root.setStepValue(fieldRow.modelData.key, fieldRow.modelData.choices[index].value) }
                            }
                            PlainComboBox { plain: true;
                                id: scenarioBox
                                visible: fieldRow.modelData.kind === "scenario"
                                width: parent.width; model: visible ? scenariosBridge.model : null; textRole: "name"
                                Accessible.name: fieldRow.modelData.label
                                displayText: String(root.stepValues[fieldRow.modelData.key] || qsTr("Choose a scenario"))
                                onActivated: function(index) { root.setStepValue(fieldRow.modelData.key, textAt(index)) }
                            }
                            Rectangle {
                                visible: fieldRow.modelData.kind === "multiline"
                                width: parent.width; height: 84; radius: Theme.radiusSm; color: Theme.input; border.color: Theme.border
                                ScrollView {
                                    anchors.fill: parent; anchors.margins: 6; clip: true
                                    TextArea {
                                        id: stepArea; objectName: "stepArea-" + fieldRow.modelData.key
                                        text: fieldRow.modelData.kind === "multiline" ? String(fieldRow.modelData.value) : ""
                                        textFormat: TextEdit.PlainText; wrapMode: TextEdit.Wrap
                                        placeholderText: language.shown(fieldRow.modelData.hint, language.current); placeholderTextColor: Theme.dim
                                        color: Theme.text; font.pixelSize: 13; background: Item {}
                                        Accessible.name: fieldRow.modelData.label
                                        onTextChanged: if (fieldRow.modelData.kind === "multiline" && text !== root.stepValues[fieldRow.modelData.key]) root.setStepValue(fieldRow.modelData.key, text)
                                    }
                                }
                            }
                            VariableOffer {
                                objectName: "variableOffer-" + fieldRow.modelData.key
                                width: parent.width
                                visible: !fieldRow.chooses && fieldRow.modelData.kind !== "boolean" && fieldRow.modelData.key !== "selector"
                                field: fieldRow.modelData.kind === "multiline" ? stepArea : stepInput
                                empty: scenariosBridge.stepAction === "type" && fieldRow.modelData.kind === "multiline"
                            }
                            PlainCheckBox {
                                visible: fieldRow.modelData.kind === "boolean"
                                text: language.shown(fieldRow.modelData.label, language.current)
                                checked: fieldRow.modelData.kind === "boolean" && fieldRow.modelData.value === true
                                onToggled: root.setStepValue(fieldRow.modelData.key, checked)
                            }
                        }
                    }
                    Rectangle { width: parent.width; height: 1; color: Theme.borderSubtle }
                    TargetBox { id: stepNextOk; objectName: "stepNextOk"; width: parent.width; label: scenariosBridge.stepAction === "compare" ? qsTr("If true, go to") : qsTr("Then go to"); visible: scenariosBridge.stepAction !== "end" }
                    TargetBox { id: stepNextErr; objectName: "stepNextErr"; width: parent.width; label: scenariosBridge.stepAction === "compare" ? qsTr("If false, go to") : qsTr("If it fails, go to"); visible: scenariosBridge.stepAction !== "end" && scenariosBridge.selectedStepIndex > 0 }
                    PrimaryButton { width: parent.width; secondary: true; text: root.stepAdvanced ? qsTr("Hide advanced") : qsTr("Advanced"); onClicked: root.stepAdvanced = !root.stepAdvanced }
                    Column {
                        width: parent.width; spacing: 14
                        visible: root.stepAdvanced
                        FormField { id: stepTag; width: parent.width; label: qsTr("Step name"); enabled: scenariosBridge.selectedStepIndex > 0 }
                        Caption { text: qsTr("Other settings (JSON)") }
                        Rectangle {
                            width: parent.width; height: 118; radius: Theme.radiusSm; color: Theme.input; border.color: Theme.border
                            ScrollView {
                                anchors.fill: parent; anchors.margins: 6; clip: true
                                TextArea { id: stepExtra; color: Theme.text; placeholderText: qsTr("None"); placeholderTextColor: Theme.dim; font.family: Theme.monoFamily; font.pixelSize: 12; background: Item {} }
                            }
                        }
                    }
                    Text { objectName: "stepError"; visible: text !== ""; width: parent.width; wrapMode: Text.WordWrap; text: language.shown(root.stepError, language.current); textFormat: Text.PlainText; color: Theme.danger; font.pixelSize: 12 }
                    PrimaryButton { objectName: "saveStep"; width: parent.width; text: qsTr("Save step"); icon: "save"; enabled: scenariosBridge.canManage && root.stepEditorBaseline !== "" && root.stepEditorSignature() !== root.stepEditorBaseline; onClicked: root.saveStep() }
                }
            }
        }
    }

    WorkspaceDialog {
        id: variablesDialog
        objectName: "variablesDialog"
        modal: true
        width: Math.min(860, root.width - 80)
        height: Math.min(560, Overlay.overlay.height - 40)
        anchors.centerIn: Overlay.overlay
        padding: 0
        background: Rectangle { color: Theme.elevated; radius: Theme.radiusLg; border.color: Theme.border }
        contentItem: Column {
            anchors.fill: parent
            anchors.margins: 22
            spacing: 16

            RowLayout {
                width: parent.width
                height: 38
                Text { text: qsTr("Shared Variables"); color: Theme.text; font.pixelSize: 22; font.weight: Font.DemiBold; Layout.fillWidth: true }
                PrimaryButton { Layout.preferredWidth: 104; text: qsTr("New"); icon: "plus"; enabled: scenariosBridge.canManage; onClicked: root.openVariableEditor("") }
                PrimaryButton { Layout.preferredWidth: 104; text: qsTr("Close"); secondary: true; onClicked: variablesDialog.close() }
            }

            Text { id: sharedHint; width: parent.width; wrapMode: Text.WordWrap; color: Theme.muted; font.pixelSize: 12; text: qsTr("Values that all scenarios can use, for example the text of one message for every profile. In a step write the name in double braces: {{message}}.") }
            RowLayout {
                width: parent.width
                height: parent.height - 70 - sharedHint.height
                spacing: 16

                Rectangle {
                    Layout.preferredWidth: 330
                    Layout.fillHeight: true
                    radius: 14
                    color: Theme.background
                    border.color: Theme.border

                    ListView {
                        id: sharedList
                        anchors.fill: parent
                        anchors.margins: 10
                        Text { anchors.centerIn: parent; width: parent.width - 40; visible: sharedList.count === 0; horizontalAlignment: Text.AlignHCenter; wrapMode: Text.WordWrap; color: Theme.dim; font.pixelSize: 12; text: qsTr("Nothing here yet. Write a name and a value on the right and press Save.") }
                        model: settingsBridge ? settingsBridge.variablesModel : null
                        Component.onDestruction: model = null
                        spacing: 8
                        clip: true
                        delegate: Rectangle {
                            width: ListView.view.width
                            height: 54
                            radius: 12
                            color: Theme.subtle
                            border.color: Theme.border
                            Text {
                                anchors.left: parent.left
                                anchors.leftMargin: 12
                                anchors.verticalCenter: parent.verticalCenter
                                width: parent.width - 92
                                text: model.key + ": " + model.value
                                textFormat: Text.PlainText
                                color: Theme.muted
                                font.pixelSize: 12
                                elide: Text.ElideRight
                            }
                            PrimaryButton { anchors.right: delBtn.left; anchors.rightMargin: 6; anchors.verticalCenter: parent.verticalCenter; width: 32; height: 30; text: ""; icon: "settings"; secondary: true; onClicked: root.openVariableEditor(model.key) }
                            PrimaryButton {
                                id: delBtn
                                anchors.right: parent.right
                                anchors.rightMargin: 8
                                anchors.verticalCenter: parent.verticalCenter
                                width: 32
                                height: 30
                                text: ""
                                icon: "trash"
                                danger: true
                                enabled: scenariosBridge.canManage
                                onClicked: {
                                    if (settingsBridge) settingsBridge.deleteVariable(model.key)
                                    if (sharedVarKey.text === model.key) root.openVariableEditor("")
                                }
                            }
                        }
                    }
                }

                Column {
                    Layout.fillWidth: true
                    Layout.fillHeight: true
                    spacing: 14

                    FormField { id: sharedVarKey; objectName: "sharedVarKey"; width: parent.width; label: qsTr("Name"); placeholder: "message"; readonly property bool fits: text.trim() === "" || /^[^\s{}<>()\[\]:;,\/\\|"'`!?@#$%^&*+=~]+$/.test(text.trim()) }
                    Text { objectName: "sharedVarWrong"; visible: !sharedVarKey.fits; width: parent.width; wrapMode: Text.WordWrap; color: Theme.warning; font.pixelSize: 12; text: qsTr("A step cannot use a name with spaces or other signs. Write it with letters, digits, dots and dashes") }
                    Row {
                        width: parent.width
                        spacing: 10
                        PrimaryButton { width: (parent.width - 20) / 3; text: qsTr("Text"); secondary: sharedVarType.text !== "string"; onClicked: sharedVarType.text = "string" }
                        PrimaryButton { width: (parent.width - 20) / 3; text: qsTr("Number"); secondary: sharedVarType.text !== "number"; onClicked: sharedVarType.text = "number" }
                        PrimaryButton { width: (parent.width - 20) / 3; text: qsTr("List"); secondary: sharedVarType.text !== "list"; onClicked: sharedVarType.text = "list" }
                    }
                    FormField { id: sharedVarType; visible: false; text: "string" }
                    Text { text: qsTr("Value"); color: Theme.text; font.pixelSize: 12; font.weight: Font.DemiBold }
                    Rectangle {
                        width: parent.width
                        height: Math.max(64, Math.min(190, parent.height - 212 - (sharedVarKey.fits ? 0 : 50)))  // Save below it stays in the window
                        radius: 11
                        color: Theme.subtle
                        border.color: Theme.border
                        ScrollView {
                            anchors.fill: parent
                            anchors.margins: 4
                            clip: true
                            TextArea {
                                id: sharedVarValue
                                color: Theme.text
                                placeholderText: qsTr("Value or one list item per line")
                                placeholderTextColor: Theme.dim
                                background: Item {}
                                wrapMode: TextArea.Wrap
                                font.pixelSize: 13
                            }
                        }
                    }
                    Row {
                        spacing: 10
                        PrimaryButton { width: 130; text: qsTr("Save"); icon: "save"; enabled: scenariosBridge.canManage && sharedVarKey.text.trim() !== "" && sharedVarKey.fits; onClicked: if (settingsBridge) settingsBridge.saveVariable(sharedVarKey.text, sharedVarType.text, sharedVarValue.text) }
                        PrimaryButton { width: 110; text: qsTr("Clear"); secondary: true; onClicked: root.openVariableEditor("") }
                    }
                }
            }
        }
    }

    WorkspaceDialog {
        id: scenarioDialog
        objectName: "scenarioDialog"
        modal: true
        width: Math.min(760, root.width - 80)
        height: Math.min(650, root.height - 80)
        anchors.centerIn: Overlay.overlay
        padding: 0
        background: Rectangle { color: Theme.elevated; radius: Theme.radiusLg; border.color: Theme.border }
        contentItem: Column {
            anchors.fill: parent
            anchors.margins: 22
            spacing: 16
            Text { text: qsTr("Scenario Library"); color: Theme.text; font.pixelSize: 24; font.weight: Font.DemiBold }
            Row {
                width: parent.width
                spacing: 12
                PrimaryButton { width: 110; text: qsTr("New"); icon: "plus"; enabled: scenariosBridge.canManage; onClicked: scenariosBridge.createScenario(qsTr("New scenario")) }
                PrimaryButton { width: 110; text: qsTr("Duplicate"); secondary: true; enabled: scenariosBridge.canManage; onClicked: scenariosBridge.duplicateSelected(qsTr("copy")) }
                PrimaryButton { width: 110; text: qsTr("Market"); icon: "globe"; secondary: true; onClicked: appState.setPage("Marketplace") }
                PrimaryButton {
                    width: 110
                    text: qsTr("Publish")
                    icon: "globe"
                    secondary: true
                    enabled: scenariosBridge.canManage
                    onClicked: {
                        publishTitle.text = scenariosBridge.selectedName
                        publishDescription.text = scenariosBridge.selectedDescription
                        publishCategory.currentIndex = publishCategory.model.indexOf("Utility")
                        publishTags.text = ""
                        publishDialog.open()
                    }
                }
                PrimaryButton { objectName: "deleteScenario"; width: 100; text: qsTr("Delete"); danger: true; enabled: scenariosBridge.canAdmin && scenariosBridge.selectedName !== ""; onClicked: confirmDialog.ask(qsTr("Delete the scenario \"") + language.scenario(scenariosBridge.selectedName, language.current) + qsTr("\"? It cannot be brought back."), function() { scenariosBridge.deleteSelected() }) }
                PrimaryButton {
                    width: 90
                    text: root.scenarioSaved ? qsTr("Saved") : qsTr("Save")
                    icon: "save"
                    secondary: true
                    enabled: scenariosBridge.canManage
                    onClicked: {
                        scenariosBridge.saveSelected(scenarioNameEdit.text, scenarioDescEdit.text)

                    }
                }
            }
            RowLayout {
                width: parent.width
                height: parent.height - 126
                spacing: 16
                ListView {
                    Layout.preferredWidth: 330
                    Layout.fillHeight: true
                    model: scenariosBridge.model
                    Component.onDestruction: model = null
                    spacing: 8
                    clip: true
                    delegate: Rectangle {
                        width: ListView.view.width
                        height: 46
                        radius: 12
                        color: scenariosBridge.selectedName === model.name ? Theme.selection : Theme.subtle
                        border.color: scenariosBridge.selectedName === model.name ? Theme.primary : Theme.border
                        Text { anchors.left: parent.left; anchors.leftMargin: 14; anchors.top: parent.top; anchors.topMargin: 8; textFormat: Text.PlainText; text: language.scenario(model.name, language.current); color: Theme.text; font.pixelSize: 13; font.weight: Font.DemiBold; elide: Text.ElideRight; width: parent.width - 70 }
                        Text { anchors.left: parent.left; anchors.leftMargin: 14; anchors.bottom: parent.bottom; anchors.bottomMargin: 8; textFormat: Text.PlainText; text: language.counted(model.steps, "step", language.current); color: Theme.dim; font.pixelSize: 11 }
                        MouseArea { anchors.fill: parent; cursorShape: Qt.PointingHandCursor; onClicked: scenariosBridge.selectScenario(model.name) }
                    }
                }
                Column {
                    Layout.fillWidth: true
                    Layout.fillHeight: true
                    spacing: 14
                    Text { text: qsTr("Details"); color: Theme.text; font.pixelSize: 16; font.weight: Font.DemiBold }
                    FormField { id: scenarioNameEdit; width: parent.width; label: qsTr("Name"); text: scenariosBridge.selectedName }
                    FormField { id: scenarioDescEdit; width: parent.width; label: qsTr("Description"); text: scenariosBridge.selectedDescription }
                    PrimaryButton { width: 140; text: qsTr("Apply & Close"); enabled: scenariosBridge.canManage; onClicked: { scenariosBridge.saveSelected(scenarioNameEdit.text, scenarioDescEdit.text); scenarioDialog.close() } }
                }
            }
        }
    }

    WorkspaceDialog {
        id: publishDialog
        objectName: "publishDialog"
        modal: true
        property var remarks: []
        readonly property bool stopped: remarks.some(function(row) { return row.stops })
        onAboutToShow: remarks = scenariosBridge.publishReview()
        width: Math.min(520, root.width - 80)
        height: Math.min(540 + (remarks.length > 0 ? 130 : 0), Overlay.overlay.height - 40)
        anchors.centerIn: Overlay.overlay
        padding: 0
        background: Rectangle { color: Theme.elevated; radius: Theme.radiusLg; border.color: Theme.border }
        contentItem: Column {
            anchors.fill: parent
            anchors.margins: 22
            spacing: 14
            Text { text: qsTr("Publish Scenario"); color: Theme.text; font.pixelSize: 24; font.weight: Font.DemiBold }
            Text { text: qsTr("Everybody will see the scenario in the store, with everything that is written in its steps."); color: Theme.muted; font.pixelSize: 13; wrapMode: Text.Wrap; width: parent.width }
            FormField { id: publishTitle; width: parent.width; label: qsTr("Title") }
            FormField { id: publishDescription; width: parent.width; label: qsTr("Description") }
            Text { text: qsTr("Category"); color: Theme.dim; font.pixelSize: 11; font.bold: true }
            PlainComboBox { id: publishCategory; objectName: "publishCategory"; width: parent.width; model: ["Social", "Ads", "E-commerce", "Scraping", "Warm-up", "QA", "Utility"]; Accessible.name: qsTr("Category") }
            Text { text: qsTr("Tags"); color: Theme.text; font.pixelSize: 12; font.weight: Font.DemiBold }
            Rectangle {
                width: parent.width
                height: 60
                radius: 11
                color: Theme.subtle
                border.color: Theme.border
                TextArea {
                    id: publishTags
                    anchors.fill: parent
                    anchors.margins: 10
                    color: Theme.text
                    placeholderText: qsTr("comma separated tags")
                    placeholderTextColor: Theme.dim
                    background: Item {}
                    wrapMode: TextArea.Wrap
                }
            }
            Text {
                width: parent.width; visible: publishDialog.remarks.length > 0; wrapMode: Text.WordWrap; font.pixelSize: 13; font.weight: Font.DemiBold
                color: publishDialog.stopped ? Theme.danger : Theme.warning
                text: publishDialog.stopped ? qsTr("It cannot be published like this:") : qsTr("Look whether everybody may read this:")
            }
            ListView {
                objectName: "publishRemarks"
                width: parent.width; height: 92; visible: publishDialog.remarks.length > 0; clip: true; spacing: 6; model: publishDialog.remarks
                ScrollBar.vertical: ScrollBar {}
                delegate: Text {
                    required property var modelData
                    width: ListView.view.width - 12; text: qsTr("Step ") + modelData.step + ": " + language.shown(modelData.text, language.current); textFormat: Text.PlainText
                    color: modelData.stops ? Theme.danger : Theme.text; font.pixelSize: 12; wrapMode: Text.WordWrap
                }
            }
            Row {
                spacing: 10
                PrimaryButton {
                    objectName: "publishNow"
                    width: 130
                    text: qsTr("Publish")
                    icon: "globe"
                    enabled: scenariosBridge.canManage && !publishDialog.stopped
                    onClicked: {
                        scenariosBridge.publishSelectedToMarket(publishTitle.text, publishDescription.text, publishCategory.model[publishCategory.currentIndex], publishTags.text)
                        publishDialog.close()
                    }
                }
                PrimaryButton { width: 110; text: qsTr("Cancel"); secondary: true; onClicked: publishDialog.close() }
            }
        }
    }

    PlainMenu {
        id: stepMenu
        PlainMenuItem { text: qsTr("Edit step"); onTriggered: root.reloadStepEditor() }
        PlainMenuItem { text: qsTr("Duplicate step"); enabled: scenariosBridge.canManage; onTriggered: scenariosBridge.duplicateStep() }
        PlainMenuSeparator {}
        PlainMenuItem { text: qsTr("Move before"); enabled: scenariosBridge.canManage; onTriggered: scenariosBridge.moveStep(-1) }
        PlainMenuItem { text: qsTr("Move after"); enabled: scenariosBridge.canManage; onTriggered: scenariosBridge.moveStep(1) }
        PlainMenuSeparator {}
        PlainMenuItem { danger: true; text: qsTr("Delete step"); enabled: scenariosBridge.canManage; onTriggered: root.confirmDeleteStep() }
    }
    PlainMenu {
        id: linkMenu
        property int sourceRow: -1
        property int targetRow: -1
        property string kind: "ok"
        PlainMenuItem {
            text: linkMenu.kind === "err" ? qsTr("Delete error link") : qsTr("Delete success link")
            enabled: scenariosBridge.canManage
            onTriggered: scenariosBridge.deleteLink(linkMenu.sourceRow, linkMenu.targetRow, linkMenu.kind)
        }
    }
    Timer { id: fitTimer; interval: 50; onTriggered: { scenariosBridge.setColumns(Math.floor((actionCanvas.width - 20) / 270)); fitAgain.restart() } }  // when the cards have their size
    Timer { id: fitAgain; interval: 1; onTriggered: actionCanvas.fitView() }  // a timer ends with the page, a delayed call does not
    Component.onCompleted: { root.lastCanvasScenarioName = scenariosBridge.selectedName; root.reloadStepEditor(); fitTimer.start() }
}
