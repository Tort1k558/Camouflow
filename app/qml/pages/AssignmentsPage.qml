import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import theme 1.0
import "../components"

// What colleagues gave this person, and how it goes.
Item {
    id: root
    objectName: "assignmentsPage"
    readonly property var bridge: assignmentsBridge
    readonly property var item: bridge.selected
    readonly property bool opened: item.id !== undefined
    property var picked: []
    property var values: ({})
    property string shownId: ""
    function toggle(id) { picked = picked.indexOf(id) >= 0 ? picked.filter(function(other) { return other !== id }) : picked.concat([id]) }
    function filled() {
        if (!item.fixedProfile && picked.length === 0) return false
        for (var i = 0; i < item.inputs.length; i++) if (!(values[item.inputs[i].name] || "").trim()) return false
        return true
    }
    function start() { bridge.launch(picked, values); picked = [] }
    Connections {
        target: assignmentsBridge
        function onChanged() { if (root.opened && root.item.id !== root.shownId) { root.shownId = root.item.id; root.picked = []; root.values = ({}) } }
    }
    ConfirmDialog { id: confirm; width: Math.min(520, root.width - 48) }

    ColumnLayout {
        anchors.fill: parent; anchors.margins: 28; spacing: 18
        PageHeader { Layout.fillWidth: true; title: "Assignments"; subtitle: "Work your team gave you. Start it here, and the result goes back by itself" }

        Rectangle {
            Layout.fillWidth: true
            visible: bridge.notices.length > 0
            implicitHeight: news.implicitHeight + 28; radius: Theme.radius; color: Theme.selection; border.color: Theme.primary
            ColumnLayout {
                id: news
                x: 18; y: 14; width: parent.width - 36; spacing: 2
                Repeater {
                    model: bridge.notices
                    delegate: ItemDelegate {
                        required property var modelData
                        Layout.fillWidth: true; Layout.preferredHeight: 34; padding: 0
                        background: null
                        Accessible.name: modelData.text + ": " + modelData.title
                        contentItem: Text { text: modelData.text + ": " + modelData.title + "  ·  " + modelData.when; textFormat: Text.PlainText; color: Theme.text; font.pixelSize: 13; elide: Text.ElideRight; verticalAlignment: Text.AlignVCenter; font.underline: parent.hovered && modelData.assignment !== "" }
                        onClicked: modelData.assignment !== "" ? bridge.select(modelData.assignment) : bridge.readAll()
                    }
                }
                PrimaryButton { objectName: "readNotices"; text: "Mark all as read"; secondary: true; onClicked: bridge.readAll() }
            }
        }

        RowLayout {
            Layout.fillWidth: true; Layout.fillHeight: true; spacing: 22
            ListView {
                id: list
                objectName: "assignmentList"
                Component.onDestruction: model = null
                Layout.preferredWidth: 340; Layout.maximumWidth: 340; Layout.fillHeight: true
                clip: true; spacing: 10; model: bridge.items
                ScrollBar.vertical: ScrollBar {}
                EmptyState { anchors.centerIn: parent; width: parent.width - 24; visible: list.count === 0; title: "Nothing to do"; description: "Assignments from your team appear here."; icon: "check" }
                delegate: ItemDelegate {
                    required property var modelData
                    objectName: "assignment_" + modelData.title
                    width: ListView.view.width; padding: 16
                    Accessible.name: modelData.title
                    background: Rectangle { radius: Theme.radius; color: root.item.id === modelData.id ? Theme.selection : parent.hovered ? Theme.subtle : Theme.card; border.color: root.item.id === modelData.id ? Theme.primary : Theme.border }
                    contentItem: ColumnLayout {
                        spacing: 6
                        Text { Layout.fillWidth: true; text: modelData.title; textFormat: Text.PlainText; color: Theme.text; font.pixelSize: 15; font.weight: Font.DemiBold; wrapMode: Text.WordWrap }
                        Text { Layout.fillWidth: true; text: modelData.state + (modelData.person ? " · " + modelData.person : "") + (modelData.urgent ? " · urgent" : ""); textFormat: Text.PlainText; color: Theme.muted; font.pixelSize: 12; wrapMode: Text.WordWrap }
                        Text { visible: modelData.due !== ""; text: (modelData.late ? "Overdue: " : "Due ") + modelData.due; color: modelData.late ? Theme.danger : Theme.muted; font.pixelSize: 12 }
                    }
                    onClicked: bridge.select(modelData.id)
                }
            }
            Rectangle {
                Layout.fillWidth: true; Layout.fillHeight: true; radius: Theme.radius; color: Theme.card; border.color: Theme.border
                EmptyState { anchors.centerIn: parent; width: Math.min(380, parent.width - 48); visible: !root.opened && bridge.error === ""; title: list.count ? "Choose an assignment" : "All done"; description: list.count ? "Its details and buttons appear here." : "You will see a number in the menu when something new arrives."; icon: "check" }
                ScrollView {
                    anchors.fill: parent; anchors.margins: 24; clip: true; contentWidth: availableWidth
                    ColumnLayout {
                        width: parent.width; spacing: 16
                        Text { objectName: "assignmentError"; Layout.fillWidth: true; visible: text !== ""; text: bridge.error; textFormat: Text.PlainText; color: Theme.danger; font.pixelSize: 13; wrapMode: Text.WordWrap }
                        Text { Layout.fillWidth: true; visible: root.opened; text: root.opened ? root.item.title : ""; textFormat: Text.PlainText; color: Theme.text; font.pixelSize: 22; font.weight: Font.DemiBold; wrapMode: Text.WordWrap }
                        Text { objectName: "assignmentState"; Layout.fillWidth: true; visible: root.opened; text: root.opened ? root.item.state + (root.item.due ? " · due " + root.item.due : "") : ""; color: Theme.muted; font.pixelSize: 13 }
                        Text { Layout.fillWidth: true; visible: root.opened && root.item.description !== ""; text: root.opened ? root.item.description : ""; textFormat: Text.PlainText; color: Theme.text; font.pixelSize: 14; lineHeight: 1.25; wrapMode: Text.WordWrap }

                        ColumnLayout {
                            Layout.fillWidth: true; spacing: 8; visible: root.opened && root.item.results.length > 0
                            Text { text: "Results"; color: Theme.text; font.pixelSize: 15; font.weight: Font.DemiBold }
                            Repeater {
                                model: root.opened ? root.item.results : []
                                delegate: RowLayout {
                                    required property var modelData
                                    Layout.fillWidth: true; spacing: 12
                                    ColumnLayout {
                                        Layout.fillWidth: true; spacing: 2
                                        Text { Layout.fillWidth: true; text: modelData.profile; textFormat: Text.PlainText; color: Theme.text; font.pixelSize: 13; elide: Text.ElideRight }
                                        Text { Layout.fillWidth: true; visible: modelData.error !== ""; text: modelData.error; textFormat: Text.PlainText; color: Theme.muted; font.pixelSize: 12; wrapMode: Text.WordWrap }
                                    }
                                    Text { text: modelData.state; color: modelData.bad ? Theme.danger : modelData.good ? Theme.primaryInk : Theme.muted; font.pixelSize: 13; font.weight: Font.DemiBold }
                                }
                            }
                        }

                        ColumnLayout {
                            Layout.fillWidth: true; spacing: 10; visible: root.opened && root.item.canLaunch
                            Text { Layout.fillWidth: true; text: root.opened && root.item.scenario ? "Scenario: " + root.item.scenario : ""; textFormat: Text.PlainText; color: Theme.text; font.pixelSize: 15; font.weight: Font.DemiBold; wrapMode: Text.WordWrap }
                            Flow {
                                Layout.fillWidth: true; spacing: 8; visible: root.opened && !root.item.fixedProfile
                                Repeater {
                                    model: root.opened && !root.item.fixedProfile ? root.item.profiles : []
                                    delegate: PlainCheckBox {
                                        required property var modelData
                                        objectName: "pick_" + modelData.name
                                        text: modelData.name + (modelData.tag ? "  ·  " + modelData.tag : "")
                                        checked: root.picked.indexOf(modelData.id) >= 0
                                        onToggled: root.toggle(modelData.id)
                                    }
                                }
                            }
                            Repeater {
                                model: root.opened ? root.item.inputs : []
                                delegate: FormField {
                                    required property var modelData
                                    Layout.fillWidth: true; label: modelData.label; placeholder: "Required"
                                    onTextChanged: { var next = Object.assign({}, root.values); next[modelData.name] = text; root.values = next }
                                }
                            }
                            PrimaryButton {
                                objectName: "startAssignment"
                                text: root.picked.length > 1 ? "Start on " + root.picked.length + " profiles" : "Start"; icon: "play"
                                enabled: !bridge.busy && root.opened && root.filled()
                                onClicked: bridge.runsHere ? root.start() : confirm.ask("This computer does not accept remote runs yet. Turn them on? Only runs you start yourself come here. You can turn it off in Settings.", root.start, "Turn on and start")
                            }
                            Text { Layout.fillWidth: true; text: "Runs on this computer. When every profile succeeds, the assignment goes to review by itself."; color: Theme.muted; font.pixelSize: 12; wrapMode: Text.WordWrap }
                        }

                        Flow {
                            Layout.fillWidth: true; spacing: 8
                            Repeater {
                                model: root.opened ? root.item.moves : []
                                delegate: PrimaryButton {
                                    required property var modelData
                                    required property int index
                                    objectName: "move_" + modelData.to
                                    text: modelData.text; secondary: index > 0; enabled: !bridge.busy
                                    onClicked: bridge.move(modelData.to)
                                }
                            }
                        }

                        ColumnLayout {
                            Layout.fillWidth: true; spacing: 10; visible: root.opened
                            Text { text: "Discussion"; color: Theme.text; font.pixelSize: 15; font.weight: Font.DemiBold }
                            Repeater {
                                model: root.opened ? root.item.comments : []
                                delegate: ColumnLayout {
                                    required property var modelData
                                    Layout.fillWidth: true; spacing: 2
                                    Text { text: modelData.who + "  ·  " + modelData.when; textFormat: Text.PlainText; color: Theme.muted; font.pixelSize: 12 }
                                    Text { Layout.fillWidth: true; text: modelData.body; textFormat: Text.PlainText; color: Theme.text; font.pixelSize: 13; wrapMode: Text.WordWrap }
                                }
                            }
                            RowLayout {
                                Layout.fillWidth: true; spacing: 8
                                FormField { id: comment; objectName: "assignmentComment"; Layout.fillWidth: true; label: "Write to the team"; placeholder: "Question or result" }
                                PrimaryButton { objectName: "sendComment"; Layout.alignment: Qt.AlignBottom; text: "Send"; secondary: true; enabled: !bridge.busy && comment.text.trim() !== ""; onClicked: { bridge.comment(comment.text); comment.text = "" } }
                            }
                        }
                    }
                }
            }
        }
    }
}
