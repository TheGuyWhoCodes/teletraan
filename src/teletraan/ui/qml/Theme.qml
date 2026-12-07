pragma Singleton
import QtQuick

// Every color, size and font in Teletraan. Restyle the whole app from here;
// none of it follows the GNOME theme.
QtObject {
    // Window
    readonly property int windowWidth: 760
    readonly property int windowHeight: 560
    readonly property int radius: 18
    readonly property int padding: 16

    // Palette
    readonly property color background: "#15111f"
    readonly property color surface: "#221a33"
    readonly property color border: "#3a3050"
    readonly property color borderFocused: "#ff5c8a"
    readonly property color accent: "#ff5c8a"
    readonly property color selection: "#40ff5c8a"   // accent at 25%
    readonly property color hover: "#1aff5c8a"       // accent at 10%
    readonly property color text: "#f4ecff"
    readonly property color textDim: "#9a8bb8"
    readonly property color textFaint: "#6c5f86"
    readonly property color ok: "#7dffb0"
    readonly property color error: "#ff7b7b"

    // Type
    readonly property string fontFamily: ""         // "" = system default
    readonly property int fontQuery: 22
    readonly property int fontTitle: 15
    readonly property int fontSubtitle: 11
    readonly property int fontLabel: 11

    // Results
    readonly property int queryHeight: 52
    readonly property int rowHeight: 46
    readonly property int iconSize: 28
    readonly property int radiusSmall: 10
    readonly property int cardWidth: 172
    readonly property int cardHeight: 104
}
