import QtQuick
import "."

// The query box. Key presses are forwarded so Main can handle navigation.
Rectangle {
    id: box
    property alias text: input.text
    signal keyPressed(var event)

    function focusInput() { input.forceActiveFocus() }

    height: Theme.queryHeight
    radius: Theme.radiusSmall + 2
    color: "transparent"

    // Logo, drawn in the text color so it follows the theme.
    Image {
        id: logo
        anchors.left: parent.left
        anchors.leftMargin: 16
        anchors.verticalCenter: parent.verticalCenter
        height: Theme.logoSize
        width: Math.round(height * 166 / 132)   // the logo's aspect ratio
        sourceSize: Qt.size(width * 2, height * 2)
        source: "image://tinted/logo/" + encodeURIComponent(String(Theme.text))
        smooth: true
    }

    Rectangle {
        id: separator
        anchors.left: logo.right
        anchors.leftMargin: 14
        anchors.verticalCenter: parent.verticalCenter
        width: 1
        height: Theme.logoSize + 4
        color: Theme.textFaint
    }

    TextInput {
        id: input
        anchors.fill: parent
        anchors.leftMargin: separator.x + separator.width + 14
        anchors.rightMargin: 16
        verticalAlignment: TextInput.AlignVCenter
        color: Theme.text
        selectionColor: Theme.accent
        font.pixelSize: Theme.fontQuery
        font.family: Theme.fontFamily
        clip: true
        Keys.onPressed: (event) => box.keyPressed(event)

        Text {
            visible: !input.text
            anchors.verticalCenter: parent.verticalCenter
            text: "Search apps and files…"
            color: Theme.textFaint
            font: input.font
        }
    }
}
