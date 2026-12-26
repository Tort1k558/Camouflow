import QtQuick
import QtQuick.Layouts
import theme 1.0

Rectangle {
    id: root
    property string acceptText: qsTr("Save")
    property string cancelText: qsTr("Cancel")
    property bool canAccept: true
    property bool destructive: false
    signal accepted()
    signal rejected()
    implicitHeight: 72
    color: "transparent"  // the dialog behind has the same colour and round corners
    Rectangle { width: parent.width; height: 1; color: Theme.borderSubtle }
    RowLayout {
        anchors.fill: parent; anchors.leftMargin: 22; anchors.rightMargin: 22
        spacing: 12
        Item { Layout.fillWidth: true }
        PrimaryButton { text: language.shown(root.cancelText, language.current); secondary: true; onClicked: root.rejected() }
        PrimaryButton { text: language.shown(root.acceptText, language.current); danger: root.destructive; enabled: root.canAccept; onClicked: root.accepted() }
    }
}
