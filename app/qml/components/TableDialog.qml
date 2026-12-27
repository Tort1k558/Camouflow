import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import theme 1.0

WorkspaceDialog {
    id: root
    objectName: "tableDialog"
    property var table: ({ path: "", name: "", head: [], rows: [], total: 0, columns: 0 })
    readonly property var widths: measure()
    function show(value) { table = value; open(); sideways.contentX = 0; if (table.head.length) body.positionViewAtBeginning(); else body.positionViewAtEnd() }  // a log grows at its end
    // By the longest text of a column, so that nothing jumps while the person scrolls.
    function measure() {
        var found = [], lines = table.rows.slice(0, 200)
        for (var c = 0; c < table.columns; c++) {
            var longest = table.head.length ? language.shown(table.head[c], language.current).length : 0
            for (var r = 0; r < lines.length; r++) longest = Math.max(longest, language.cell(table.head[c], lines[r][c], language.current).length)
            found.push(Math.max(70, Math.min(360, longest * 8 + 28)))
        }
        return found
    }
    anchors.centerIn: Overlay.overlay
    width: Math.min(980, Overlay.overlay.width - 48)
    height: Math.min(640, Overlay.overlay.height - 48)
    padding: 22
    component Line: Row {
        id: line
        property var cells: []
        property bool strong: false
        Repeater {
            model: line.cells
            delegate: Text {
                required property var modelData
                required property int index
                width: root.widths[index] || 70; height: 34; leftPadding: 12; rightPadding: 8
                verticalAlignment: Text.AlignVCenter; elide: Text.ElideRight; maximumLineCount: 1
                text: (line.strong ? String(modelData) : language.cell(root.table.head[index], modelData, language.current)).replace(/\n/g, " "); textFormat: Text.PlainText
                color: line.strong ? Theme.muted : Theme.text; font.pixelSize: line.strong ? 12 : 13; font.weight: line.strong ? Font.DemiBold : Font.Normal
            }
        }
    }
    contentItem: ColumnLayout {
        spacing: 12
        RowLayout {
            Layout.fillWidth: true; spacing: 10
            ColumnLayout {
                Layout.fillWidth: true; spacing: 2
                Text { Layout.fillWidth: true; text: root.table.name; textFormat: Text.PlainText; color: Theme.text; font.pixelSize: 20; font.weight: Font.Medium; elide: Text.ElideMiddle }
                Text { objectName: "tableCount"; text: qsTr("Rows: ") + root.table.total + (root.table.rows.length < root.table.total ? qsTr(", the last shown: ") + root.table.rows.length : ""); color: Theme.muted; font.pixelSize: 12 }
            }
            PrimaryButton { objectName: "closeTable"; icon: "close"; text: ""; tooltip: qsTr("Close"); secondary: true; onClicked: root.close() }
        }
        Rectangle {
            Layout.fillWidth: true; Layout.fillHeight: true
            radius: Theme.radiusSm; color: Theme.input; border.color: Theme.border; clip: true
            Flickable {
                id: sideways
                anchors.fill: parent; anchors.margins: 1
                contentWidth: Math.max(width, root.widths.reduce(function(sum, one) { return sum + one }, 0)); contentHeight: height
                flickableDirection: Flickable.HorizontalFlick; boundsBehavior: Flickable.StopAtBounds
                ScrollBar.horizontal: ScrollBar {}
                Rectangle { id: headRow; width: parent.width; height: root.table.head.length ? 34 : 0; color: Theme.subtle; clip: true; Line { cells: root.table.head.map(function(name) { return language.shown(name, language.current) }); strong: true } }
                ListView {
                    id: body
                    objectName: "tableRows"
                    y: headRow.height; width: sideways.contentWidth; height: parent.height - headRow.height; clip: true
                    model: root.table.rows; boundsBehavior: Flickable.StopAtBounds
                    delegate: Rectangle {
                        required property var modelData
                        required property int index
                        width: ListView.view.width; height: 34; color: index % 2 ? "transparent" : Theme.card
                        Line { cells: modelData }
                    }
                }
            }
            ScrollBar { anchors.right: parent.right; anchors.top: parent.top; anchors.bottom: parent.bottom; anchors.topMargin: headRow.height; orientation: Qt.Vertical; size: body.visibleArea.heightRatio; position: body.visibleArea.yPosition; active: true; visible: size < 1; onPositionChanged: if (pressed) body.contentY = position * body.contentHeight }
        }
        Flow {
            Layout.fillWidth: true; spacing: 8
            PrimaryButton { objectName: "copyTable"; text: qsTr("Copy the table"); onClicked: operationsBridge.copyTable(root.table.path) }
            PrimaryButton { objectName: "openTableFile"; text: operationsBridge.opensWorkbooks ? qsTr("Open in Excel") : qsTr("Open the file"); secondary: true; onClicked: operationsBridge.openTableFile(root.table.path, false) }
            PrimaryButton { text: qsTr("Show in folder"); secondary: true; onClicked: operationsBridge.openTableFile(root.table.path, true) }
        }
    }
}
