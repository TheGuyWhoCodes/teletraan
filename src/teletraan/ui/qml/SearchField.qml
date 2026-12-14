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

    // The scope chip: "Tasks" when searching only one source (Backspace removes it).
    Rectangle {
        id: chip
        visible: teletraan.scopeTitle !== ""
        anchors.left: separator.right
        anchors.leftMargin: 12
        anchors.verticalCenter: parent.verticalCenter
        width: visible ? chipText.implicitWidth + 20 : 0
        height: 28
        radius: 8
        color: Theme.selection

        Text {
            id: chipText
            anchors.centerIn: parent
            text: teletraan.scopeTitle
            color: Theme.text
            font.pixelSize: Theme.fontTitle
            font.weight: Font.Medium
        }
    }

    TextInput {
        id: input
        anchors.fill: parent
        anchors.leftMargin: (chip.visible ? chip.x + chip.width : separator.x + separator.width) + 12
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
            text: teletraan.scopePlaceholder || "Search apps and files…"
            color: Theme.textFaint
            font: input.font
        }
    }
}
