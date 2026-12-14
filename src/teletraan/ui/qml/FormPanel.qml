import QtQuick
import QtQuick.Layouts
import "."

// The side panel for a command that takes input ("Add Task"): one field per
// parameter. Fields follow what's typed in the search box ("due:fri") until you
// edit them here; then your edit wins.
//
// Keys: Tab / Shift+Tab move between fields (past either end returns to the
// search box), Enter submits from a one-line field, Ctrl+Enter submits from
// anywhere, Esc returns to the search box. Left/Right change a choice.
Rectangle {
    id: panel
    signal submit()
    signal leave()

    radius: Theme.radiusSmall
    color: Theme.surface

    readonly property var fields: teletraan.form

    function inputAt(i) {
        const item = repeater.itemAt(i)
        return item ? item.input : null
    }

    // The first required field that's still empty, else the first field.
    function focusFirst() {
        for (let i = 0; i < repeater.count; i++) {
            const item = repeater.itemAt(i)
            if (item && item.isRequired && item.text === "") { item.input.forceActiveFocus(); return }
        }
        const first = inputAt(0)
        if (first) first.forceActiveFocus()
    }

    function moveFocus(from, step) {
        const next = inputAt(from + step)
        if (next) next.forceActiveFocus()
        else panel.leave()
    }

    // Shared key handling for every field; returns true if it used the key.
    function fieldKey(e, index, multiline) {
        const ctrl = (e.modifiers & Qt.ControlModifier) !== 0
        if (e.key === Qt.Key_Tab) { moveFocus(index, 1); return true }
        if (e.key === Qt.Key_Backtab) { moveFocus(index, -1); return true }
        if (e.key === Qt.Key_Escape) { panel.leave(); return true }
        if ((e.key === Qt.Key_Return || e.key === Qt.Key_Enter) && (ctrl || !multiline)) {
            panel.submit(); return true
        }
        return false
    }

    ColumnLayout {
        anchors.fill: parent
        anchors.margins: 14
        spacing: 12

        Text {
            Layout.fillWidth: true
            text: teletraan.formTitle
            color: Theme.text
            font.pixelSize: Theme.fontTitle + 1
            font.weight: Font.DemiBold
            elide: Text.ElideRight
        }

        Repeater {
            id: repeater
            model: panel.fields

            delegate: ColumnLayout {
                id: fieldItem
                required property int index
                required property string name
                required property string title
                required property string kind
                required property string text
                required property string display
                required property string error
                required property string placeholder
                required property var options
                required property bool isRequired
                property Item input: kind === "multiline" ? multi
                                   : kind === "choice" ? choice : single

                Layout.fillWidth: true
                spacing: 4

                Text {
                    text: fieldItem.title + (fieldItem.isRequired ? "  ·  required" : "")
                    color: Theme.textDim
                    font.pixelSize: Theme.fontLabel
                }

                Rectangle {
                    Layout.fillWidth: true
                    Layout.preferredHeight: fieldItem.kind === "multiline" ? 84 : 34
                    radius: 8
                    color: fieldItem.input.activeFocus ? Theme.selection : Theme.hover
                    border.width: fieldItem.error ? 1 : 0
                    border.color: Theme.error

                    // One-line text and dates.
                    TextInput {
                        id: single
                        visible: fieldItem.kind === "text" || fieldItem.kind === "date"
                        anchors.fill: parent
                        anchors.leftMargin: 10
                        anchors.rightMargin: 10
                        verticalAlignment: TextInput.AlignVCenter
                        clip: true
                        text: fieldItem.text
                        color: Theme.text
                        selectionColor: Theme.accent
                        font.pixelSize: Theme.fontTitle
                        onTextEdited: teletraan.setField(fieldItem.name, text)
                        Keys.onPressed: (e) => { e.accepted = panel.fieldKey(e, fieldItem.index, false) }

                        Text {
                            visible: !single.text
                            anchors.verticalCenter: parent.verticalCenter
                            text: fieldItem.placeholder
                            color: Theme.textFaint
                            font: single.font
                        }
                    }

                    // Notes.
                    Flickable {
                        visible: fieldItem.kind === "multiline"
                        anchors.fill: parent
                        anchors.margins: 8
                        clip: true
                        contentHeight: multi.implicitHeight
                        TextEdit {
                            id: multi
                            width: parent.width
                            wrapMode: TextEdit.Wrap
                            text: fieldItem.text
                            color: Theme.text
                            selectionColor: Theme.accent
                            font.pixelSize: Theme.fontSubtitle + 1
                            onTextChanged: if (activeFocus) teletraan.setField(fieldItem.name, text)
                            Keys.onPressed: (e) => { e.accepted = panel.fieldKey(e, fieldItem.index, true) }
                        }
                    }

                    // A choice: Left/Right (or click) cycles through the options.
                    Item {
                        id: choice
                        visible: fieldItem.kind === "choice"
                        anchors.fill: parent
                        activeFocusOnTab: false

                        function cycle(step) {
                            const opts = fieldItem.options
                            if (!opts.length) return
                            const at = Math.max(0, opts.indexOf(fieldItem.text))
                            teletraan.setField(fieldItem.name, opts[(at + step + opts.length) % opts.length])
                        }

                        Keys.onPressed: (e) => {
                            if (e.key === Qt.Key_Left) { choice.cycle(-1); e.accepted = true }
                            else if (e.key === Qt.Key_Right || e.key === Qt.Key_Space) { choice.cycle(1); e.accepted = true }
                            else e.accepted = panel.fieldKey(e, fieldItem.index, false)
                        }
                        TapHandler { onTapped: { choice.forceActiveFocus(); choice.cycle(1) } }

                        Text {
                            anchors.left: parent.left
                            anchors.leftMargin: 10
                            anchors.right: arrows.left
                            anchors.verticalCenter: parent.verticalCenter
                            text: fieldItem.text || (fieldItem.options.length ? "" : "Loading…")
                            color: Theme.text
                            font.pixelSize: Theme.fontTitle
                            elide: Text.ElideRight
                        }
                        Text {
                            id: arrows
                            anchors.right: parent.right
                            anchors.rightMargin: 10
                            anchors.verticalCenter: parent.verticalCenter
                            visible: fieldItem.options.length > 1
                            text: "‹  ›"
                            color: Theme.textFaint
                            font.pixelSize: Theme.fontTitle
                        }
                    }
                }

                // Under the field: the error, or how a date was understood.
                Text {
                    Layout.fillWidth: true
                    visible: text !== ""
                    text: fieldItem.error ? fieldItem.error
                        : fieldItem.kind === "date" && fieldItem.display ? "→ " + fieldItem.display
                        : ""
                    color: fieldItem.error ? Theme.error : Theme.textDim
                    font.pixelSize: Theme.fontLabel
                    wrapMode: Text.Wrap
                }
            }
        }

        Item { Layout.fillHeight: true }
    }
}
