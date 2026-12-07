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
    color: Theme.surface

    TextInput {
        id: input
        anchors.fill: parent
        anchors.leftMargin: 16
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
