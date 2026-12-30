import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import theme 1.0

// Work for a colleague: only what to do is required.
WorkspaceDialog {
    id: root
    objectName: "assignmentDialog"
    readonly property var people: [{id: "", name: qsTr("Nobody yet")}].concat(assignmentsBridge.people)
    readonly property var scenarios: [{id: "", name: qsTr("No scenario")}].concat(assignmentsBridge.scenarios)
    readonly property var days: [-1, 0, 1, 3, 7]
    function start() {
        what.text = ""; details.text = ""; who.currentIndex = 0; due.currentIndex = 0; work.currentIndex = 0; urgent.checked = false
        assignmentsBridge.prepare()
        open()
        what.take()
    }
    modal: true
    width: Math.min(560, Overlay.overlay.width - 80)
    height: Math.min(body.implicitHeight + 48, Overlay.overlay.height - 60)
    anchors.centerIn: Overlay.overlay
    padding: 0
    closePolicy: Popup.CloseOnEscape
    background: Rectangle { color: Theme.card; radius: Theme.radiusLg; border.color: Theme.border }
    contentItem: ColumnLayout {
        id: body
        anchors.fill: parent; anchors.margins: 24; spacing: 12
        Text { Layout.fillWidth: true; text: qsTr("New assignment"); color: Theme.text; font.pixelSize: 20; font.weight: Font.DemiBold }
        FormField { id: what; objectName: "newAssignmentTitle"; Layout.fillWidth: true; label: qsTr("What to do") }
        FormField { id: details; objectName: "newAssignmentDetails"; Layout.fillWidth: true; label: qsTr("Details, if needed") }
        GridLayout {
            Layout.fillWidth: true; columns: 2; columnSpacing: 14; rowSpacing: 5
            Text { text: qsTr("For whom"); color: Theme.muted; font.pixelSize: 11; font.weight: Font.DemiBold }
            Text { text: qsTr("By when"); color: Theme.muted; font.pixelSize: 11; font.weight: Font.DemiBold }
            PlainComboBox { id: who; objectName: "newAssignmentPerson"; plain: true; Layout.fillWidth: true; Layout.preferredWidth: 1; model: root.people; textRole: "name"; Accessible.name: qsTr("For whom") }
            PlainComboBox { id: due; objectName: "newAssignmentDue"; Layout.fillWidth: true; Layout.preferredWidth: 1; model: ["No date", "Today", "Tomorrow", "In 3 days", "In a week"]; Accessible.name: qsTr("By when") }
        }
        Text { text: qsTr("Scenario to run"); color: Theme.muted; font.pixelSize: 11; font.weight: Font.DemiBold }
        PlainComboBox { id: work; objectName: "newAssignmentScenario"; plain: true; Layout.fillWidth: true; model: root.scenarios; textRole: "name"; Accessible.name: qsTr("Scenario to run") }
        Text { Layout.fillWidth: true; visible: work.currentIndex > 0; text: qsTr("The work can be accepted only after this scenario has finished without errors."); color: Theme.muted; font.pixelSize: 12; wrapMode: Text.WordWrap }
        PlainCheckBox { id: urgent; objectName: "newAssignmentUrgent"; text: qsTr("Urgent") }
        RowLayout {
            Layout.fillWidth: true; Layout.topMargin: 6; spacing: 8
            Item { Layout.fillWidth: true }
            PrimaryButton { text: qsTr("Cancel"); secondary: true; onClicked: root.close() }
            PrimaryButton {
                objectName: "giveAssignment"; text: qsTr("Give"); icon: "check"; enabled: !assignmentsBridge.busy && what.text.trim() !== ""
                onClicked: { assignmentsBridge.give(what.text, details.text, root.people[who.currentIndex].id, root.scenarios[work.currentIndex].id, root.days[due.currentIndex], urgent.checked); root.close() }
            }
        }
    }
}
