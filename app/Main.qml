import QtQuick 2.12
import Lomiri.Components 1.3
import io.thp.pyotherside 1.5

MainView {
    id: win
    applicationName: "openexpress.private"
    width: units.gu(46)
    height: units.gu(82)
    readonly property real u: units.gu(1)/8
    property int page: 0
    property int filterIndex: 0
    property var dataSet: ({rows:[],week:[0,0,0],issues:[],notes:[]})
    property var info: ({prefs:{}, live:{code:"offline"}, trusted:[], last:{}, free:0})
    property var live: info.live
    property var selected: null
    property var stats: ({})
    property bool de: info.prefs.de === undefined ? Qt.locale().name.indexOf("de")===0 : info.prefs.de
    property bool dark: info.prefs.dark !== false
    property bool imperial: !!info.prefs.imperial
    property color bg: dark ? "#0c1c25" : "#eef3f6"
    property color panel: dark ? "#172e39" : "#ffffff"
    property color ink: dark ? "#f1f8f8" : "#12303b"
    property color muted: dark ? "#aec6ce" : "#496270"
    property color accent: dark ? "#76e5c4" : "#00634e"
    property bool ready: false
    property bool busy: false
    property bool polling: false
    property string seenRevision: ""
    property string errorText: ""
    property var tabs: [t("Home","Start"),t("Activities","Aktivitäten"),t("Devices","Geräte"),t("Settings","Optionen")]
    property var sports: [0,1,2,5,11,15,17,18]
    property var contentRows: buildRows()
    function t(en,ger) { return de ? ger : en }
    function present(x) { return x!==null && x!==undefined }
    function distance(m) { return (m/(imperial?1609.344:1000)).toFixed(2)+(imperial?" mi":" km") }
    function heightText(m) { return Math.round(m*(imperial?3.28084:1))+(imperial?" ft":" m") }
    function clock(s) {
        s=Math.round(s)
        return Math.floor(s/3600)+":"+("0"+Math.floor(s/60)%60).slice(-2)+":"+("0"+s%60).slice(-2)
    }
    function sport(n) {
        var names={1:t("Run","Laufen"),2:t("Cycling","Radfahren"),5:t("Swim","Schwimmen"),
            11:t("Walk","Gehen"),15:t("Rowing","Rudern"),17:t("Hiking","Wandern"),18:"Multisport"}
        return names[n] || (n ? "Sport "+n : t("Activity","Aktivität"))
    }
    function message(code) {
        var messages={
            offline:t("USB helper offline","USB-Dienst offline"),waiting:t("Waiting for Garmin USB","Warte auf Garmin-USB"),
            ready:t("Connected · choose sync","Verbunden · Sync starten"),reading:t("Reading watch…","Uhr wird gelesen…"),
            importing:t("Importing","Importiere"),done:t("Sync complete","Sync beendet"),
            ambiguous:t("Connect only one Garmin","Nur ein Garmin-Gerät anschließen"),
            timeout:t("No progress for 3 minutes","Seit 3 Minuten kein Fortschritt"),
            disconnected:t("Device disconnected","Gerät getrennt"),folder:t("GARMIN/Activity missing","GARMIN/Activity fehlt"),
            storage:t("Phone storage low","Zu wenig Speicherplatz"),error:t("Check MTP mode, cable and USB access","MTP-Modus, Kabel und USB-Zugriff prüfen"),
            damaged:t("Damaged or incomplete","Beschädigt oder unvollständig"),size:t("Invalid size","Ungültige Größe"),
            transfer:t("Incomplete transfer","Übertragung unvollständig"),unreadable:t("Unreadable","Nicht lesbar"),
            course:t("Course","Strecke"),workout:"Workout",unsupported:t("Unsupported FIT","FIT nicht unterstützt")}
        return messages[code] || code
    }
    function summary(r) {
        var a=[]
        if(present(r.metres)) a.push(distance(r.metres))
        if(present(r.seconds)) a.push(clock(r.seconds))
        if(present(r.up)) a.push("↑ "+heightText(r.up))
        return a.join("   ·   ")
    }
    function buildRows() {
        var list=[], d=dataSet, l=live, a=stats, i, r
        function add(title,body,action,value,kind) {
            list.push({heading:title,body:body||"",action:action||"",value:value,kind:kind||""})
        }
        function section(title) { add(title,"","","","section") }
        function activity(row) { add(sport(row.sport)+"   /   "+row.title,summary(row),"open",row) }
        function issues(rows) {
            for(var k=0;k<rows.length;k++) add(message(rows[k].code),rows[k].file)
        }
        function metric(name,key,unit,convert) {
            var v=a[key]
            if(present(v)) add(name,convert?convert(v):v+(unit||""))
        }
        if(errorText) add(t("Notice","Hinweis"),errorText)
        if(page===0) {
            section(t("THIS WEEK","DIESE WOCHE"))
            add(distance(d.week[1]),d.week[0]+" "+tabs[1]+"   ·   "+clock(d.week[2]),"all",0,"hero")
            add(message(l.code),l.model||t("Device settings","Geräteeinstellungen"),"devices")
            section(t("RECENT ACTIVITIES","LETZTE AKTIVITÄTEN"))
            for(i=0;i<Math.min(4,d.rows.length);i++) activity(d.rows[i])
            if(!d.rows.length) add(t("Your first activity","Deine erste Aktivität"),t("Connect a watch or copy FIT files to the inbox.","Uhr anschließen oder FIT-Dateien in den Eingang kopieren."),"devices")
            add(t("View all","Alle anzeigen")+"  ·  "+d.rows.length,"","all")
        } else if(page===1 && selected) {
            add(t("Back to activities","Zurück zur Liste"),"","back")
            add(sport(selected.sport),selected.title+"\n"+summary(selected),"","","hero")
            if(a.error) add(t("File changed or unavailable","Datei geändert oder nicht verfügbar"))
            if(a.loading) add(t("Reading…","Lese…"))
            metric(t("Elapsed","Gesamtzeit"),"elapsed_time","",clock)
            metric(t("Energy","Energie"),"calories"," kcal")
            metric(t("Average heart rate","Mittlere Herzfrequenz"),"avg_heart_rate"," bpm")
            metric(t("Maximum heart rate","Maximale Herzfrequenz"),"max_heart_rate"," bpm")
            var speed=function(v) { return (v*(imperial?2.23694:3.6)).toFixed(1)+(imperial?" mph":" km/h") }
            metric(t("Average speed","Mittlere Geschwindigkeit"),"avg_speed","",speed)
            metric(t("Top speed","Höchstgeschwindigkeit"),"max_speed","",speed)
            metric(t("Descent","Abstieg"),"descent","",heightText)
            metric(t("Lowest point","Tiefster Punkt"),"min_altitude","",heightText)
            metric(t("Highest point","Höchster Punkt"),"max_altitude","",heightText)
            metric(t("Mean temperature","Mittlere Temperatur"),"avg_temperature","",function(v){return (imperial?v*1.8+32:v).toFixed(1)+(imperial?" °F":" °C")})
            if(a.gps) add(t("GPS · start / finish","GPS · Start / Ziel"),a.gps.join("\n"))
            if(a.zones && a.zones.length) {
                section(t("HEART RATE","HERZFREQUENZ"))
                for(i=0;i<a.zones.length;i++) add(i?"Zone "+i:t("Below zone 1","Unter Zone 1"),clock(a.zones[i])+(i && a.bounds?"   ·   ≥ "+a.bounds[i-1]+" bpm":""))
            }
            if(a.laps && a.laps.length) {
                section(t("LAPS","RUNDEN"))
                for(i=0;i<a.laps.length;i++) {
                    r=a.laps[i]
                    add("#"+(i+1),summary({metres:r.distance,seconds:r.timer_time,up:r.ascent})+(r.avg_heart_rate?"   "+r.avg_heart_rate+" bpm":""))
                }
            }
            add(t("Source file","Quelldatei"),selected.file)
        } else if(page===1) {
            add(t("Filter","Filter")+"   ·   "+(filterIndex?sport(sports[filterIndex]):t("All","Alle")),"","filter")
            add(busy?t("Scanning…","Lese…"):t("Scan inbox","Eingang durchsuchen"),"","scan")
            var n=0
            for(i=0;i<d.rows.length;i++) if(!filterIndex || d.rows[i].sport===sports[filterIndex]) { activity(d.rows[i]); n++ }
            if(!n) add(t("No matching activities","Keine passenden Aktivitäten"))
            if(d.issues.length) { section(t("SKIPPED FILES","ÜBERSPRUNGENE DATEIEN")); issues(d.issues) }
        } else if(page===2) {
            add(l.model||"Garmin USB",message(l.code)+(l.backend?"   ·   "+l.backend:""),"","","hero")
            if(l.id) {
                add("USB "+l.bus+" / "+l.addr+"   ·   "+l.id.slice(0,6),(l.firmware?"Firmware "+l.firmware:"")+(present(l.space)?"   ·   "+l.space+" GiB "+t("free","frei"):""))
                if(l.code==="importing" || l.code==="reading") add(t("Progress","Fortschritt"),(l.count||0)+" / "+(l.total||0))
                else {
                    add(t("Sync now","Jetzt synchronisieren"),"","sync",l.id)
                    add(t("Verify all files","Alle Dateien prüfen"),t("Read every file again","Alle Dateien erneut lesen"),"verify",l.id)
                }
                if(l.stable && !l.trusted) add(t("Trust this watch","Dieser Uhr vertrauen"),t("Sync automatically on connection","Beim Anschließen automatisch synchronisieren"),"trust",l.id)
                if(!l.stable) add(t("Manual sync only","Nur manueller Sync"),t("No stable serial number","Keine stabile Seriennummer"))
            } else add(t("USB setup","USB-Einrichtung"),t("Install the helper from the ZIP. Connect one watch via OTG and choose MTP.","Dienst aus dem ZIP installieren. Eine Uhr per OTG anschließen und MTP wählen."))
            for(i=0;i<d.notes.length;i++) add("GarminDevice.xml",d.notes[i])
            section(t("TRUSTED DEVICES","VERTRAUTE GERÄTE"))
            if(!info.trusted.length) add(t("No automatic imports","Keine automatischen Importe"))
            for(i=0;i<info.trusted.length;i++) add(info.trusted[i].label,t("Remove trust","Vertrauen entfernen"),"forget",info.trusted[i].id)
            r=info.last
            if(r.finished) {
                section(t("LAST IMPORT","LETZTER IMPORT"))
                add(new Date(r.finished*1000).toLocaleString(),r.added+t(" new · "," neu · ")+r.skipped+t(" known · "," bekannt · ")+r.failed+t(" skipped"," übersprungen"))
                issues(r.issues)
            }
        } else {
            section(t("PREFERENCES","EINSTELLUNGEN"))
            add(t("Language","Sprache"),de?"Deutsch":"English","de",!de)
            add(t("Appearance","Darstellung"),dark?t("Dark","Dunkel"):t("Light","Hell"),"dark",!dark)
            add(t("Units","Einheiten"),imperial?"mi · ft · °F":"km · m · °C","imperial",!imperial)
            section(t("STORAGE & DIAGNOSTICS","SPEICHER & DIAGNOSE"))
            add(info.free+" GiB "+t("free","frei"),"~/.local/share/openexpress.private/inbox/")
            add(message(l.code),t("USB diagnostics","USB-Diagnose"),"devices")
            add("openExpress   /   0.3.0",t("Offline · Preview · GPL-3.0-or-later","Offline · Vorschau · GPL-3.0-or-later"))
        }
        return list
    }
    function go(index) {
        page=index
        selected=null
        feed.positionViewAtBeginning()
    }
    function act(r) {
        var k=r.action
        if(k==="devices") go(2)
        else if(k==="all") {filterIndex=0; go(1)}
        else if(k==="back") go(1)
        else if(k==="scan") refresh()
        else if(k==="filter") filterIndex=(filterIndex+1)%sports.length
        else if(k==="open") {
            stats={loading:true}
            page=1
            selected=r.value
            feed.positionViewAtBeginning()
            var key=selected.id
            py.call("mobile.details",[key],function(result){if(selected && selected.id===key) stats=result})
        } else if(k) {
            py.call("mobile.change",[k,r.value],function(ok){
                errorText=ok?"":t("Reconnect the watch","Uhr erneut anschließen")
                poll()
            })
        }
    }
    function refresh() {
        if(busy || !ready) return
        busy=true
        py.call("mobile.scan",[],function(result){dataSet=result;busy=false})
    }
    function poll() {
        if(!ready || polling || busy) return
        polling=true
        py.call("mobile.state",[],function(result){
            polling=false
            if(JSON.stringify(info)!==JSON.stringify(result)) info=result
            if(seenRevision!==String(result.revision) && (seenRevision==="" || result.live.code!=="importing")) {
                seenRevision=String(result.revision)
                refresh()
            }
        })
    }
    Timer { interval: 4000; running: win.ready && Qt.application.state===Qt.ApplicationActive; repeat: true; onTriggered: win.poll() }
    Python {
        id: py
        Component.onCompleted: {
            addImportPath(Qt.resolvedUrl("."))
            importModule("mobile",function(){win.ready=true;win.poll()})
        }
        onError: { win.errorText=traceback; win.busy=false; win.polling=false }
    }
    Rectangle {
        anchors.fill: parent
        color: win.bg
        Column {
            anchors.fill: parent
            Item {
                width: parent.width; height: 74*u
                Text { x:18*u; anchors.verticalCenter:parent.verticalCenter; text:page===0?"openExpress":tabs[page]; color:win.ink; font.pixelSize:25*u; font.bold:true }
                Text { anchors.right:parent.right; anchors.rightMargin:18*u; anchors.verticalCenter:parent.verticalCenter; text:busy?"•••":"0.3.0"; color:accent; font.pixelSize:13*u }
            }
            ListView {
                id: feed
                width: parent.width
                height: parent.height-140*u
                clip:true
                spacing:9*u
                model: win.contentRows
                footer: Item {width:1;height:14*u}
                delegate: Rectangle {
                    id: card
                    property var entry: modelData
                    property bool small: entry.kind==="section"
                    x:15*u
                    width: feed.width-30*u
                    height: labels.height+(small?13:29)*u
                    radius:14*u
                    color:small?"transparent":tap.pressed?"#35766c":win.panel
                    Column {
                        id: labels
                        x:small?3*u:16*u
                        anchors.verticalCenter: parent.verticalCenter
                        width:parent.width-(entry.action?50:32)*u
                        spacing:5*u
                        Text {
                            width:parent.width; text:entry.heading; textFormat:Text.PlainText
                            color:small || entry.kind==="hero"?win.accent:win.ink
                            font.pixelSize:(small?12:entry.kind==="hero"?24:16)*u
                            font.bold:true; wrapMode:Text.WrapAnywhere
                        }
                        Text {
                            width:parent.width; text:entry.body; visible:text.length>0; textFormat:Text.PlainText
                            color:win.muted; font.pixelSize:15*u; wrapMode:Text.Wrap
                        }
                    }
                    Text { visible:!!entry.action; text:"›"; color:accent; font.pixelSize:24*u; anchors.right:parent.right; anchors.rightMargin:14*u; anchors.verticalCenter:parent.verticalCenter }
                    MouseArea { id:tap; anchors.fill:parent; enabled:!!card.entry.action && win.ready; onClicked:win.act(card.entry) }
                }
            }
            Rectangle {
                width:parent.width; height:66*u; color:win.panel
                Row {
                    anchors.fill:parent
                    Repeater {
                        model:win.tabs
                        delegate: Item {
                            width:parent.width/4; height:parent.height
                            Rectangle { anchors.horizontalCenter:parent.horizontalCenter; width:parent.width*0.62; height:3*u; color:win.accent; visible:index===page }
                            Text { anchors.centerIn:parent; text:modelData; color:index===page?win.accent:win.muted; font.pixelSize:13*u; font.bold:index===page }
                            MouseArea {anchors.fill:parent; onClicked:win.go(index)}
                        }
                    }
                }
            }
        }
    }
}
