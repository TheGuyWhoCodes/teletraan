import QtQuick
import "."

// One cloud result (Drive file, email, task, event) in the grid.
Item {
    id: card
    required property int index
    required property string title
    required property string subtitle
    required property string iconSource
    required property string kind
    property bool selected: false
    signal clicked()

    Rectangle {
        anchors.fill: parent
        anchors.margins: 4
        radius: Theme.radiusSmall
        color: card.selected ? Theme.selection : hover.hovered ? Theme.hover : Theme.surface
        border.color: card.selected ? Theme.accent : "transparent"

        Column {
            anchors.fill: parent
            anchors.margins: 10
            spacing: 4

            Row {
                spacing: 6
                Image {
                    width: 16; height: 16
                    sourceSize: Qt.size(32, 32)
                    source: card.iconSource
                }
                Text {
                    text: card.kind
                    color: Theme.textFaint
                    font.pixelSize: Theme.fontLabel
                }
            }
            Text {
                width: parent.width
                text: card.title
                color: Theme.text
                font.pixelSize: Theme.fontTitle - 1
                wrapMode: Text.Wrap
                maximumLineCount: 2
                elide: Text.ElideRight
            }
            Text {
                width: parent.width
                text: card.subtitle
                color: Theme.textDim
                font.pixelSize: Theme.fontSubtitle
                elide: Text.ElideRight
            }
        }
    }

    HoverHandler { id: hover }
    TapHandler { onTapped: card.clicked() }
}
