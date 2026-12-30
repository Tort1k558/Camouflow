import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import theme 1.0

Flickable {
    id: root
    objectName: "scenarioRecorderPanel"
    property string recordingProblem: "Choose a profile"
    property string candidateSignature: ""
    readonly property bool reviewing: recorderBridge.hasDraft && !recorderBridge.active  // what helped to begin is no longer needed
    onReviewingChanged: contentY = 0
    readonly property var menuWords: ({text: qsTr("Save this text"), table: qsTr("Save the whole table"), wait: qsTr("Wait until this appears"), saved: qsTr("Added to the task"),
                                       none: qsTr("This element cannot be found again. Click something next to it."), time: qsTr("Time"), profile: qsTr("Profile"), value: qsTr("Value"), price: qsTr("Price")})
    function syncCandidates() {
        if (recorderBridge.active) return
        var signature = JSON.stringify(recorderBridge.parameterCandidates)
        if (signature === candidateSignature) return
        candidateSignature = signature
        inputs.clear()
        var candidates = recorderBridge.parameterCandidates
        for (var i = 0; i < candidates.length; i++) inputs.append({value: candidates[i].value, label: candidates[i].own ? language.shown(candidates[i].label, language.current) : candidates[i].label, name: "input_" + (i + 1), selected: false})
    }
    function selectedInputs() {
        var result = []
        for (var i = 0; i < inputs.count; i++) {
            var field = inputs.get(i)
            if (field.selected) result.push({name: field.name, label: field.label, value: field.value})
        }
        return result
    }
    ListModel { id: inputs }
    ListModel { id: columns }
    property string columnSignature: ""
    function syncColumns() {
        if (recorderBridge.active) return
        var rows = recorderBridge.savedColumns, signature = JSON.stringify(rows)
        if (signature === columnSignature) return
        columnSignature = signature
        columns.clear()
        for (var i = 0; i < rows.length; i++) columns.append({name: rows[i].name, sample: rows[i].sample})
    }
    function applyColumns() {
        var names = []
        for (var i = 0; i < columns.count; i++) names.push(columns.get(i).name)
        recorderBridge.nameColumns(names)
    }
    Component.onCompleted: { syncCandidates(); syncColumns() }
    Connections { target: recorderBridge; function onChanged() { root.syncCandidates(); root.syncColumns() } }
    Connections { target: profilesBridge; function onModelChanged() { root.recordingProblem = recorderBridge.recordingIssue(profile.currentText) } }
    clip: true
    contentWidth: width
    contentHeight: body.implicitHeight + 48
    ScrollBar.vertical: ScrollBar {}
    ConfirmDialog { id: discardDialog; width: Math.min(460, root.width - 48) }
    ColumnLayout {
        id: body
        x: 28; y: 24; width: parent.width - 56; spacing: 16
        PageHeader { title: qsTr("Record a task"); subtitle: qsTr("1. Show the actions   →   2. Choose changing inputs   →   3. Save your task"); Layout.fillWidth: true }
        Text {
            visible: !root.reviewing
            Layout.fillWidth: true; wrapMode: Text.WordWrap; color: Theme.muted
            text: qsTr("A browser opens, you do the task once, and your clicks and typing become steps. Several tabs and answers to questions of the site are recorded, too; files that you upload are not. Close the profile before starting.") + "\n\n" + qsTr("To take a price, a text or a whole table from the page, press the right mouse button on it.")
        }
        RowLayout {
            visible: !root.reviewing
            Layout.fillWidth: true; spacing: 12
            ColumnLayout {
                visible: profile.count > 0 || recorderBridge.active || recorderBridge.hasDraft
                Layout.preferredWidth: 220
                Text { text: qsTr("Profile"); color: Theme.dim; font.pixelSize: 11; font.bold: true }
                PlainComboBox { plain: true; takeOnly: true; objectName: "recordProfile"; id: profile; onCurrentTextChanged: root.recordingProblem = recorderBridge.recordingIssue(currentText); Layout.fillWidth: true; model: profilesBridge.selectionModel; textRole: "name"; visible: count > 0 && !recorderBridge.active && !recorderBridge.hasDraft }
                Text { textFormat: Text.PlainText; text: recorderBridge.profileName; visible: recorderBridge.active || recorderBridge.hasDraft; Layout.fillWidth: true; Layout.preferredHeight: 38; color: Theme.text; verticalAlignment: Text.AlignVCenter; elide: Text.ElideRight }
            }
            FormField { id: startUrl; Layout.fillWidth: true; label: qsTr("Website address"); text: recorderBridge.startUrl; placeholder: "https://example.com"; enabled: !recorderBridge.active && !recorderBridge.hasDraft }
        }
        Text { Layout.fillWidth: true; visible: profile.count > 0 && !recorderBridge.active && !recorderBridge.hasDraft && root.recordingProblem !== ""; textFormat: Text.PlainText; text: language.shown(root.recordingProblem, language.current); color: Theme.warning; wrapMode: Text.WordWrap }
        NoProfilesHint { Layout.fillWidth: true; count: profile.count }
        RowLayout {
            PrimaryButton { visible: !root.reviewing; text: qsTr("Start recording"); icon: "play"; enabled: !recorderBridge.active && !recorderBridge.hasDraft && profile.currentIndex >= 0 && root.recordingProblem === "" && startUrl.text.trim() !== ""; onClicked: { recorderBridge.speak(root.menuWords); recorderBridge.start(profile.currentText, startUrl.text) } }
            PrimaryButton { visible: !root.reviewing; text: qsTr("Stop"); secondary: true; enabled: recorderBridge.active; onClicked: recorderBridge.stop() }
            Text { visible: profile.count > 0 || recorderBridge.active || recorderBridge.hasDraft; textFormat: Text.PlainText; text: language.shown(recorderBridge.status, language.current); color: Theme.muted; Layout.fillWidth: true; wrapMode: Text.WordWrap }
        }
        RowLayout {
            Layout.fillWidth: true; visible: recorderBridge.hasDraft && !recorderBridge.active
            FormField { id: recordingName; Layout.fillWidth: true; label: qsTr("Task name"); placeholder: qsTr("Download monthly report") }
            PrimaryButton { Layout.alignment: Qt.AlignBottom; Layout.bottomMargin: 1; objectName: "saveRecordedTask"; text: qsTr("Save task"); icon: "save"; enabled: !recorderBridge.active && !recorderBridge.saving && recorderBridge.hasDraft && recordingName.text.trim() !== "" && scenariosBridge.canManage; onClicked: { root.applyColumns(); recorderBridge.saveTask(recordingName.text, root.selectedInputs()) } }
            PrimaryButton { Layout.alignment: Qt.AlignBottom; Layout.bottomMargin: 1; text: qsTr("Save & edit"); secondary: true; icon: "save"; enabled: !recorderBridge.active && !recorderBridge.saving && recorderBridge.hasDraft && recordingName.text.trim() !== "" && scenariosBridge.canManage; onClicked: { root.applyColumns(); recorderBridge.save(recordingName.text) } }
            PrimaryButton { Layout.alignment: Qt.AlignBottom; Layout.bottomMargin: 1; text: qsTr("Discard"); danger: true; enabled: !recorderBridge.active && !recorderBridge.saving && recorderBridge.hasDraft; onClicked: discardDialog.ask(qsTr("Discard this unsaved recording?"), function() { recorderBridge.discard() }, qsTr("Discard")) }
        }
        Text {
            Layout.fillWidth: true; color: Theme.dim; font.pixelSize: 12; wrapMode: Text.WordWrap
            text: qsTr("Passwords are not recorded: {{password}} and other secrets are taken from the variables of the profile. Everything else you type is recorded as it is, so look at it before you share the task. Stop closes the browser. A recording that is not saved is lost when you close CamouFlow.")
        }
        Text { Layout.fillWidth: true; visible: text !== ""; textFormat: Text.PlainText; text: language.lines(recorderBridge.warnings, language.current); color: Theme.warning; wrapMode: Text.WordWrap }
        Text { text: qsTr("Recorded actions"); color: Theme.text; font.pixelSize: 16; font.weight: Font.DemiBold; visible: recorderBridge.hasDraft }
        ListView {
            objectName: "recordedActionsList"
            Layout.fillWidth: true; Layout.preferredHeight: Math.min(192, count * 63 - 6); visible: recorderBridge.hasDraft
            model: recorderBridge.recordedActions; clip: true; spacing: 6; ScrollBar.vertical: ScrollBar {}
            delegate: Rectangle {
                required property var modelData
                width: ListView.view.width; height: actionBody.implicitHeight + 20; radius: Theme.radiusSm; color: Theme.card; border.color: Theme.border
                ColumnLayout {
                    id: actionBody; anchors.left: parent.left; anchors.right: parent.right; anchors.top: parent.top; anchors.margins: 10; spacing: 4
                    Text { text: modelData.number + ". " + language.shown(modelData.title, language.current); color: Theme.text; font.weight: Font.DemiBold }
                    Text { Layout.fillWidth: true; text: modelData.own ? language.shown(modelData.detail, language.current) : modelData.detail; textFormat: Text.PlainText; color: Theme.muted; font.pixelSize: 12; wrapMode: Text.WordWrap }
                }
            }
        }
        ColumnLayout {
            objectName: "savedColumns"
            Layout.fillWidth: true; visible: recorderBridge.hasDraft && !recorderBridge.active && columns.count > 0; spacing: 10
            Text { text: qsTr("What did you save?"); color: Theme.text; font.pixelSize: 16; font.weight: Font.DemiBold }
            Text { Layout.fillWidth: true; text: qsTr("These are the columns of your table. Call them as you like."); color: Theme.muted; wrapMode: Text.WordWrap }
            Repeater {
                model: columns
                RowLayout {
                    required property int index
                    required property var model
                    Layout.fillWidth: true; spacing: 14
                    FormField { objectName: "column_" + index; Layout.preferredWidth: 260; Layout.fillWidth: false; label: qsTr("Column") + " " + (index + 1); text: model.name; onTextChanged: columns.setProperty(index, "name", text) }
                    Text { Layout.fillWidth: true; Layout.alignment: Qt.AlignBottom; Layout.bottomMargin: 11; textFormat: Text.PlainText; text: model.sample; color: Theme.muted; font.pixelSize: 13; elide: Text.ElideRight }
                }
            }
        }
        ColumnLayout {
            Layout.fillWidth: true; visible: recorderBridge.hasDraft && !recorderBridge.active; spacing: 10
            Text { text: qsTr("What changes between runs?"); color: Theme.text; font.pixelSize: 16; font.weight: Font.DemiBold }
            Text { Layout.fillWidth: true; text: qsTr("Select values to ask for when running the task. Equal recorded values change together. Secrets stay in profile variables.") + " " + qsTr("Tick the address to collect from many pages with one task."); color: Theme.muted; wrapMode: Text.WordWrap }
            Repeater {
                model: inputs
                ColumnLayout {
                    required property int index
                    required property var model
                    Layout.fillWidth: true; spacing: 6
                    PlainCheckBox { text: model.label + ": " + model.value.substring(0, 100); checked: model.selected; onClicked: inputs.setProperty(index, "selected", checked) }
                    RowLayout {
                        Layout.fillWidth: true; visible: model.selected
                        FormField { Layout.fillWidth: true; label: qsTr("Field label"); text: model.label; onTextChanged: inputs.setProperty(index, "label", text) }
                        FormField { Layout.preferredWidth: 200; visible: showDefinition.checked; label: qsTr("Variable name"); text: model.name; onTextChanged: inputs.setProperty(index, "name", text) }
                    }
                }
            }
            PlainCheckBox { id: showDefinition; text: qsTr("Show technical definition") }
            ScrollView {
                Layout.fillWidth: true; Layout.preferredHeight: 200; visible: showDefinition.checked
                TextArea { text: recorderBridge.preview; readOnly: true; selectByMouse: true; font.family: Theme.monoFamily; font.pixelSize: 12; color: Theme.text; wrapMode: TextEdit.Wrap }
            }
        }
    }
}
