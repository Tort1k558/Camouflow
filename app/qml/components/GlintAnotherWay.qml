import QtQuick
import QtQuick.Controls
import QtQuick.Dialogs
import QtQuick.Layouts
import theme 1.0

// GitHub does not give Glint in this network: the file can come another way.
ColumnLayout {
    spacing: 8
    Text {
        Layout.fillWidth: true; wrapMode: Text.WordWrap; font.pixelSize: 13; color: Theme.muted
        text: qsTr("This network does not give the file. Download it in your own browser, with a VPN or on another computer, and choose it here. The program checks that it is the right one.")
    }
    RowLayout {
        spacing: 10; Layout.topMargin: 4
        PrimaryButton { objectName: "glintOpenDownload"; secondary: true; text: qsTr("Download in my browser"); onClicked: glintBridge.openDownload() }
        PrimaryButton { objectName: "glintFromFile"; secondary: true; icon: "folder"; text: qsTr("Choose the file"); onClicked: chosen.open() }
    }
    FileDialog {
        id: chosen
        title: qsTr("Choose the downloaded Glint file")
        fileMode: FileDialog.OpenFile
        nameFilters: [qsTr("Glint file") + " (*.gz *.tgz *.tar)", qsTr("All files") + " (*)"]
        onAccepted: glintBridge.installFrom(selectedFile.toString())
    }
}
