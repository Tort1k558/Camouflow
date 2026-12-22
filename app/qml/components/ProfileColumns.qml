import QtQuick

// One source of column widths for the profile table header and its rows.
QtObject {
    property real available: 1100
    readonly property int check: 30
    readonly property int browser: 116
    readonly property int proxy: available >= 1000 ? 190 : 150
    readonly property int health: available >= 1000 ? 150 : 0
    readonly property int status: 122
    readonly property int actions: 172
    readonly property int spacing: 14
}
