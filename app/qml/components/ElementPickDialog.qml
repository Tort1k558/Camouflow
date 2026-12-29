import QtQuick
import QtQuick.Controls
import theme 1.0

// In a scenario the page of a step often comes only after a sign-in or clicks, so the person chooses where to look for the element.
WorkspaceDialog {
    id: root
    objectName: "elementPickDialog"
    property string field: ""
    property string last: ""
    readonly property var pickWords: ({hint: qsTr("Click the element you need. Esc: cancel. To use the page as usual, hold Ctrl."),
                                       frame: qsTr("This part of the page is a separate document and cannot be chosen here. Record the task instead."),
                                       none: qsTr("This element cannot be found again. Click something next to it.")})
    readonly property bool here: profile.count > 0 && pickerBridge.isOpen(profile.currentText) && address.text.trim() === ""
    function ask(name, url) {
        field = name
        var open = pickerBridge.openProfile()
        profile.currentIndex = Math.max(0, profile.find(open || last))
        address.text = open ? "" : url
        address.placeholder = url || "https://example.com"
        root.open()
    }
    anchors.centerIn: Overlay.overlay
    width: Math.min(500, Overlay.overlay.width - 48)
    padding: 24
    closePolicy: Popup.CloseOnEscape
    contentItem: Column {
        spacing: 14
        Text { width: parent.width; text: qsTr("Show on the page"); color: Theme.text; font.pixelSize: 22; font.weight: Font.Medium }
        Text { width: parent.width; wrapMode: Text.WordWrap; color: Theme.muted; font.pixelSize: 13; text: qsTr("The browser of the profile opens. Click the element there, and the program finds out how to find it again. The site does not get the click.") }
        Column {
            width: parent.width; spacing: 7; visible: profile.count > 0
            Text { text: qsTr("Profile"); color: Theme.dim; font.pixelSize: 11; font.bold: true }
            PlainComboBox { id: profile; objectName: "pickProfile"; plain: true; takeOnly: true; width: parent.width; model: profilesBridge.selectionModel; textRole: "name" }
        }
        NoProfilesHint { width: parent.width; count: profile.count }
        FormField { id: address; objectName: "pickAddress"; width: parent.width; label: qsTr("Page address") }
        Text { width: parent.width; wrapMode: Text.WordWrap; color: Theme.muted; font.pixelSize: 12; text: root.here ? qsTr("The profile is open: choose on the page that it shows now.") : qsTr("If the element comes only after a sign-in, hold Ctrl in the browser and go to it.") }
    }
    footer: DialogActions {
        acceptText: qsTr("Choose"); cancelText: qsTr("Cancel")
        canAccept: profile.count > 0 && (root.here || address.text.trim() !== "")
        onRejected: root.reject()
        onAccepted: root.accept()
    }
    onAccepted: { last = profile.currentText; pickerBridge.start(field, profile.currentText, address.text, pickWords) }
}
