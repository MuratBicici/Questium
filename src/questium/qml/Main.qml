import QtQuick
import Ium

// Questium: one box for apps, files, windows, settings, sums, the clipboard and emoji.
Item {
    id: root
    readonly property var t: i18n.t
    readonly property var c: theme.colors
    readonly property var everyMode: ["all", "apps", "files", "windows", "clipboard", "emoji"]
    readonly property var modes: everyMode.filter(m => m === "files" ? settings.values.files : m === "clipboard" ? settings.values.clips : true)
    readonly property string iconFont: ["Segoe Fluent Icons", "Segoe MDL2 Assets"].find(f => Qt.fontFamilies().indexOf(f) >= 0) || "Segoe MDL2 Assets"
    property string panel: ""                 // "" or "settings"
    property string typed: ""                 // text another module handed over (Domium): it is in the box when the window opens
    property bool active: false
    property real shown: 0
    property int mode: 0
    property int picked: 0                    // the frequent item that is chosen
    property string chosen: ""                // the result the user moved to; it stays chosen when more results come
    property var pointer: null
    readonly property bool empty: mode === 0 && input.text.trim() === ""
    readonly property int kindNow: everyMode.indexOf(modes[mode])  // its place among all of them, for its name and its hint
    readonly property bool grid: modes[mode] === "emoji"
    onModesChanged: if (mode) { mode = 0; ask() }  // files or the clipboard were switched off or on

    function faded(hex, a) { const q = Qt.color(hex); return Qt.rgba(q.r, q.g, q.b, a) }
    function fill(text, name, value) { return text.replace("{" + name + "}", value) }

    // --- called by the window ---
    function prepare() {
        closing.stop(); shown = 0; panel = ""; mode = 0; input.text = ""; picked = 0; chosen = ""; pointer = null
        active = true; input.forceActiveFocus(); opening.restart()
        if (typed) take()
    }
    function take() { panel = ""; input.text = typed; typed = ""; input.cursorPosition = input.text.length; input.forceActiveFocus() }
    function dismiss() { if (!active) return; active = false; opening.stop(); closing.restart() }
    function focusLost() { if (active && shown > 0.9) dismiss() }

    function ask() { list.currentIndex = 0; emoji.currentIndex = 0; chosen = ""; search.ask(input.text, modes[mode]) }
    function pickMode(m) { mode = (m + modes.length) % modes.length; input.forceActiveFocus(); ask() }
    function runChosen(second) {
        if (empty) { const f = search.frequent[picked]; if (f) search.run(f.key, second); return }
        if (search.waitForFirst()) return
        const view = grid ? emoji : list
        if (view.currentItem) search.run(view.currentItem.key, second)
    }
    // A list appearing under a still pointer must not move the choice: only a pointer that really moved chooses
    function moved(area, e) {
        const p = area.mapToItem(null, e.x, e.y), old = pointer
        pointer = p
        return old !== null && Math.abs(p.x - old.x) + Math.abs(p.y - old.y) > 1
    }
    function go(dx, dy) {
        if (empty) { const n = search.frequent.length, to = picked + dx + dy * 4; if (to >= 0 && to < n) picked = to; return }
        const view = grid ? emoji : list
        const to = view.currentIndex + (grid ? dx + dy * 10 : dy)
        if (view.count) view.currentIndex = grid ? Math.max(0, Math.min(view.count - 1, to)) : (to + view.count) % view.count
        if (view.currentItem) chosen = view.currentItem.key
    }

    NumberAnimation { id: opening; target: root; property: "shown"; to: 1; duration: 380; easing.type: Easing.OutQuint }
    SequentialAnimation {
        id: closing
        NumberAnimation { target: root; property: "shown"; to: 0; duration: 170; easing.type: Easing.InCubic }
        ScriptAction { script: questium.closed() }
    }
    Connections {
        target: search
        // Files come late: a row the user chose stays chosen; otherwise the first one is
        function onListed() {
            const view = root.grid ? emoji : list
            view.forceLayout()
            view.currentIndex = view.count ? Math.max(0, search.place(root.chosen)) : -1
            if (!root.chosen) view.positionViewAtBeginning()
        }
    }

    // Glyphs of Windows' own icon font, by name
    readonly property var glyphs: ({
        app: "", file: "", folder: "", window: "", settings: "", module: "", calc: "", convert: "",
        globe: "", clipboard: "", timer: "", moon: "", lock: "", restart: "", power: "", trash: "",
        wifi: "", bluetooth: "", display: "", sound: "", bell: "", disk: "", apps: "", star: "",
        rocket: "", update: "", brush: "", palette: "", taskbar: "", mouse: "", touchpad: "",
        keyboard: "", clock: "", shield: "", link: "", network: "", printer: "", camera: "", key: "",
        brightness: "\uE706", mute: "", play: "", pause: "", next: "", previous: "",
        game: "", info: "", access: "", code: "", sliders: "", chip: "", chart: "", scissors: ""
    })
    component Glyph: Text {
        property string name: ""
        text: root.glyphs[name] || root.glyphs.app
        color: root.c.accent
        font { family: root.iconFont; pixelSize: 18 }
        horizontalAlignment: Text.AlignHCenter; verticalAlignment: Text.AlignVCenter
    }
    // An app's or a file's picture; its glyph stands in until the picture is there
    component Picture: Item {
        id: picture
        property string source: ""
        property string glyph: ""
        property string emoji: ""
        property real size: 32
        width: size; height: size
        Glyph { anchors.centerIn: parent; visible: picture.emoji === "" && !image.painted; name: picture.glyph; font.pixelSize: picture.size * 0.56 }
        // an emoji is drawn by Questium as a picture on a worker thread (search.py, render_emoji): drawn here it would hold the window up
        Crisp {
            id: image; anchors.centerIn: parent; size: picture.size; source: picture.source; fillMode: Image.PreserveAspectFit; asynchronous: true
            opacity: painted ? 1 : 0
            Behavior on opacity { NumberAnimation { duration: 140 } }
        }
    }

    MouseArea { anchors.fill: parent; onClicked: root.dismiss() }
    Rectangle {
        id: card
        objectName: "card"
        x: 10; y: 10 - (1 - root.shown) * 26
        width: parent.width - 20
        height: root.panel ? Math.min(root.height - 20, settingsPage.wanted + 36) : 72 + modeRow.height + results.height
        radius: 28; border { width: 1; color: root.c.border }
        opacity: Math.min(1, root.shown * 1.4); scale: 0.95 + 0.05 * root.shown; transformOrigin: Item.Top
        clip: true
        gradient: Gradient {
            GradientStop { position: 0; color: Qt.tint(root.c.base, root.faded(root.c.accent, theme.light ? 0.035 : 0.10)) }
            GradientStop { position: 1; color: root.c.base }
        }
        Behavior on height { enabled: root.panel !== ""; NumberAnimation { duration: 200; easing.type: Easing.OutCubic } }
        MouseArea { anchors.fill: parent; onClicked: root.panel ? root.forceActiveFocus() : input.forceActiveFocus() }

        Item {
            anchors.fill: parent
            opacity: root.panel ? 0 : 1; visible: opacity > 0
            Behavior on opacity { NumberAnimation { duration: 140 } }

            // ---------- the box ----------
            Glyph {
                id: lens
                x: 22; width: 30; height: 72; text: ""; font.pixelSize: 22
                opacity: search.busy ? 0.45 : 1
                Behavior on opacity { NumberAnimation { duration: 180 } }
            }
            Text {
                anchors { right: parent.right; rightMargin: 20; verticalCenter: input.verticalCenter }
                objectName: "settingsButton"
                text: ""; color: gear.containsMouse ? root.c.text : root.faded(root.c.muted, 0.7)
                font { family: root.iconFont; pixelSize: 16 }
                MouseArea { id: gear; anchors { fill: parent; margins: -8 } hoverEnabled: true; cursorShape: Qt.PointingHandCursor; onClicked: { root.panel = "settings"; root.forceActiveFocus() } }
            }
            TextInput {
                id: input
                objectName: "input"
                anchors { left: lens.right; leftMargin: 12; right: parent.right; rightMargin: 48 }
                height: 72; verticalAlignment: TextInput.AlignVCenter; clip: true
                color: root.c.text; selectionColor: root.c.accent; selectedTextColor: root.c.base; selectByMouse: true; maximumLength: 200
                font { family: "Segoe UI Variable"; pixelSize: 24; weight: Font.DemiBold }
                onTextChanged: if (root.active) root.ask()
                cursorDelegate: Rectangle {
                    width: 3; radius: 2; color: root.c.accent; visible: input.activeFocus
                    SequentialAnimation on opacity {
                        running: input.activeFocus && root.active; loops: Animation.Infinite
                        PauseAnimation { duration: 450 } NumberAnimation { to: 0.15; duration: 220 } NumberAnimation { to: 1; duration: 220 }
                    }
                }
                Label {
                    x: 4; anchors.verticalCenter: parent.verticalCenter; visible: !input.text  // beside the cursor, not under it
                    text: root.t.hints[root.kindNow] || ""; font { pixelSize: 24; weight: Font.Normal } color: root.faded(root.c.muted, 0.65)
                }
                Keys.onPressed: e => {
                    e.accepted = true
                    const ctrl = e.modifiers & Qt.ControlModifier
                    if (e.key === Qt.Key_Escape) { if (root.panel) { root.panel = ""; input.forceActiveFocus() } else if (input.text) input.text = ""; else if (root.mode) root.pickMode(0); else root.dismiss() }
                    else if (e.key === Qt.Key_Return || e.key === Qt.Key_Enter) root.runChosen(!!ctrl)
                    else if (e.key === Qt.Key_Down) root.go(0, 1)
                    else if (e.key === Qt.Key_Up) root.go(0, -1)
                    else if (e.key === Qt.Key_PageDown) root.go(0, 5)
                    else if (e.key === Qt.Key_PageUp) root.go(0, -5)
                    else if (e.key === Qt.Key_Right && (root.empty || root.grid)) root.go(1, 0)
                    else if (e.key === Qt.Key_Left && (root.empty || root.grid)) root.go(-1, 0)
                    else if (e.key === Qt.Key_Tab) root.pickMode(root.mode + 1)
                    else if (e.key === Qt.Key_Backtab) root.pickMode(root.mode - 1)
                    else if (e.key === Qt.Key_Backspace && !input.text && root.mode) root.pickMode(0)
                    else e.accepted = false
                }
            }

            // ---------- the kinds ----------
            Item {
                id: modeRow
                y: 72; x: 18; width: parent.width - 36; height: 46
                Rectangle {  // the pill under the chosen kind
                    readonly property Item under: kinds.count > root.mode ? kinds.itemAt(root.mode) : null
                    x: under ? under.x : 0; width: under ? under.width : 0; height: 34; radius: 17; color: root.c.accent
                    Behavior on x { NumberAnimation { duration: 300; easing.type: Easing.OutCubic } }
                    Behavior on width { NumberAnimation { duration: 300; easing.type: Easing.OutCubic } }
                }
                Row {
                    spacing: 4
                    Repeater {
                        id: kinds
                        model: root.modes.map(m => root.t.modes[root.everyMode.indexOf(m)])
                        Item {
                            id: kind
                            required property int index
                            required property string modelData
                            objectName: "mode " + index
                            width: kindText.implicitWidth + 28; height: 34
                            Rectangle {
                                anchors.fill: parent; radius: 17; color: root.c.surface; z: -1
                                opacity: kindMouse.containsMouse && root.mode !== kind.index ? 1 : 0
                                Behavior on opacity { NumberAnimation { duration: 130 } }
                            }
                            Label {
                                id: kindText; anchors.centerIn: parent; text: kind.modelData; font.pixelSize: 13
                                color: root.mode === kind.index ? root.c.base : root.c.muted
                                Behavior on color { ColorAnimation { duration: 180 } }
                            }
                            MouseArea { id: kindMouse; anchors.fill: parent; hoverEnabled: true; cursorShape: Qt.PointingHandCursor; onClicked: root.pickMode(kind.index) }
                        }
                    }
                }
                Label {
                    anchors { right: parent.right; rightMargin: 4; verticalCenter: parent.top; verticalCenterOffset: 17 }
                    text: root.t.tab_hint; dim: true; font.weight: Font.Normal; color: root.faded(root.c.muted, 0.6)
                }
            }

            // ---------- the results ----------
            Item {
                id: results
                y: 72 + modeRow.height; width: parent.width; clip: true
                // Whole lines only, and no more than the screen has room for (the line at the foot takes 46)
                readonly property int room: root.height - 20 - y - 46
                readonly property int most: Math.max(2, Math.min(8, Math.floor(room / 56)))
                readonly property int mostEmoji: Math.max(2, Math.min(6, Math.floor(room / 66)))
                readonly property int lines: Math.min(most, list.count)
                readonly property real wanted: root.empty ? (search.frequent.length ? Math.ceil(search.frequent.length / 4) * 104 + 16 : 46)
                                              : root.grid ? (emoji.count ? Math.min(mostEmoji, Math.ceil(emoji.count / 10)) * 66 + 46 : 70)
                                              : list.count ? lines * 56 + 46 : (search.busy ? Math.max(70, height) : 70)
                height: wanted
                Behavior on height { NumberAnimation { duration: 300; easing.type: Easing.OutCubic } }

                Label {
                    objectName: "message"
                    anchors { horizontalCenter: parent.horizontalCenter; top: parent.top; topMargin: 18 }
                    width: parent.width - 60; horizontalAlignment: Text.AlignHCenter; wrapMode: Text.WordWrap
                    visible: !root.empty && (root.grid ? emoji.count : list.count) === 0 && !search.busy
                    text: search.message; color: root.c.muted
                }
                Label {
                    anchors.horizontalCenter: parent.horizontalCenter; y: 10; visible: root.empty && !search.frequent.length
                    text: root.t.frequent_empty; font.pixelSize: 13; color: root.c.muted
                }

                Grid {  // what is opened often
                    id: frequent
                    x: 14; y: 2; columns: 4
                    visible: opacity > 0; opacity: root.empty ? 1 : 0
                    Behavior on opacity { NumberAnimation { duration: 160 } }
                    Repeater {
                        model: search.frequent
                        Item {
                            id: tile
                            required property int index
                            required property var modelData
                            readonly property bool picked: root.picked === index
                            readonly property real late: { const k = Math.max(0, Math.min(1, root.shown * 1.5 - index * 0.06)); return Math.pow(1 - k, 2) }
                            objectName: "frequent " + modelData.key
                            width: (results.width - 28) / 4; height: 104
                            transform: Translate { y: tile.late * 24 }
                            Rectangle {
                                anchors { fill: parent; margins: 4 }
                                radius: tile.picked ? 22 : 16; color: tile.picked ? root.faded(root.c.accent, 0.20) : root.c.surface
                                opacity: tile.picked ? 1 : tileMouse.containsMouse ? 0.8 : 0
                                border { width: tile.picked ? 1.5 : 0; color: root.c.accent }
                                Behavior on radius { NumberAnimation { duration: 200 } }
                                Behavior on opacity { NumberAnimation { duration: 130 } }
                            }
                            Picture {
                                anchors.horizontalCenter: parent.horizontalCenter; y: 18; size: 42; source: tile.modelData.icon; glyph: tile.modelData.glyph
                                scale: tileMouse.pressed ? 0.88 : tile.picked ? 1.08 : 1
                                Behavior on scale { NumberAnimation { duration: 220; easing.type: Easing.OutBack } }
                            }
                            Label {
                                anchors { horizontalCenter: parent.horizontalCenter; bottom: parent.bottom; bottomMargin: 14 }
                                width: parent.width - 24; horizontalAlignment: Text.AlignHCenter; elide: Text.ElideRight
                                text: tile.modelData.title; font.pixelSize: 12; color: tile.picked ? root.c.text : root.c.muted
                            }
                            MouseArea {
                                id: tileMouse; anchors.fill: parent; hoverEnabled: true; cursorShape: Qt.PointingHandCursor
                                onPositionChanged: e => { if (root.moved(tileMouse, e)) root.picked = tile.index }
                                onClicked: search.run(tile.modelData.key, false)
                            }
                        }
                    }
                }

                ListView {
                    id: list
                    objectName: "list"
                    x: 12; y: 0; width: parent.width - 24; height: results.most * 56
                    visible: opacity > 0; opacity: !root.empty && !root.grid ? 1 : 0
                    Behavior on opacity { NumberAnimation { duration: 140 } }
                    clip: true; boundsBehavior: Flickable.StopAtBounds; cacheBuffer: 200
                    model: root.grid ? null : search.rows
                    highlightMoveDuration: 170; highlightMoveVelocity: -1; highlightResizeDuration: 0
                    preferredHighlightBegin: 0; preferredHighlightEnd: Math.min(height, results.wanted - 46); highlightRangeMode: ListView.ApplyRange
                    highlight: Rectangle { radius: 16; color: root.faded(root.c.accent, 0.18); border { width: 1.5; color: root.faded(root.c.accent, 0.7) } }
                    add: Transition {
                        NumberAnimation { property: "opacity"; from: 0; to: 1; duration: 170 }
                        NumberAnimation { property: "x"; from: 18; to: 0; duration: 240; easing.type: Easing.OutCubic }
                    }
                    displaced: Transition {
                        NumberAnimation { property: "y"; duration: 210; easing.type: Easing.OutCubic }
                        NumberAnimation { property: "x"; to: 0; duration: 100 }
                        NumberAnimation { property: "opacity"; to: 1; duration: 100 }
                    }
                    move: Transition {
                        NumberAnimation { property: "y"; duration: 210; easing.type: Easing.OutCubic }
                        NumberAnimation { property: "x"; to: 0; duration: 100 }  // one that was still coming in
                        NumberAnimation { property: "opacity"; to: 1; duration: 100 }
                    }
                    delegate: Item {
                        id: row
                        required property int index
                        required property string key
                        required property string kind
                        required property string title
                        required property string subtitle
                        required property string icon
                        required property string glyph
                        required property string emoji
                        required property string hint
                        readonly property bool current: ListView.isCurrentItem
                        readonly property bool asking: search.confirm === key
                        readonly property bool big: kind === "sum" || kind === "convert"
                        objectName: "row " + key
                        width: list.width; height: 56
                        Rectangle {
                            x: 12; anchors.verticalCenter: parent.verticalCenter; width: 38; height: 38; radius: 12
                            color: row.icon || row.emoji ? "transparent" : root.faded(root.c.accent, 0.15)
                            Picture { anchors.centerIn: parent; size: 32; source: row.icon; glyph: row.glyph; emoji: row.emoji }
                        }
                        Column {
                            anchors { left: parent.left; leftMargin: 64; right: side.left; rightMargin: 12; verticalCenter: parent.verticalCenter }
                            Label { width: parent.width; visible: row.big; text: row.subtitle; dim: true; font.weight: Font.Normal; elide: Text.ElideRight }
                            Label {
                                width: parent.width; elide: Text.ElideRight
                                text: row.asking ? root.t.sure : row.title
                                font { pixelSize: row.big ? 21 : 15; weight: row.big ? Font.Bold : Font.DemiBold }
                                color: row.asking || row.big ? root.c.accent : root.c.text
                            }
                            Label {
                                width: parent.width; visible: !row.big && text !== ""; text: row.subtitle; dim: true; font.weight: Font.Normal
                                elide: row.kind === "file" || row.kind === "folder" ? Text.ElideMiddle : Text.ElideRight
                            }
                        }
                        Label {
                            id: side
                            anchors { right: parent.right; rightMargin: 16; verticalCenter: parent.verticalCenter }
                            text: row.current ? (root.t.hint[row.hint] || "") + "  ↵" : (root.t.kind[row.kind] || "")
                            font.pixelSize: 12; color: row.current ? root.c.accent : root.faded(root.c.muted, 0.7)
                        }
                        MouseArea {
                            anchors.fill: parent; hoverEnabled: true; cursorShape: Qt.PointingHandCursor
                            onPositionChanged: e => { if (root.moved(row, e) && !row.current) { list.currentIndex = row.index; root.chosen = row.key } }
                            onClicked: e => search.run(row.key, !!(e.modifiers & Qt.ControlModifier))
                        }
                    }
                }

                GridView {
                    id: emoji
                    objectName: "emoji"
                    x: 14; width: parent.width - 28; height: results.mostEmoji * 66
                    visible: root.grid; clip: true; boundsBehavior: Flickable.StopAtBounds
                    cellWidth: width / 10; cellHeight: 66
                    model: root.grid ? search.rows : null
                    highlightMoveDuration: 140
                    highlight: Item {
                        Rectangle { anchors { fill: parent; margins: 4 } radius: 16; color: root.faded(root.c.accent, 0.22); border { width: 1.5; color: root.c.accent } }
                    }
                    delegate: Item {
                        id: cell
                        required property int index
                        required property string key
                        required property string title
                        required property string icon
                        objectName: "cell " + key
                        width: GridView.view.cellWidth; height: 66
                        Crisp {
                            anchors.centerIn: parent; size: 40; source: cell.icon; asynchronous: true
                            opacity: painted ? 1 : 0
                            scale: cell.GridView.isCurrentItem ? 1.15 : 1
                            Behavior on opacity { NumberAnimation { duration: 120 } }
                            Behavior on scale { NumberAnimation { duration: 180; easing.type: Easing.OutBack } }
                        }
                        MouseArea {
                            anchors.fill: parent; hoverEnabled: true; cursorShape: Qt.PointingHandCursor
                            onPositionChanged: e => { if (root.moved(cell, e)) { emoji.currentIndex = cell.index; root.chosen = cell.key } }
                            onClicked: e => search.run(cell.key, !!(e.modifiers & Qt.ControlModifier))
                        }
                    }
                }

                // ---------- the last line: what Enter does ----------
                Rectangle {
                    anchors { left: parent.left; right: parent.right; bottom: parent.bottom; leftMargin: 1; rightMargin: 1; bottomMargin: 1 }
                    height: 40; bottomLeftRadius: 27; bottomRightRadius: 27; color: root.c.surface
                    visible: !root.empty && (root.grid ? emoji.count : list.count) > 0
                    Label {
                        anchors { left: parent.left; leftMargin: 24; verticalCenter: parent.verticalCenter }
                        width: parent.width * 0.55; elide: Text.ElideRight; font.pixelSize: 12; color: root.c.accent
                        text: root.grid ? (emoji.currentItem ? emoji.currentItem.title : "") : list.count === 1 ? root.t.one_result : root.fill(root.t.results, "n", list.count)
                    }
                    Label {
                        anchors { right: parent.right; rightMargin: 24; verticalCenter: parent.verticalCenter }
                        dim: true; font.weight: Font.Normal
                        readonly property string kind: root.grid ? "emoji" : (list.currentItem ? list.currentItem.kind : "")
                        text: root.t.second[kind] || ""
                    }
                }
            }
        }

        SettingsPage {  // ---------- settings ----------
            id: settingsPage
            objectName: "settingsPage"
            x: 20; y: 18; width: parent.width - 40; height: parent.height - 36; settingsCorner: 18
            opacity: root.panel ? 1 : 0; visible: opacity > 0
            Behavior on opacity { NumberAnimation { duration: 160 } }
            onBack: { root.panel = ""; input.forceActiveFocus() }
            SettingsGroup {
                title: root.t.what_to_search
                SettingSwitch { key: "files"; text: root.t.search_files }
                SettingSwitch { key: "clips"; text: root.t.search_clips; hint: root.t.search_clips_hint }
                SettingChoice { key: "engine"; text: root.t.web_engine; options: search.engines }
            }
        }
    }

    Keys.onEscapePressed: { if (panel) { panel = ""; input.forceActiveFocus() } else dismiss() }
}
