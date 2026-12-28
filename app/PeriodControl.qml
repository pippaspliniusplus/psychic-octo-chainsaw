import QtQuick 2.12

Item {
    id: control
    property string mode: "week"
    property string caption: ""
    property bool navReady: false
    property bool nextAvailable: false
    property bool german: false
    property real scaleUnit: 1
    property color ink: "#f1f8f8"
    property color muted: "#aec6ce"
    property color background: "#0c1c25"
    property color accent: "#76e5c4"
    signal modeChosen(string value)
    signal step(int delta)
    signal currentChosen()
    implicitHeight: content.implicitHeight
    Column {
        id: content
        width:parent.width
        spacing:8*scaleUnit
        Row {
            id: segments
            width:parent.width; spacing:6*scaleUnit
            Repeater {
                model:[{key:"week",label:german?"Woche":"Week"},{key:"month",label:german?"Monat":"Month"},{key:"year",label:german?"Jahr":"Year"}]
                Rectangle {
                    width:(segments.width-2*segments.spacing)/3; height:43*scaleUnit
                    radius:9*scaleUnit
                    color:control.mode===modelData.key?accent:background
                    Text {anchors.centerIn:parent; text:modelData.label; color:control.mode===modelData.key?background:ink; font.pixelSize:15*scaleUnit; font.bold:control.mode===modelData.key}
                    Accessible.role:Accessible.Button
                    Accessible.name:modelData.label
                    MouseArea {anchors.fill:parent; onClicked:control.modeChosen(modelData.key)}
                }
            }
        }
        Item {
            width:parent.width; height:44*scaleUnit
            Rectangle {
                width:42*scaleUnit;height:parent.height;radius:8*scaleUnit
                color:backTap.pressed?accent:background
                opacity:navReady?1:0.35
                Text {anchors.centerIn:parent;text:"‹";color:backTap.pressed?background:ink;font.pixelSize:27*scaleUnit}
                Accessible.role:Accessible.Button
                Accessible.name:german?"Vorheriger Zeitraum":"Previous period"
                MouseArea {id:backTap;anchors.fill:parent;enabled:navReady;onClicked:control.step(-1)}
            }
            Text {
                anchors.centerIn:parent;width:Math.max(1,parent.width-94*scaleUnit)
                text:caption;color:ink;font.bold:true
                font.pixelSize:16*scaleUnit;minimumPixelSize:11*scaleUnit
                fontSizeMode:Text.HorizontalFit;horizontalAlignment:Text.AlignHCenter
            }
            Rectangle {
                anchors.right:parent.right;width:42*scaleUnit;height:parent.height;radius:8*scaleUnit
                color:forwardTap.pressed?accent:background
                opacity:navReady && nextAvailable?1:0.35
                Text {anchors.centerIn:parent;text:"›";color:forwardTap.pressed?background:ink;font.pixelSize:27*scaleUnit}
                Accessible.role:Accessible.Button
                Accessible.name:german?"Nächster Zeitraum":"Next period"
                MouseArea {id:forwardTap;anchors.fill:parent;enabled:navReady && nextAvailable;onClicked:control.step(1)}
            }
        }
        Rectangle {
            width:parent.width;height:39*scaleUnit;radius:8*scaleUnit
            color:currentTap.pressed?accent:background
            Text {anchors.centerIn:parent;text:mode==="week"?(german?"Diese Woche":"This week"):mode==="month"?(german?"Dieser Monat":"This month"):(german?"Dieses Jahr":"This year");color:currentTap.pressed?background:accent;font.bold:true;font.pixelSize:14*scaleUnit}
            Accessible.role:Accessible.Button
            Accessible.name:german?"Zum aktuellen Zeitraum":"Current period"
            MouseArea {id:currentTap;anchors.fill:parent;onClicked:control.currentChosen()}
        }
    }
}
