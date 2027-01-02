import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import theme 1.0

// Variables of a profile as rows of a name and a value. The text stays the source: `json` comes in, `edited` gives it back.
ColumnLayout {
    id: root
    property string json: "{}"
    property string secret: ""  // it has a field of its own above
    property string written: ""
    property var rows: []
    property int count: 0
    property bool readable: true
    property string problem: ""
    signal edited(string json)
    spacing: 8

    function load() {
        var found
        try { found = JSON.parse(json.trim() === "" ? "{}" : json) } catch (error) { found = null }
        readable = found !== null && typeof found === "object" && !Array.isArray(found)
        if (!readable) { rows = []; count = 0; problem = qsTr("The text has a mistake, so there is no table. Show it as text and correct it"); return }
        rows = Object.keys(found).map(function(name) { var was = found[name]; return { name: name, value: was === null ? "" : typeof was === "string" ? was : JSON.stringify(was), was: was, touched: false } })
        show()
    }
    function show() { count = 0; count = rows.length; check() }
    function remove(place) { rows.splice(place, 1); show(); write() }  // the row is gone after show()
    function check() {
        var names = {}, twice = "", nameless = false, odd = false
        rows.forEach(function(row) { var name = row.name.trim(); if (name === "") { if (row.value !== "") nameless = true } else if (names[name]) twice = name; if (name !== "" && !/^[^\s{}<>()\[\]:;,\/\\|"'`!?@#$%^&*+=~]+$/.test(name)) odd = true; names[name] = true })
        problem = nameless ? qsTr("Write a name for the value, otherwise it is not saved") : twice !== "" ? qsTr("This name is used twice, only the last value is saved: ") + twice : odd ? qsTr("A step cannot use a name with spaces or other signs. Write it with letters, digits, dots and dashes") : ""
    }
    function write() {
        var out = {}
        rows.forEach(function(row) { if (row.name.trim() !== "") out[row.name.trim()] = row.touched ? row.value : row.was })
        written = JSON.stringify(out, null, 2); check(); edited(written)
    }
    onJsonChanged: if (json !== written) load()
    Component.onCompleted: load()

    component Cell: TextField {
        color: Theme.text; placeholderTextColor: Theme.dim; font.pixelSize: 13; leftPadding: 12; rightPadding: 12; implicitHeight: 38; selectByMouse: true
        background: Rectangle { color: Theme.input; radius: Theme.radiusSm; border.color: parent.activeFocus ? Theme.primaryInk : Theme.border; border.width: parent.activeFocus ? 2 : 1 }
    }
    Repeater {
        model: root.count
        RowLayout {
            required property int index
            readonly property var row: root.rows[index] || ({ name: "", value: "" })
            Layout.fillWidth: true; spacing: 8
            visible: root.secret === "" || row.value !== root.secret
            Cell { objectName: "variableName"; Layout.preferredWidth: 200; text: parent.row.name; placeholderText: qsTr("Name"); Accessible.name: qsTr("Name"); onTextEdited: { root.rows[parent.index].name = text; root.write() } }
            Cell { objectName: "variableValue"; Layout.fillWidth: true; text: parent.row.value; placeholderText: qsTr("Value"); Accessible.name: qsTr("Value"); onTextEdited: { root.rows[parent.index].value = text; root.rows[parent.index].touched = true; root.write() } }
            PrimaryButton { objectName: "variableRemove"; secondary: true; text: qsTr("Delete"); onClicked: root.remove(parent.index) }
        }
    }
    Text { objectName: "variableProblem"; visible: root.problem !== ""; Layout.fillWidth: true; wrapMode: Text.WordWrap; textFormat: Text.PlainText; color: Theme.warning; font.pixelSize: 12; text: root.problem }
    PrimaryButton { objectName: "variableAdd"; enabled: root.readable; secondary: true; text: qsTr("Add a variable"); icon: "plus"; onClicked: { root.rows.push({ name: "", value: "", was: "", touched: true }); root.show() } }
}
