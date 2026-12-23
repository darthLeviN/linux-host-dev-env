import QtQuick
import QtQuick.Window
import QtQuick.Layouts
import org.kde.layershell as Dock

Window {
    id: root
    title: "VM Panel"
    color: "transparent"
    flags: Qt.FramelessWindowHint | Qt.WindowDoesNotAcceptFocus
    Dock.Window.scope: "vm-panel"
    Dock.Window.anchors: Dock.Window.AnchorRight
    Dock.Window.layer: Dock.Window.LayerTop
    Dock.Window.exclusionZone: 0
    Dock.Window.keyboardInteractivity: Dock.Window.KeyboardInteractivityNone
    Dock.Window.activateOnShow: false
    width: expanded ? 378 : 38
    height: expanded ? Math.min(848, Screen.height-96) : 90
    property bool hostView: true
    property var host: ({})
    visible: true
    property bool expanded: true
    property bool choosing: false
    property bool confirming: false
    property bool sleepChoice: false
    property string selected: ""
    property string error: ""
    property var machines: []
    property var vm: machines.find(x=>x.uid===selected) || machines[0] || ({})
    property var holder: machines.find(x=>x.active && x.pci && x.uid!==vm.uid)
    property bool locked: !!holder && !!vm.pci && !vm.active
    property int online: machines.filter(x=>x.active).length
    property bool running: vm.state==="Running"
    property bool live: vm.load !== undefined
    property color fg: "#f3f6fb"
    property color dim: "#99a6ba"
    property color accent: "#68e0c5"
    property color blue: "#84b7ff"
    property color warn: "#ff9695"
    property color surface: "#202731"
    property color line: "#323b48"
    function fixed(n,places=1) {return Number.isFinite(n) ? n.toFixed(places) : "—"}
    function amount(n,total) {return n===undefined ? "—" : fixed(n)+" / "+fixed(total,0)+" GiB"}
    function rate(n) {
        if(n===undefined) return "—"
        let i=0
        while(n>=1024 && i<3){n/=1024;i++}
        return fixed(n,n>=100||i===0?0:1)+" "+["B","KiB","MiB","GiB"][i]+"/s"
    }
    function duration(sec) {
        if(sec===undefined) return ""
        if(sec<60)return "<1 min"
        return (sec>=86400?Math.floor(sec/86400)+"d ":"")+(sec>=3600?Math.floor(sec/3600)%24+"h ":"")+Math.floor(sec/60)%60+"m"
    }
    function fold(on) {
        choosing=false; confirming=false; expanded=on; backend.expand(on)
    }
    function act(cmd) {
        confirming=false; choosing=false; error=""
        backend.action(cmd,vm.uid||"")
    }
    Connections {
        target: backend
        function onHostUpdate(payload){root.host=JSON.parse(payload)}
        function onOpened(){root.fold(true)}
        function onUpdate(payload) {
            const rows=JSON.parse(payload)
            if(!rows.some(x=>x.uid===root.selected)) {
                root.selected=rows.length?rows[0].uid:""
                root.confirming=false; root.choosing=false
            }
            root.machines=rows
            if(!root.running)root.confirming=false
        }
        function onMessage(msg) {root.error=msg; noticeTimer.restart()}
    }
    Timer {id:noticeTimer;interval:10000;onTriggered:root.error=""}
    component Label: Text {
        color:root.fg
        font.family:"IBM Plex Sans"
        font.pixelSize:14
        textFormat:Text.PlainText
        verticalAlignment:Text.AlignVCenter
        elide:Text.ElideRight
    }
    component Data: Label {font.family:"IBM Plex Mono";font.pixelSize:12}
    component Caption: Label {
        font.pixelSize:11; font.weight:Font.DemiBold; font.letterSpacing:1.45
        color:root.dim; font.capitalization:Font.AllUppercase
    }
    component Hit: MouseArea {
        anchors.fill:parent; hoverEnabled:true
        cursorShape:enabled?Qt.PointingHandCursor:Qt.ArrowCursor
    }
    component Btn: Rectangle {
        id:b
        property string label: ""
        property string glyph: ""
        property color fill:root.surface
        property color ink:root.fg
        property string hint:label
        signal clicked()
        height:40; implicitHeight:40;radius:10
        color:!enabled?fill:tap.pressed?Qt.darker(fill,1.25):tap.containsMouse?Qt.lighter(fill,1.18):fill
        opacity:enabled?1:.52
        Behavior on color {ColorAnimation{duration:95}}
        Row {
            anchors.centerIn:parent;spacing:b.label?8:0
            Icon {visible:b.glyph!=="";kind:b.glyph;ink:b.ink; width:17;anchors.verticalCenter:parent.verticalCenter}
            Label {text:b.label;color:b.ink;font.weight:Font.DemiBold;visible:!!text;anchors.verticalCenter:parent.verticalCenter}
        }
        Accessible.role: Accessible.Button
        Accessible.name:hint
        Accessible.onPressAction: if(enabled)clicked()
        Hit {id:tap;onClicked:b.clicked()}
    }
    component Dot: Rectangle {width:7;height:7;radius:4;color:root.accent}
    component Bar: Rectangle {
        property real value:0
        property color ink:root.accent
        height:5; radius:3;color:"#35404e"
        Rectangle { height:parent.height; radius:3;color:parent.ink
            width: parent.width*Math.max(0,Math.min(1,parent.value||0))
            Behavior on width {NumberAnimation {duration:330;easing.type:Easing.OutCubic}}
        }
    }
    component Meter: Item {
        property string label
        property string glyph
        property string reading
        property real fraction:0
        property color ink
        id:meter
        width:parent.width;height:41
        RowLayout {
            width:parent.width;spacing:9
            Icon {kind:meter.glyph;ink:meter.ink;width:17}
            Label {text:meter.label;Layout.fillWidth:true;font.weight:Font.Medium}
            Data {text:meter.reading}
        }
        Bar {width:parent.width;y:29;value:meter.fraction;ink:meter.ink}
    }
    component Separator:Rectangle {height:1;width:parent.width;color:root.line}
    component Stat:Column {
        property string label
        property string value
        spacing:3
        Label {text:parent.label;color:root.dim;font.pixelSize:12}
        Data {text:parent.value;font.pixelSize:13;font.weight:Font.Medium}
    }
    Rectangle {
        visible:!root.expanded
        width:51;height:82;anchors.verticalCenter:parent.verticalCenter
        radius:15;border.color:root.line;color:handle.containsMouse?"#293648":"#171e28"
        Column {
            x:10;anchors.verticalCenter:parent.verticalCenter;spacing:9
            Icon {kind:"layers";width:18;ink:root.fg}
            Dot {anchors.horizontalCenter:parent.horizontalCenter;color:root.online?root.accent:root.dim}
            Icon {kind:"left";width:16;ink:root.dim}
        }
        Hit {id:handle;onClicked:root.fold(true)}
    }
    Rectangle {
        id:body
        visible:root.expanded;x:4;y:4;width:360;height:root.height-8;radius:22
        color:"#151b24";border.color:"#394354"
        RowLayout {
            id:header
            x:20;y:15;width:parent.width-37;height:35;spacing:10
            Icon {kind:"layers";ink:root.accent;width:23}
            Label {text:"System monitor";font.pixelSize:18;font.weight:Font.DemiBold;Layout.fillWidth:true}
            Dot {color:root.online?root.accent:root.dim}
            Data {text:root.online+" VM"+(root.online===1?"":"s")+" on";color:root.dim}
            Btn {Layout.preferredWidth:31;Layout.preferredHeight:31;glyph:"right";hint:"Collapse panel";onClicked:root.fold(false)}
        }
        RowLayout {
            x:19;y:61;width:parent.width-38;spacing:5
            Repeater {
                model:["Host","Virtual machines"]
                delegate:Btn {
                    required property int index
                    required property string modelData
                    property bool active:root.hostView===(index===0)
                    Layout.fillWidth:true;Layout.preferredWidth:1;Layout.preferredHeight:36
                    label:modelData;glyph:index?"layers":"screen"
                    fill:active?"#24423f":root.surface;ink:active?root.accent:root.dim
                    onClicked:{root.choosing=false;root.confirming=false;root.hostView=index===0}
                }
            }
        }
        RowLayout {
            visible:!root.hostView;x:20;y:112;width:parent.width-40
            Caption {text:"Host";Layout.fillWidth:true}
            Data {text:"CPU "+root.fixed(root.host.cpu,0)+"%";color:root.blue}
            Data {text:"  RAM "+root.amount(root.host.ram,root.host.total);color:root.accent}
        }
        Flickable {
            id:overview
            visible:root.hostView
            x:19;y:114;width:parent.width-38;height:parent.height-y-18
            contentHeight:details.height;clip:true;boundsBehavior:Flickable.StopAtBounds
            Column {
                id:details;width:overview.width;spacing:15
                RowLayout {
                    width:parent.width
                    Caption {text:"Shared capacity";Layout.fillWidth:true}
                    Data {text:root.duration(root.host.uptime)+" up";color:root.dim}
                }
                Rectangle {
                    width:parent.width;height:account.height+28;radius:15;color:root.surface;border.color:root.line
                    Column {
                        id:account;x:14;y:14;width:parent.width-28;spacing:12
                        Repeater {
                            model:["CPU","Memory"]
                            delegate:Column {
                                required property int index
                                required property string modelData
                                property real total:index?(root.host.total||1):100
                                property real used:index?(root.host.ram||0):(root.host.cpu||0)
                                property real guest:Math.min(used,index?(root.host.guestRAM||0):(root.host.guestCPU||0))
                                width:account.width;spacing:7
                                RowLayout {
                                    width:parent.width;spacing:8
                                    Icon {kind:index?"memory":"chip";ink:root.fg;width:17}
                                    Label {text:modelData;font.weight:Font.DemiBold;Layout.fillWidth:true}
                                    Data {text:index?root.amount(used,total):root.fixed(used)+"%";font.pixelSize:14}
                                }
                                Rectangle {
                                    width:parent.width;height:9;radius:4;color:"#394453"
                                    Row {
                                        height:parent.height
                                        Rectangle {height:parent.height;width:account.width*(used-guest)/total;color:root.blue;radius:3}
                                        Rectangle {height:parent.height;width:account.width*guest/total;color:root.accent;radius:3}
                                    }
                                }
                            }
                        }
                        Separator {}
                        RowLayout {
                            width:parent.width
                            Caption {text:"Breakdown";Layout.fillWidth:true}
                            Caption {text:"CPU";Layout.preferredWidth:66;horizontalAlignment:Text.AlignRight}
                            Caption {text:"RAM";Layout.preferredWidth:85;horizontalAlignment:Text.AlignRight}
                        }
                        Repeater {
                            model:root.host.total ? [
                                {name:"Host & apps",cpu:Math.max(0,root.host.cpu-root.host.guestCPU),ram:Math.max(0,root.host.ram-root.host.guestRAM),ink:root.blue},
                                ...root.host.guests,
                                {name:"Available",cpu:100-root.host.cpu,ram:root.host.total-root.host.ram,ink:"#758399"}] : []
                            delegate:RowLayout {
                                required property var modelData
                                width:account.width;spacing:6
                                Dot {color:modelData.ink||root.accent}
                                Label {text:modelData.name;Layout.fillWidth:true;font.pixelSize:13}
                                Data {text:root.fixed(modelData.cpu)+"%";Layout.preferredWidth:66;horizontalAlignment:Text.AlignRight}
                                Data {text:root.fixed(modelData.ram)+" GiB";Layout.preferredWidth:85;horizontalAlignment:Text.AlignRight}
                            }
                        }
                    }
                }
                Column {
                    width:parent.width;spacing:8
                    RowLayout {
                        width:parent.width
                        Caption {text:"CPU threads";Layout.fillWidth:true}
                        Data {text:(root.host.cores||0)+"C / "+(root.host.threads||[]).length+"T   "+root.fixed(root.host.temp,0)+" °C";color:root.dim}
                    }
                    Grid {
                        columns:16;spacing:4
                        Repeater {
                            model:root.host.threads||[]
                            delegate:Rectangle {
                                required property real modelData
                                width:(details.width-60)/16;height:15;radius:4;color:"#283647"
                                Rectangle {width:parent.width;height:parent.height*modelData/100;anchors.bottom:parent.bottom;radius:2;color:root.blue}
                            }
                        }
                    }
                    RowLayout {
                        width:parent.width
                        Label {text:"Host swap";color:root.dim;Layout.fillWidth:true;font.pixelSize:13}
                        Data {text:root.fixed(root.host.swap*1024,0)+" / "+root.fixed(root.host.swapTotal*1024,0)+" MiB"}
                    }
                }
                Separator {}
                Column {
                    width:parent.width;spacing:4
                    Meter {label:"AMD integrated GPU";glyph:"gpu";ink:"#b3a2ff";fraction:(root.host.gpu||0)/100
                        reading:root.fixed(root.host.gpuTemp,0)+" °C   "+root.fixed(root.host.gpu,0)+"%"}
                    Data {color:root.dim;font.pixelSize:11;text:"VRAM "+root.fixed(root.host.vram*1024,0)+"/"+root.fixed(root.host.vramTotal*1024,0)+" MiB   ·   GTT "+root.fixed(root.host.gtt)+" GiB"}
                }
                Separator {}
                Repeater {
                    model:root.host.disks||[]
                    delegate:Column {
                        required property var modelData
                        width:details.width;spacing:1
                        Meter {label:modelData.name;glyph:"disk";ink:"#f4be80";fraction:modelData.used/modelData.total;reading:root.amount(modelData.used,modelData.total)}
                        RowLayout {
                            width:parent.width
                            Data {text:"R  "+root.rate(modelData.read);color:root.dim}
                            Item {Layout.fillWidth:true}
                            Data {text:"W  "+root.rate(modelData.write);color:root.dim}
                        }
                    }
                }
                Separator {}
                Label {visible:!(root.host.nets||[]).length;text:"Network offline";color:root.dim}
                Repeater {
                    model:root.host.nets||[]
                    delegate:RowLayout {
                        required property var modelData
                        width:details.width;spacing:4
                        Label {text:modelData.name;Layout.fillWidth:true;font.pixelSize:13}
                        Icon {kind:"download";ink:root.accent;width:15}
                        Data {text:root.rate(modelData.rx);Layout.preferredWidth:86}
                        Icon {kind:"upload";ink:root.blue;width:15}
                        Data {text:root.rate(modelData.tx)}
                    }
                }
                RowLayout {
                    width:parent.width;visible:root.host.battery!==undefined
                    Label {text:root.host.plugged?"AC power":"On battery";color:root.dim;Layout.fillWidth:true}
                    Data {text:root.fixed(root.host.battery,0)+"% battery"}
                }
            }
        }
        Flickable {
            id:scroll
            visible:!root.hostView
            x:19;y:144;width:parent.width-38;height:parent.height-y-58
            contentHeight:main.height;clip:true;boundsBehavior:Flickable.StopAtBounds
            Column {
                id:main;width:scroll.width;spacing:15
                Rectangle {
                    id:selector
                    width:parent.width;height:72;radius:14
                    color:choose.containsMouse?"#293443":root.surface
                    border.color:root.choosing?root.accent:root.line
                    RowLayout {
                        anchors.fill:parent;anchors.margins:13;spacing:11
                        Rectangle {
                            width:43;height:43;radius:12;color:root.vm.kubuntu?"#254467":"#16202e"

                            Icon {anchors.centerIn:parent;kind:"screen";width:23;ink:root.blue}
                        }
                        ColumnLayout {
                            spacing:3;Layout.fillWidth:true
                            Label {text:root.vm.name||"No machines";font.pixelSize:17;font.weight:Font.DemiBold;Layout.fillWidth:true}
                            Row {
                                spacing:7
                                Dot {anchors.verticalCenter:parent.verticalCenter;color:root.vm.pending?"#f7c172":root.running?root.accent:root.dim}
                                Label {text:root.vm.pending||root.vm.state||"Open Virtual Machine Manager";color:root.running?root.accent:root.dim;font.pixelSize:13}
                                Label {text:root.vm.uptime!==undefined?"·  "+root.duration(root.vm.uptime):"";color:root.dim;font.pixelSize:13}
                            }
                        }
                        Icon {kind:"down";width:18;rotation:root.choosing?180:0}
                    }
                    Hit {id:choose;onClicked:{root.confirming=false;root.choosing=!root.choosing}}
                }
                RowLayout {
                    width:parent.width;spacing:10
                    visible:!!root.vm.uid && !root.confirming
                    Btn {
                        Layout.fillWidth:true
                        label:root.vm.pending?root.vm.pending+"…":root.running?(root.vm.kubuntu?"Moonlight":"Console"):root.vm.state==="Paused"?"Resume":["Sleeping","Suspended"].includes(root.vm.state)?"Wake":"Start VM"
                        glyph:root.running?"connect":"play";fill:root.accent;ink:"#0b2824"
                        enabled:!root.vm.pending && !root.locked && (root.running||!root.vm.active||["Paused","Suspended"].includes(root.vm.state))
                        onClicked:root.act(root.running?"connect":root.vm.state==="Paused"?"resume":root.vm.state==="Suspended"?"wake":"start")
                    }
                    Btn {
                        visible:!!root.vm.kubuntu && !!root.vm.pci && root.running
                        Layout.preferredWidth:78;label:"Sleep";ink:root.blue;fill:"#243347"
                        hint:"Hibernate and release GPU"
                        enabled:!root.vm.pending
                        onClicked:{root.sleepChoice=true;root.confirming=true}
                    }
                    Btn {
                        Layout.preferredWidth:90;label:"Stop";glyph:"power";ink:root.warn;fill:"#372830"
                        enabled:root.running&&!root.vm.pending
                        onClicked:{root.sleepChoice=false;root.confirming=true}
                    }
                }
                Column {
                    width:parent.width;visible:root.confirming;spacing:9
                    Label {text:(root.sleepChoice?"Hibernate ":"Shut down ")+(root.vm.name||"")+"?";width:parent.width;font.weight:Font.DemiBold}
                    Label {text:root.sleepChoice?"Save work first. Sleep saves to disk and releases the GPU. Wake needs the same GPU.":"Save your work first. This ends the session.";width:parent.width;wrapMode:Text.Wrap;color:root.dim;font.pixelSize:13}
                    RowLayout {
                        width:parent.width;spacing:8
                        Btn {Layout.fillWidth:true;label:"Cancel";onClicked:root.confirming=false}
                        Btn {Layout.fillWidth:true;label:root.sleepChoice?"Sleep":"Shut down";glyph:root.sleepChoice?"":"power";fill:root.sleepChoice?root.blue:"#ff9994";ink:"#151a25";onClicked:root.act(root.sleepChoice?"sleep":"stop")}
                    }
                }
                Label {
                    width:parent.width;visible:root.locked;wrapMode:Text.Wrap;color:"#f6c783";font.pixelSize:13
                    text:root.holder?"Passthrough in use by "+root.holder.name+". Shut it down before starting this VM.":""
                }
                RowLayout {
                    width:parent.width;visible:!!root.vm.uid;spacing:5
                    Caption {text:"Hardware";Layout.fillWidth:true}
                    Data {text:(root.vm.cores||0)+" vCPU  ·  "+root.fixed(root.vm.allocated,0)+" GiB RAM";color:root.dim;font.pixelSize:11}
                }
                Rectangle {
                    visible:!!root.vm.pci||root.live
                    width:parent.width;height:root.live?191:74;radius:15;border.color:"#30454a"
                    gradient:Gradient {GradientStop {position:0;color:"#1c3034"} GradientStop {position:1;color:"#19232b"}}
                    RowLayout {
                        x:14;y:12;width:parent.width-28;spacing:8
                        Icon {kind:"gpu";ink:root.accent;width:20}
                        Label {text:root.vm.gpu||("PCI device");font.pixelSize:16;font.weight:Font.DemiBold;Layout.fillWidth:true}
                        Rectangle {
                            visible:!!root.vm.pci;height:22;width:88;radius:7;color:"#26433f"
                            Label {anchors.centerIn:parent;text:"Passthrough";color:root.accent;font.pixelSize:12;font.weight:Font.Medium}
                        }
                    }
                    Label {x:15;y:43;color:root.dim;visible:!root.live;font.pixelSize:13
                        text:!root.running?"No live readings":root.vm.ssh?(root.vm.reason||"Reading GPU usage…"):"No GPU monitor configured"}
                    Item {
                        visible:root.live;anchors.fill:parent
                        Label {x:14;y:42;text:root.fixed(root.vm.load,0)+"%";font.pixelSize:29;font.weight:Font.DemiBold}
                        Label {x:15;y:80;text:"GPU load";color:root.dim;font.pixelSize:12}
                        Canvas {
                            id:chart
                            x:107;y:44;width:parent.width-x-15;height:51
                            property var samples:root.vm.history||[]
                            onSamplesChanged:requestPaint()
                            onPaint:{
                                const ctx=getContext("2d")
                                ctx.reset();ctx.clearRect(0,0,width,height)
                                ctx.strokeStyle="#34484d";ctx.lineWidth=1
                                for(let y=3;y<height;y+=22) {ctx.beginPath();ctx.moveTo(0,y);ctx.lineTo(width,y);ctx.stroke()}
                                if(!samples.length)return
                                const xAt=t=>Math.max(0,width-3-t*(width-4)/60)
                                const yAt=v=>height-4-v*(height-8)/100
                                ctx.beginPath()
                                samples.forEach((pt,i)=>{if(!i)ctx.moveTo(xAt(pt[0]),yAt(pt[1]));else ctx.lineTo(xAt(pt[0]),yAt(pt[1]))})
                                ctx.strokeStyle="#68e0c5";ctx.lineWidth=2;ctx.stroke()
                                ctx.lineTo(width-3,height);ctx.lineTo(xAt(samples[0][0]),height);ctx.closePath()
                                let grad=ctx.createLinearGradient(0,0,0,height)
                                grad.addColorStop(0,"#5068e0c5");grad.addColorStop(1,"#0868e0c5")
                                ctx.fillStyle=grad;ctx.fill()
                                ctx.beginPath();ctx.arc(width-3,yAt(samples[samples.length-1][1]),3,0,Math.PI*2);ctx.fillStyle="#68e0c5";ctx.fill()
                            }
                        }
                        RowLayout {
                            x:15;y:106;width:parent.width-30
                            Label {text:"VRAM";font.pixelSize:12;color:root.dim;Layout.fillWidth:true}
                            Data {text:root.amount(root.vm.vram,root.vm.vramTotal)}
                        }
                        Bar {x:15;y:128;width:parent.width-30;value:root.live?root.vm.vram/root.vm.vramTotal:0}
                        RowLayout {
                            x:15;y:142;width:parent.width-30
                            Stat {label:"Temperature";value:root.fixed(root.vm.temp,0)+" °C";Layout.fillWidth:true}
                            Stat {label:"Power";value:root.fixed(root.vm.watts)+" W";Layout.fillWidth:true}
                            Stat {label:"Encoder";value:root.fixed(root.vm.encoder,0)+"%"}
                        }
                    }
                }
                Column {
                    visible:!!root.vm.uid;width:parent.width;spacing:6
                    Meter {label:"CPU";glyph:"chip";ink:root.blue;reading:root.vm.cpu===undefined?"—":root.fixed(root.vm.cpu,0)+"%";fraction:(root.vm.cpu||0)/100}
                    Meter {label:"Memory";glyph:"memory";ink:"#b3a2ff";reading:root.amount(root.vm.ram,root.vm.ramTotal);fraction:(root.vm.ram||0)/(root.vm.ramTotal||1)}
                    Meter {label:root.vm.filesystem?"Root disk":"Disk allocated";glyph:"disk";ink:"#f4be80";reading:root.amount(root.vm.storage,root.vm.capacity);fraction:(root.vm.storage||0)/(root.vm.capacity||1)}
                }
                Separator {visible:!!root.vm.uid}
                RowLayout {
                    visible:!!root.vm.uid;width:parent.width;spacing:0
                    Repeater {
                        model:[["download","Download","rxRate"],["upload","Upload","txRate"],["disk","Disk I/O","io"]]
                        delegate:Column {
                            required property var modelData
                            spacing:4;Layout.fillWidth:true;Layout.preferredWidth:100
                            Row {spacing:4;Icon {width:15;kind:modelData[0];ink:root.dim}
                                Label {text:modelData[1];font.pixelSize:12;color:root.dim}}
                            Data {text:root.rate(modelData[2]==="io"?(root.vm.rdRate===undefined?undefined:root.vm.rdRate+(root.vm.wrRate||0)):root.vm[modelData[2]])}
                        }
                    }
                }
            }
            Rectangle {visible:scroll.contentHeight>scroll.height; x:scroll.width-2;y:scroll.contentY+scroll.visibleArea.yPosition*scroll.height;width:2;height:scroll.visibleArea.heightRatio*scroll.height;radius:1;color:"#586577"}
        }
        RowLayout {
            visible:!root.hostView;x:19;y:parent.height-48;width:parent.width-38;spacing:7
            Btn {label:"Manage";glyph:"sliders";Layout.fillWidth:true;Layout.preferredHeight:34;onClicked:root.act("manage")}
            Btn {visible:!!root.vm.kubuntu;label:"Console";glyph:"screen";Layout.fillWidth:true;Layout.preferredHeight:34;enabled:root.running;onClicked:root.act("console")}
            Btn {visible:!!root.vm.ssh;label:"SSH";glyph:"console";Layout.fillWidth:true;Layout.preferredHeight:34;enabled:root.running;onClicked:root.act("ssh")}
        }
        Rectangle {
            visible:root.choosing;anchors.fill:parent;radius:22;color:"#930a1019"
            Hit {onClicked:root.choosing=false}
            Rectangle {
                x:18;y:63;width:parent.width-36;height:menu.height+97;radius:14;color:root.surface;border.color:"#435063"
                Caption {x:15;y:14;text:"Select machine"}
                Btn {x:parent.width-37;y:6;glyph:"close";hint:"Close list";width:30;height:30;onClicked:root.choosing=false}
                ListView {
                    id:menu;x:7;y:43;width:parent.width-14;height:Math.min(contentHeight,body.height-185)
                    clip:true;model:root.machines
                    delegate:Rectangle {
                        required property var modelData
                        width:menu.width;height:52;radius:9;color:entry.containsMouse?"#354354":modelData.uid===root.selected?"#283941":"transparent"
                        RowLayout {
                            anchors.fill:parent;anchors.margins:10;spacing:9
                            Dot {color:modelData.active?root.accent:root.dim}
                            Label {text:modelData.name;Layout.fillWidth:true}
                            Icon {visible:modelData.pci;kind:"gpu";width:16}
                            Data {text:modelData.state;color:root.dim}
                            Icon {visible:modelData.uid===root.selected;kind:"check";ink:root.accent}
                        }
                        Hit {id:entry;onClicked:{root.selected=modelData.uid;backend.select(root.selected);root.choosing=false;scroll.contentY=0}}
                    }
                }
                Btn {x:8;y:parent.height-46;width:parent.width-16;label:"Manage virtual machines";height:37;fill:"#2e3947";glyph:"sliders";onClicked:root.act("manage")}
            }
        }
        Rectangle {
            visible:!!root.error;x:14;y:parent.height-height-12;width:parent.width-28;height:msg.implicitHeight+26
            color:"#48282e";radius:12;border.color:"#80444a"
            Label {id:msg;x:13;y:12;width:parent.width-26;text:root.error;color:"#ffd7d6";wrapMode:Text.Wrap}
            Hit {onClicked:root.error=""}
        }
    }
}
