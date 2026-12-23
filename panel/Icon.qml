import QtQuick
Item {
    id: glyph
    property string kind: "screen"
    property color ink: "#AEB9CC"
    readonly property var paths: ({
        layers: "M2 7 12 2 22 7 12 12Z M2 12 12 17 22 12 M2 17 12 22 22 17",
        screen: "M4 4h16q2 0 2 2v10q0 2-2 2H4q-2 0-2-2V6q0-2 2-2Z M8 22h8 M12 18v4",
        left: "M15 6l-6 6 6 6", right: "M9 6l6 6-6 6",
        down: "M6 9l6 6 6-6", check: "M4 12l5 5L20 6",
        chip: "M6 5h12q1 0 1 1v12q0 1-1 1H6q-1 0-1-1V6q0-1 1-1Z M9 9h6v6H9Z M9 2v3m6-3v3M9 19v3m6-3v3M2 9h3m-3 6h3M19 9h3m-3 6h3",
        gpu: "M2 4v15 M2 6h19q1 0 1 1v9q0 1-1 1H2 M6 17v3h9v-3 M13 11.5a3.5 3.5 0 1 1-7 0a3.5 3.5 0 1 1 7 0 M17 10h2m-2 3h2",
        memory: "M2 6h20v11H2Z M6 10v3m4-3v3m4-3v3m4-3v3M5 17v2m5-2v2m4-2v2m5-2v2",
        disk: "M2 14 5 5h14l3 9M4 13h16q2 0 2 2v3q0 2-2 2H4q-2 0-2-2v-3q0-2 2-2Z M6 16.5h.5m3 0h.5",
        power: "M12 2v10 M6.5 5.5a9 9 0 1 0 11 0",
        play: "M6 4 20 12 6 20Z", connect: "M14 4h6v6 M20 4l-9 9 M10 5H5q-2 0-2 2v12q0 2 2 2h12q2 0 2-2v-5",
        console: "M4 4h16q2 0 2 2v12q0 2-2 2H4q-2 0-2-2V6q0-2 2-2Z M6 9l3 3-3 3m6 0h5",
        download: "M12 3v16 M6 13l6 6 6-6", upload: "M12 21V5 M6 11l6-6 6 6",
        sliders: "M3 7h3m5 0h10 M3 17h10m5 0h3 M11 7a2.5 2.5 0 1 1-5 0a2.5 2.5 0 1 1 5 0 M18 17a2.5 2.5 0 1 1-5 0a2.5 2.5 0 1 1 5 0",
        close: "M6 6l12 12M18 6 6 18", clock: "M21 12a9 9 0 1 1-18 0a9 9 0 1 1 18 0 M12 7v5l3 2"
    })
    implicitWidth:18; implicitHeight:width
    Image {
    anchors.fill:parent
    sourceSize: Qt.size(48,48)
    source: "data:image/svg+xml,"+encodeURIComponent('<svg xmlns="http://www.w3.org/2000/svg" width="24" height="24" viewBox="0 0 24 24"><path d="'+(paths[kind]||"")+'" stroke="'+ink+'" stroke-width="1.8" fill="none" stroke-linecap="round" stroke-linejoin="round"/></svg>')
    }
}
