import QtQuick
import "."

Item {
    property string title
    property int count: 0
    height: 22

    Text {
        anchors.left: parent.left
        anchors.leftMargin: 6
        anchors.verticalCenter: parent.verticalCenter
        text: parent.title + (parent.count > 0 ? "  ·  " + parent.count : "")
        color: Theme.textFaint
        font.pixelSize: Theme.fontLabel
        font.weight: Font.Medium
    }
}
