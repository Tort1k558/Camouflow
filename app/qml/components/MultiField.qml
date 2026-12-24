import QtQuick
import QtQuick.Controls
import theme 1.0

Column {
    id: mf
    property string label: qsTr("Label")
    property alias text: input.text
    property string placeholder: ""
    property int fieldHeight: 92
    signal editingFinished()
    spacing: 8
    Text { text: mf.label; textFormat: Text.PlainText; color: Theme.dim; font.pixelSize: 11; font.weight: Font.DemiBold }
    Item { width: parent.width; height: mf.fieldHeight
        ScrollView { anchors.fill: parent; anchors.bottomMargin: 8; clip: true
            TextArea {
                id: input
                Accessible.name: mf.label
                Keys.onTabPressed: function(event) {
                    var backwards = (event.modifiers & Qt.ShiftModifier) !== 0
                    input.nextItemInFocusChain(!backwards).forceActiveFocus(backwards ? Qt.BacktabFocusReason : Qt.TabFocusReason)
                    event.accepted = true
                }
                Keys.onBacktabPressed: function(event) {
                    input.nextItemInFocusChain(false).forceActiveFocus(Qt.BacktabFocusReason)
                    event.accepted = true
                }
                color: Theme.text
                placeholderText: mf.placeholder
                placeholderTextColor: Theme.dim
                background: Item {}
                wrapMode: TextArea.Wrap
                font.pixelSize: 13
                onActiveFocusChanged: if (!activeFocus) mf.editingFinished()
            }
        }
        Rectangle { anchors.left: parent.left; anchors.right: parent.right; anchors.bottom: parent.bottom; height: 1; color: input.activeFocus ? Theme.primary : Theme.border }
    }
}
