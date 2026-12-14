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

    // Palette: dark frosted glass. GNOME can't blur what's behind a window,
    // so the "frost" is a translucent grey with a soft top-down sheen.
    readonly property color glassTop: "#d92a2a2e"      // 85% opaque
    readonly property color glassBottom: "#e01c1c1f"   // 88% opaque
    readonly property color surface: "#0fffffff"       // white at 6%
    readonly property color accent: "#ff5c8a"
    readonly property color selection: "#1fffffff"     // white at 12%
    readonly property color hover: "#0affffff"         // white at 4%
    readonly property color text: "#f2f2f3"
    readonly property color textDim: "#a1a1a6"
    readonly property color textFaint: "#6e6e74"
    readonly property color ok: "#7ddca0"
    readonly property color error: "#ff7b7b"

    // Type: Inter is bundled in ui/fonts and is the app-wide default
    readonly property string fontFamily: "Inter"
    readonly property int fontQuery: 21
    readonly property int fontTitle: 14
    readonly property int fontSubtitle: 12
    readonly property int fontLabel: 12

    // Results
    readonly property int queryHeight: 52
    readonly property int logoSize: 25
    readonly property int rowHeight: 46
    readonly property int iconSize: 28
    readonly property int radiusSmall: 10
    readonly property int cardWidth: 172
    readonly property int cardHeight: 104
    readonly property int formWidth: 280
}
