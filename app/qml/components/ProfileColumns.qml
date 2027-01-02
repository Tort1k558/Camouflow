import QtQuick

// One source of column widths for the profile table header and its rows.
QtObject {
    property real available: 1100
    readonly property int check: 30
    // A notebook with a scale of 125% leaves the table about 760 points: the button Open was pressed flat there.
    readonly property bool tight: available < 800
    readonly property int browser: tight ? 92 : 116
    readonly property int proxy: available >= 1000 ? 190 : tight ? 130 : 150
    readonly property int health: available >= 1000 ? 150 : 0
    readonly property int status: tight ? 106 : 122
    readonly property int actions: 172
    readonly property int spacing: 14
}
