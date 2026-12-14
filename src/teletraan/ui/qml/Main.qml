import QtQuick
import QtQuick.Layouts
import QtQuick.Window
import "."

// Layout: query box, LOCAL results as a list, CLOUD results as a grid, footer.
// Keyboard focus never leaves the query box; arrows move a single selection
// that can be in either section.
Window {
    id: root
    signal hideRequested()

    width: Theme.windowWidth
    height: Theme.windowHeight
    visible: false
    title: "Teletraan"
    flags: Qt.FramelessWindowHint
    color: "transparent"

    readonly property var localModel: teletraan.localResults
    readonly property var cloudModel: teletraan.cloudResults
    property string selSection: "local"
    property int selIndex: 0

    // ------------------------------------------------------------------ selection

    function select(section, index) {
        selSection = section
        selIndex = index
        if (section === "local") localList.positionViewAtIndex(index, ListView.Contain)
        else cloudGrid.positionViewAtIndex(index, GridView.Contain)
        teletraan.selectionChanged(section, index)   // shows the side panel for commands
    }

    function moveVertical(step) {
        if (selSection === "local") {
            const next = selIndex + step
            if (next >= localModel.count) {
                if (cloudModel.count > 0) select("cloud", 0)
            } else if (next >= 0) {
                select("local", next)
            }
        } else {
            const next = selIndex + step * cloudGrid.columns
            if (next < 0) {
                if (localModel.count > 0) select("local", localModel.count - 1)
            } else if (next < cloudModel.count) {
                select("cloud", next)
            }
        }
    }

    function moveHorizontal(step) {
        const next = selIndex + step
        if (next >= 0 && next < cloudModel.count) select("cloud", next)
    }

    function activate(which) {
        const model = selSection === "local" ? localModel : cloudModel
        if (selIndex >= 0 && selIndex < model.count)
            teletraan.activate(selSection, selIndex, which)
    }

    function handleKey(e) {
        const ctrl = (e.modifiers & Qt.ControlModifier) !== 0
        const shift = (e.modifiers & Qt.ShiftModifier) !== 0
        if (e.key === Qt.Key_Down || (ctrl && e.key === Qt.Key_N)) moveVertical(1)
        else if (e.key === Qt.Key_Up || (ctrl && e.key === Qt.Key_P)) moveVertical(-1)
        else if (e.key === Qt.Key_Left && selSection === "cloud") moveHorizontal(-1)
        else if (e.key === Qt.Key_Right && selSection === "cloud") moveHorizontal(1)
        else if (e.key === Qt.Key_Return || e.key === Qt.Key_Enter) activate(ctrl ? "secondary" : "primary")
        else if (ctrl && shift && e.key === Qt.Key_C) activate("copy")
        else if (e.key === Qt.Key_Tab) {
            // Into the side panel if there is one, else search only the selected result's source.
            if (teletraan.formVisible) formPanel.focusFirst()
            else teletraan.enterScope(selSection, selIndex)
        }
        else if (e.key === Qt.Key_Backspace && field.text.length === 0 && teletraan.scopeTitle !== "")
            teletraan.clearScope()
        else if (e.key === Qt.Key_Escape) {
            if (field.text.length) field.text = ""
            else if (teletraan.scopeTitle !== "") teletraan.clearScope()
            else root.hideRequested()
        }
        else return
        e.accepted = true
    }

    Connections {
        target: teletraan
        function onShown() {
            field.text = ""
            root.select("local", 0)
            field.focusInput()
        }
        function onQueryReplaced(text) {
            field.text = text
            field.focusInput()
        }
        function onFocusForm() { formPanel.focusFirst() }
    }
    Connections {
        target: root.localModel
        function onModelReset() { root.select("local", 0) }
    }

    // ------------------------------------------------------------------ layout

    Rectangle {
        anchors.fill: parent
        radius: Theme.radius
        gradient: Gradient {
            GradientStop { position: 0.0; color: Theme.glassTop }
            GradientStop { position: 1.0; color: Theme.glassBottom }
        }

        ColumnLayout {
            anchors.fill: parent
            anchors.margins: Theme.padding
            spacing: 10

            SearchField {
                id: field
                Layout.fillWidth: true
                onTextChanged: teletraan.search(text)
                onKeyPressed: (e) => root.handleKey(e)
            }

            Rectangle {   // hairline under the query
                Layout.fillWidth: true
                Layout.leftMargin: -Theme.padding
                Layout.rightMargin: -Theme.padding
                height: 1
                color: Theme.selection
            }

            // Results on the left; the side panel for a command's details on the right.
            RowLayout {
                Layout.fillWidth: true
                Layout.fillHeight: true
                spacing: 12

                ColumnLayout {
                    Layout.fillWidth: true
                    Layout.fillHeight: true
                    spacing: 10

                    SectionHeader {
                        Layout.fillWidth: true
                        title: teletraan.scopeTitle || "Local"
                        count: root.localModel.count
                    }

                    ListView {
                        id: localList
                        Layout.fillWidth: true
                        Layout.fillHeight: true
                        clip: true
                        boundsBehavior: Flickable.StopAtBounds
                        model: root.localModel
                        delegate: ResultRow {
                            width: localList.width
                            selected: root.selSection === "local" && index === root.selIndex
                            onClicked: { root.select("local", index); root.activate("primary") }
                        }

                        Text {
                            anchors.centerIn: parent
                            visible: root.localModel.count === 0
                            text: teletraan.searching ? "Searching " + teletraan.scopeTitle + "…"
                                : teletraan.scopeTitle !== "" ? (field.text ? "No results" : "Type to search " + teletraan.scopeTitle)
                                : field.text ? "No local results" : "Type to search apps and files"
                            color: Theme.textFaint
                            font.pixelSize: 14
                        }
                    }

                    SectionHeader {
                        Layout.fillWidth: true
                        visible: teletraan.scopeTitle === ""   // a scope shows one source, in the list
                        title: "Cloud"
                        count: root.cloudModel.count
                    }

                    GridView {
                        id: cloudGrid
                        readonly property int columns: Math.max(1, Math.floor(width / cellWidth))
                        visible: teletraan.scopeTitle === ""
                        Layout.fillWidth: true
                        Layout.preferredHeight: Theme.cardHeight
                        clip: true
                        boundsBehavior: Flickable.StopAtBounds
                        cellWidth: Theme.cardWidth
                        cellHeight: Theme.cardHeight
                        model: root.cloudModel
                        // Cards from the previous query stay until the new answer arrives: dim them meanwhile.
                        opacity: teletraan.searching && root.cloudModel.count > 0 ? 0.45 : 1.0
                        Behavior on opacity { NumberAnimation { duration: 120 } }
                        delegate: CloudCard {
                            width: cloudGrid.cellWidth
                            height: cloudGrid.cellHeight
                            selected: root.selSection === "cloud" && index === root.selIndex
                            onClicked: { root.select("cloud", index); root.activate("primary") }
                        }

                        Text {
                            anchors.centerIn: parent
                            visible: root.cloudModel.count === 0
                            text: teletraan.searching ? "Searching Gmail…"
                                : field.text.trim().length >= 3 ? "No cloud results"
                                : "Gmail results appear after 3 letters"
                            color: Theme.textFaint
                            font.pixelSize: 13
                        }
                    }
                }

                FormPanel {
                    id: formPanel
                    visible: teletraan.formVisible
                    Layout.preferredWidth: Theme.formWidth
                    Layout.fillHeight: true
                    onSubmit: teletraan.submitForm()
                    onLeave: field.focusInput()
                }
            }

            // Footer: index status on the left, actions for the selection on the right.
            RowLayout {
                Layout.fillWidth: true
                Text {
                    Layout.fillWidth: true
                    text: teletraan.status
                    color: Theme.textFaint
                    font.pixelSize: Theme.fontLabel
                    elide: Text.ElideRight
                }
                Text {
                    // Mention the counts so this re-evaluates when results change.
                    text: (root.localModel.count, root.cloudModel.count,
                           teletraan.actionHint(root.selSection, root.selIndex))
                    color: Theme.textDim
                    font.pixelSize: Theme.fontLabel
                }
            }
        }

        // Feedback from the last command ("Copied 34 lines of JSON").
        Rectangle {
            id: toast
            visible: teletraan.toast !== ""
            anchors.horizontalCenter: parent.horizontalCenter
            anchors.bottom: parent.bottom
            anchors.bottomMargin: 44
            width: Math.min(toastText.implicitWidth + 32, parent.width - 2 * Theme.padding)
            height: toastText.implicitHeight + 18
            radius: Theme.radiusSmall
            color: "#f02a2a2e"

            Text {
                id: toastText
                anchors.centerIn: parent
                width: parent.width - 32
                horizontalAlignment: Text.AlignHCenter
                wrapMode: Text.Wrap
                text: (teletraan.toastIsError ? "✕  " : "✓  ") + teletraan.toast
                color: teletraan.toastIsError ? Theme.error : Theme.ok
                font.pixelSize: Theme.fontTitle - 1
            }
        }
    }
}
