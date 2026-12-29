import QtQuick
import QtQuick.Layouts
import theme 1.0

// Stands where a profile is chosen while there is none: an empty list and a grey button did not say why.
RowLayout {
    id: root
    property int count: 0
    visible: count === 0 && !profilesBridge.loading
    spacing: 10
    Text { Layout.fillWidth: true; text: qsTr("There are no profiles yet"); color: Theme.warning; font.pixelSize: 13; wrapMode: Text.WordWrap }
    PrimaryButton {
        objectName: "noProfilesCreate"
        visible: profilesBridge.canManage; secondary: true; icon: "plus"; text: qsTr("Create a profile"); enabled: !profilesBridge.busy
        onClicked: profilesBridge.createProfile("")  // stays here: what the person was doing is on this page
    }
}
