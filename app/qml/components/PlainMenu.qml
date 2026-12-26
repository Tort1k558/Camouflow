import QtQuick
import QtQuick.Controls
import theme 1.0

// As wide as its longest item, and without gaps where items are hidden.
Menu {
    id: root
    padding: 5
    margins: 8
    background: Rectangle { implicitWidth: 180; radius: Theme.radius; color: Theme.card; border.color: Theme.border }
    onAboutToShow: {
        var widest = 180
        for (var i = 0; i < count; i++) if (itemAt(i)) widest = Math.max(widest, itemAt(i).implicitWidth)
        width = widest + leftPadding + rightPadding
    }
}
