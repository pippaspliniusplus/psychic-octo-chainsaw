import QtQuick 2.12

// Month grid; arithmetic uses UTC calendar dates, never measurement time offsets.
// The input index has already been grouped by local FIT date in mobile.scan().
Item {
    id: cal
    property string selectedDay: ""
    property string todayDay: ""
    property var dayIndex: ({})
    property bool german: false
    property real scaleUnit: 1
    property color ink: "#f1f8f8"
    property color muted: "#aec6ce"
    property color panel: "#172e39"
    property color background: "#0c1c25"
    property color accent: "#76e5c4"
    property color activityColor: "#e5aa66"
    property color wellnessColor: "#51cbb1"
    property color snapshotColor: "#ab96e8"
    property color scaleColor: "#63b9e8"
    property color bpmColor: "#e68587"
    signal dateChosen(string day)
    readonly property string monthKey: selectedDay.slice(0,7)
    readonly property var cells: monthCells(monthKey)
    implicitHeight: layout.implicitHeight

    function dateKey(d) { return d.toISOString().slice(0,10) }
    function monthCells(month) {
        if(!/^\d{4}-\d{2}$/.test(month)) return []
        var parts=month.split("-"), year=Number(parts[0]), m=Number(parts[1])-1
        var first=new Date(Date.UTC(year,m,1)), offset=(first.getUTCDay()+6)%7
        var result=[]
        for(var i=0;i<42;i++) {
            var d=new Date(Date.UTC(year,m,1-offset+i))
            result.push({day:dateKey(d),number:d.getUTCDate(),inMonth:d.getUTCMonth()===m})
        }
        return result
    }
    function shiftMonth(day,delta) {
        var p=day.split("-"), y=Number(p[0]), m=Number(p[1])-1+delta
        var target=new Date(Date.UTC(y,m,1))
        var last=new Date(Date.UTC(y,m+1,0)).getUTCDate()
        return dateKey(new Date(Date.UTC(target.getUTCFullYear(),target.getUTCMonth(),Math.min(Number(p[2]),last))))
    }
    function monthTitle(month,ger) {
        var p=month.split("-")
        var names=ger?["Januar","Februar","März","April","Mai","Juni","Juli","August","September","Oktober","November","Dezember"]:
                      ["January","February","March","April","May","June","July","August","September","October","November","December"]
        return (names[Number(p[1])-1]||"")+" "+p[0]
    }
    function dateDescription(day,info) {
        var words=[day]
        if(info.activities) words.push(info.activities+(german?" Aktivitäten":" activities"))
        if(info.wellness) words.push(german?"Gesundheitsdaten":"daily health")
        if(info.snapshots) words.push(info.snapshots+" Health Snapshots")
        if(info.scale) words.push(info.scale+(german?" Waagenmessungen":" scale measurements"))
        if(info.bpm) words.push(info.bpm+(german?" Blutdruckmessungen":" blood pressure readings"))
        if(info.manual_pulse) words.push(info.manual_pulse+(german?" Pulsmessungen":" pulse readings"))
        return words.join(", ")
    }
    Column {
        id: layout
        width: parent.width
        spacing: 9*scaleUnit
        Item {
            width: parent.width; height: 45*scaleUnit
            Rectangle {
                width:44*scaleUnit; height:parent.height; radius:10*scaleUnit
                color:backTap.pressed?accent:background
                Text { anchors.centerIn:parent; text:"‹"; color:backTap.pressed?background:ink; font.pixelSize:28*scaleUnit }
                Accessible.role: Accessible.Button
                Accessible.name: german?"Vorheriger Monat":"Previous month"
                MouseArea { id:backTap; anchors.fill:parent; onClicked:dateChosen(shiftMonth(selectedDay,-1)) }
            }
            Text {
                anchors.centerIn:parent
                width:Math.max(1,parent.width-94*scaleUnit)
                text:monthTitle(monthKey,german); color:ink; font.bold:true
                font.pixelSize:19*scaleUnit; minimumPixelSize:13*scaleUnit
                fontSizeMode:Text.HorizontalFit; horizontalAlignment:Text.AlignHCenter
            }
            Rectangle {
                anchors.right:parent.right
                width:44*scaleUnit; height:parent.height; radius:10*scaleUnit
                color:nextTap.pressed?accent:background
                Text { anchors.centerIn:parent; text:"›"; color:nextTap.pressed?background:ink; font.pixelSize:28*scaleUnit }
                Accessible.role: Accessible.Button
                Accessible.name: german?"Nächster Monat":"Next month"
                MouseArea { id:nextTap; anchors.fill:parent; onClicked:dateChosen(shiftMonth(selectedDay,1)) }
            }
        }
        Row {
            id: weekdayRow
            width:parent.width
            spacing:3*scaleUnit
            Repeater {
                model:german?["Mo","Di","Mi","Do","Fr","Sa","So"]:["Mon","Tue","Wed","Thu","Fri","Sat","Sun"]
                Text {
                    width:(weekdayRow.width-weekdayRow.spacing*6)/7
                    text:modelData; color:muted; font.pixelSize:11*scaleUnit
                    horizontalAlignment:Text.AlignHCenter
                }
            }
        }
        Grid {
            id: grid
            width:parent.width
            columns:7; spacing:3*scaleUnit
            Repeater {
                model:cal.cells
                Rectangle {
                    id: cell
                    property var value: modelData
                    property var records: cal.dayIndex[value.day]||({})
                    property bool chosen: value.day===cal.selectedDay
                    property bool isToday: value.day===cal.todayDay
                    width:(grid.width-6*grid.spacing)/7
                    height:43*scaleUnit
                    radius:7*scaleUnit
                    color:chosen?accent:dayTap.pressed?panel:value.inMonth?background:"transparent"
                    border.width:isToday?1.5*scaleUnit:0
                    border.color:chosen?background:accent
                    opacity:value.inMonth||chosen?1:0.54
                    Accessible.role: Accessible.Button
                    Accessible.name: cal.dateDescription(value.day,records)
                    Accessible.description: chosen?(german?"Ausgewählt":"Selected"):""
                    Text {
                        anchors.horizontalCenter:parent.horizontalCenter
                        y:5*scaleUnit; text:cell.value.number
                        font.pixelSize:15*scaleUnit; font.bold:cell.chosen||cell.isToday
                        color:cell.chosen?background:cell.value.inMonth?ink:muted
                    }
                    Row {
                        anchors.horizontalCenter:parent.horizontalCenter
                        anchors.bottom:parent.bottom; anchors.bottomMargin:7*scaleUnit
                        spacing:2*scaleUnit
                        Rectangle {
                            width:5*scaleUnit;height:width;radius:width/2
                            color:activityColor; visible:!!cell.records.activities
                            border.width:cell.chosen?1*scaleUnit:0; border.color:background
                        }
                        Rectangle {
                            width:5*scaleUnit;height:width;radius:1*scaleUnit
                            color:wellnessColor; visible:!!cell.records.wellness
                            border.width:cell.chosen?1*scaleUnit:0; border.color:background
                        }
                        Rectangle {
                            width:5*scaleUnit;height:width;rotation:45
                            color:snapshotColor; visible:!!cell.records.snapshots
                            border.width:cell.chosen?1*scaleUnit:0; border.color:background
                        }
                        Rectangle {
                            width:7*scaleUnit;height:5*scaleUnit;radius:2*scaleUnit
                            color:scaleColor; visible:!!cell.records.scale
                            border.width:cell.chosen?1*scaleUnit:0; border.color:background
                        }
                        Rectangle {
                            width:6*scaleUnit;height:width;radius:width/2
                            color:"transparent";border.width:1.5*scaleUnit;border.color:cell.chosen?background:bpmColor
                            visible:!!cell.records.bpm || !!cell.records.manual_pulse
                        }
                    }
                    MouseArea { id:dayTap; anchors.fill:parent; onClicked:cal.dateChosen(cell.value.day) }
                }
            }
        }
        Flow {
            width:parent.width
            spacing:9*scaleUnit
            Repeater {
                model:[
                    {label:german?"Aktivitäten":"Activities",color:activityColor,radius:5,rotation:0},
                    {label:german?"Tageswerte":"Daily health",color:wellnessColor,radius:1,rotation:0},
                    {label:"Snapshots",color:snapshotColor,radius:0,rotation:45},
                    {label:german?"Waage":"Scale",color:scaleColor,radius:2,rotation:0,scaleMarker:true},
                    {label:german?"Blutdruck / Puls":"BP / pulse",color:bpmColor,radius:5,rotation:0,outline:true}
                ]
                Row {
                    spacing:4*scaleUnit
                    Rectangle {
                        anchors.verticalCenter:parent.verticalCenter
                        width:7*scaleUnit; height:modelData.scaleMarker?5*scaleUnit:width; radius:modelData.radius*scaleUnit
                        color:modelData.outline?"transparent":modelData.color; rotation:modelData.rotation
                        border.width:modelData.outline?1.5*scaleUnit:0; border.color:modelData.color
                    }
                    Text { text:modelData.label; color:muted; font.pixelSize:11*scaleUnit }
                }
            }
        }
        Rectangle {
            width:parent.width; height:40*scaleUnit; radius:8*scaleUnit
            color:todayTap.pressed?accent:background
            Text { anchors.centerIn:parent; text:german?"Heute":"Today"; color:todayTap.pressed?background:accent; font.pixelSize:14*scaleUnit; font.bold:true }
            Accessible.role:Accessible.Button
            Accessible.name:german?"Zum heutigen Datum":"Jump to today"
            MouseArea { id:todayTap; anchors.fill:parent; onClicked:cal.dateChosen(cal.todayDay) }
        }
    }
}
