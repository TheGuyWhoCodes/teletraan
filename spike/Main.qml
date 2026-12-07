import QtQuick
import QtQuick.Window

// Deliberately not GNOME-looking: proves we fully own the styling.
Window {
    id: root
    signal hideRequested()

    width: 680
    height: 420
    visible: false
    title: "Teletraan (spike)"
    flags: Qt.FramelessWindowHint
    color: "transparent"

    onVisibleChanged: if (visible) { field.text = ""; list.currentIndex = 0; field.forceActiveFocus() }

    Rectangle {
        anchors.fill: parent
        radius: 18
        color: "#15111f"
        border.color: root.active ? "#ff5c8a" : "#3a3050"
        border.width: 2

        Column {
            anchors.fill: parent
            anchors.margins: 18
            spacing: 12

            Rectangle {
                width: parent.width
                height: 52
                radius: 12
                color: "#221a33"
                TextInput {
                    id: field
                    anchors.fill: parent
                    anchors.leftMargin: 16
                    verticalAlignment: TextInput.AlignVCenter
                    color: "#f4ecff"
                    font.pixelSize: 22
                    selectionColor: "#ff5c8a"
                    onTextChanged: { backend.search(text); list.currentIndex = 0 }
                    Keys.onEscapePressed: root.hideRequested()
                    Keys.onDownPressed: list.incrementCurrentIndex()
                    Keys.onUpPressed: list.decrementCurrentIndex()
                    Keys.onReturnPressed: (e) => {
                        backend.launch(list.currentIndex, (e.modifiers & Qt.ControlModifier) !== 0)
                        root.hideRequested()
                    }
                    Text {
                        visible: !field.text
                        anchors.verticalCenter: parent.verticalCenter
                        text: "Search apps…   (Enter: GIO · Ctrl+Enter: gtk4-launch · Esc: hide)"
                        color: "#7d6f99"
                        font.pixelSize: 16
                    }
                }
            }

            ListView {
                id: list
                width: parent.width
                height: parent.height - 52 - 12 - 12 - statusText.height
                clip: true
                model: backend ? backend.results : []
                highlightMoveDuration: 80
                highlight: Rectangle { radius: 10; color: "#ff5c8a"; opacity: 0.25 }
                delegate: Item {
                    required property var modelData
                    width: ListView.view.width
                    height: 44
                    Column {
                        anchors.verticalCenter: parent.verticalCenter
                        x: 14
                        Text { text: modelData.name; color: "#f4ecff"; font.pixelSize: 16 }
                        Text { text: modelData.desc; color: "#9a8bb8"; font.pixelSize: 11; elide: Text.ElideRight; width: 600 }
                    }
                }
            }

            Text {
                id: statusText
                width: parent.width
                text: (root.active ? "● window has focus" : "○ window does NOT have focus") + "   —   " + (backend ? backend.status : "")
                color: root.active ? "#7dffb0" : "#ffb05c"
                font.pixelSize: 12
                elide: Text.ElideRight
            }
        }
    }
}
