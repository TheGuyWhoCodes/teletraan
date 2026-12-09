import QtQuick
import "."

// One local result: icon, title, subtitle, kind label.
Item {
    id: row
    required property int index
    required property string title
    required property string subtitle
    required property string iconSource
    required property string kind
    property bool selected: false
    signal clicked()

    height: Theme.rowHeight

    Rectangle {
        anchors.fill: parent
        radius: Theme.radiusSmall
        color: row.selected ? Theme.selection : hover.hovered ? Theme.hover : "transparent"
    }

    Image {
        id: icon
        x: 12
        anchors.verticalCenter: parent.verticalCenter
        width: Theme.iconSize
        height: Theme.iconSize
        sourceSize: Qt.size(Theme.iconSize * 2, Theme.iconSize * 2)
        source: row.iconSource
        smooth: true
        mipmap: true
    }

    Column {
        anchors.left: icon.right
        anchors.leftMargin: 12
        anchors.right: kindLabel.left
        anchors.rightMargin: 12
        anchors.verticalCenter: parent.verticalCenter
        spacing: 1

        Text {
            width: parent.width
            text: row.title
            color: Theme.text
            font.weight: Font.Medium
            font.pixelSize: Theme.fontTitle
            font.family: Theme.fontFamily
            elide: Text.ElideRight
        }
        Text {
            width: parent.width
            visible: text !== ""
            text: row.subtitle
            color: Theme.textDim
            font.pixelSize: Theme.fontSubtitle
            font.family: Theme.fontFamily
            elide: Text.ElideMiddle
        }
    }

    Text {
        id: kindLabel
        anchors.right: parent.right
        anchors.rightMargin: 14
        anchors.verticalCenter: parent.verticalCenter
        text: row.kind
        color: Theme.textFaint
        font.pixelSize: Theme.fontLabel
    }

    HoverHandler { id: hover }
    TapHandler { onTapped: row.clicked() }
}
