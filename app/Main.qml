import QtQuick 2.12
import QtQuick.Window 2.12
import Lomiri.Components 1.3
import io.thp.pyotherside 1.5

MainView {
    id: win
    applicationName: "openexpress.private"
    width: units.gu(46)
    height: units.gu(82)
    readonly property real u: units.gu(1)/8
    property int page: 0
    property string filterName: ""
    property string deviceSearch: ""
    property string settingsSearch: ""
    property string archiveSearch: ""
    readonly property bool searchVisible: page===2 || page===3 || page===10
    readonly property string activeSearch: page===2?deviceSearch:page===3?settingsSearch:page===10?archiveSearch:""
    // Listen to orientation updates even for 180-degree rotations. The width
    // change also covers shells which resize MainView without a Screen event.
    Screen.orientationUpdateMask: Qt.PortraitOrientation | Qt.LandscapeOrientation |
                                  Qt.InvertedPortraitOrientation | Qt.InvertedLandscapeOrientation
    readonly property int searchScreenOrientation: Screen.orientation
    property bool searchKeyboardOwned: false
    property bool searchKeyboardDismissPending: false
    onSearchScreenOrientationChanged: dismissSearchKeyboard()
    onWidthChanged: dismissSearchKeyboard()
    onPageChanged: dismissSearchKeyboard()
    property var dataSet: ({rows:[],snapshots:[],wellness_days:[],wellness_count:0,calendar_days:{},week:[0,0,0],issues:[],notes:[]})
    property var info: ({prefs:{}, live:{code:"offline"}, trusted:[], last:{}, ble:{code:"helper-offline",devices:[]},ble_last:{},free:0})
    property var live: info.live
    property var bluetooth: info.ble || ({code:"helper-offline",devices:[]})
    property var selected: null
    property var scaleSources: ({})
    property var scaleSelection: null
    property var scaleResult: ({})
    property int scaleDays: 30
    property int scaleRequest: 0
    property var stats: ({})
    property string gpxConfirm: ""
    property bool gpxRequesting: false
    property bool gpxBleRequesting: false
    property bool pdfRequesting: false
    property var pdfFeedback: ({})
    property var diagnosticExpanded: ({})
    property bool diagnosticRequesting: false
    property var diagnosticFeedback: ({})
    property var archiveSelected: null
    property var archiveResult: ({})
    property bool archiveRaw: false
    property int archiveRequest: 0
    property string manualDay: ""
    property var manualData: ({})
    property var manualDraft: null
    property bool manualBusy: false
    property string manualError: ""
    property int manualRequest: 0
    property string currentDay: localDay()
    property string calendarDay: currentDay
    property bool fromCalendar: false
    property string healthDay: ""
    property string healthMode: "daily"
    property var dayStats: ({})
    property bool dayPending: false
    property string periodMode: "week"
    property string periodAnchor: currentDay
    property int periodOrigin: 0
    property int periodRequest: 0
    property var periodData: ({})
    property int dayRequest: 0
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
    property var tabs: [t("Home","Start"),t("Activities","Aktivitäten"),t("Devices","Geräte"),t("Settings","Optionen"),t("Health","Gesundheit"),t("Calendar","Kalender")]
    property var sportFilters: activityFilters()
    onDeChanged: filterName=""
    property var contentRows: filterSearchRows(buildRows(), searchVisible?activeSearch:"")
    ListModel { id: deviceRows }
    ListModel { id: healthRows }
    onContentRowsChanged: {
        if(page===2) Qt.callLater(syncDeviceRows)
        else if(dailyHealthVisible()) Qt.callLater(syncHealthRows)
    }
    function t(en,ger) { return de ? ger : en }
    // Search keyboard lifecycle: never hide an input method owned by another
    // field. Losing focus can precede the orientation event on Lomiri.
    function searchFocusChanged(focused) {
        if(focused) {
            searchKeyboardOwned=true
            searchKeyboardDismissPending=false
            searchKeyboardRetry.stop()
        } else if(searchKeyboardOwned) {
            dismissSearchKeyboard()
        }
    }
    function dismissSearchKeyboard() {
        if(!searchInput || !searchKeyboardRetry) return
        var hadFocus=searchInput.activeFocus
        if(!hadFocus && !searchKeyboardOwned) {
            if(!searchKeyboardDismissPending) return
            if(!searchVisible) {
                searchKeyboardDismissPending=false
                searchKeyboardRetry.stop()
                return
            }
        }
        // Clear ownership before changing focus: the focus signal can be
        // emitted synchronously. Keep the query and list filtering untouched.
        searchKeyboardOwned=false
        searchKeyboardDismissPending=searchVisible
        searchInput.focus=false
        if(hadFocus && searchVisible && searchFocusSink)
            searchFocusSink.forceActiveFocus()
        Qt.inputMethod.hide()
        if(searchKeyboardDismissPending) searchKeyboardRetry.restart()
        else searchKeyboardRetry.stop()
    }
    function finishSearchKeyboardDismissal() {
        if(!searchKeyboardDismissPending) return
        if(!searchVisible || searchKeyboardOwned || searchInput.activeFocus) {
            searchKeyboardDismissPending=false
            return
        }
        // A rotation can briefly deactivate the window; defer the retry until
        // resume instead of hiding another application's keyboard.
        if(Qt.application.state!==Qt.ApplicationActive) return
        Qt.inputMethod.hide()
        searchKeyboardDismissPending=false
    }
    function present(x) { return x!==null && x!==undefined }
    function distance(m) { return (m/(imperial?1609.344:1000)).toFixed(2)+(imperial?" mi":" km") }
    function heightText(m) { return Math.round(m*(imperial?3.28084:1))+(imperial?" ft":" m") }
    function clock(s) {
        s=Math.round(s)
        return Math.floor(s/3600)+":"+("0"+Math.floor(s/60)%60).slice(-2)+":"+("0"+s%60).slice(-2)
    }
    function sport(row) {
        return (de ? row.name_de : row.name_en) || t("Activity","Aktivität")
    }
    function activityFilters() {
        var names=[]
        for(var i=0;i<dataSet.rows.length;i++) {
            var name=sport(dataSet.rows[i])
            if(names.indexOf(name)<0) names.push(name)
        }
        names.sort()
        return [""].concat(names)
    }
    function message(code) {
        var messages={
            offline:t("USB helper offline","USB-Dienst offline"),waiting:t("Waiting for Garmin USB","Warte auf Garmin-USB"),
            ready:t("Connected · choose sync","Verbunden · Sync starten"),reading:t("Reading watch…","Uhr wird gelesen…"),
            importing:t("Importing","Importiere"),done:t("Sync complete","Sync beendet"),
            ambiguous:t("Connect only one Garmin","Nur ein Garmin-Gerät anschließen"),
            timeout:t("No progress for 3 minutes","Seit 3 Minuten kein Fortschritt"),
            disconnected:t("Device disconnected","Gerät getrennt"),folder:t("GARMIN/Activity missing","GARMIN/Activity fehlt"),
            "mass-no-block":t("Garmin mass storage detected; no block device exposed","Garmin-Massenspeicher erkannt; kein Blockgerät verfügbar"),
            "mass-mount-required":t("Garmin storage must be mounted","Garmin-Speicher muss eingehängt werden"),
            "mass-mount-failed":t("Read-only mount failed; use mount-garmin.sh","Schreibgeschütztes Einhängen fehlgeschlagen; mount-garmin.sh verwenden"),
            "mass-unreadable":t("Mounted Garmin storage is not readable","Garmin-Speicher nicht lesbar"),
            "scan-limit":t("Safety limit reached while scanning Garmin folders; no files changed","Sicherheitslimit beim Durchsuchen der Garmin-Ordner erreicht; keine Dateien geändert"),
            "mtp-no-device":t("MTP device not accessible","MTP-Gerät nicht erreichbar"),
            "mtp-open-failed":t("MTP connection unavailable or busy","MTP-Verbindung nicht verfügbar oder belegt"),
            "mtp-storage-failed":t("MTP storage listing failed","MTP-Speicherverzeichnis nicht lesbar"),
            "missing-mtp":t("MTP library missing · rerun helper setup","MTP-Bibliothek fehlt · Dienstinstallation erneut ausführen"),
            "direct-64bit":t("Direct MTP requires a 64-bit OS; use GVfs","Direktes MTP benötigt 64-Bit-OS; GVfs verwenden"),
            queued:t("USB scan queued","USB-Prüfung vorgemerkt"),running:t("USB scan running","USB-Prüfung läuft"),
            "request-expired":t("Scan request expired; reconnect and retry","Prüfauftrag abgelaufen; erneut verbinden und starten"),
            "device-changed":t("USB device changed; reconnect and retry","USB-Gerät gewechselt; erneut verbinden und starten"),
            "worker-exit":t("USB import process stopped unexpectedly","USB-Importprozess unerwartet beendet"),
            "no-result":t("USB import ended without a new result","USB-Import ohne neues Ergebnis beendet"),
            interrupted:t("USB scan interrupted; retry","USB-Prüfung unterbrochen; erneut starten"),
            "helper-offline":t("USB helper offline","USB-Dienst offline"),
            "helper-outdated":t("USB helper not updated; install full ZIP","USB-Dienst nicht aktualisiert; vollständige ZIP installieren"),
            storage:t("Phone storage low","Zu wenig Speicherplatz"),error:t("Check USB mode, cable and storage access","USB-Modus, Kabel und Speicherzugriff prüfen"),
            damaged:t("Damaged or incomplete","Beschädigt oder unvollständig"),size:t("Invalid size","Ungültige Größe"),
            transfer:t("Incomplete transfer","Übertragung unvollständig"),unreadable:t("Unreadable","Nicht lesbar"),
            "file-not-found":t("File no longer available","Datei nicht mehr verfügbar"),
            "file-not-readable":t("Device refused file access","Gerät verweigert Dateizugriff"),
            "file-not-ready":t("File not ready yet","Datei noch nicht bereit"),
            "file-encrypted":t("Encrypted file not supported","Verschlüsselte Datei nicht unterstützt"),
            course:t("Course","Strecke"),workout:"Workout",unsupported:t("Unsupported FIT","FIT nicht unterstützt")}
        return messages[code] || code
    }
    function gpxMessage(code) {
        var m={
            queued:t("Transfer queued","Übertragung vorgemerkt"),
            running:t("Transferring GPX…","GPX wird übertragen…"),
            done:t("GPX transfer complete","GPX-Übertragung beendet"),
            offline:t("Connect one Garmin in USB mass-storage mode and install the full ZIP.","Ein Garmin-Gerät im USB-Massenspeichermodus anschließen und vollständiges ZIP installieren."),
            busy:t("Another transfer is running.","Eine andere Übertragung läuft."),
            changed:t("File changed; select it again.","Datei geändert; erneut auswählen."),
            disconnected:t("Device disconnected or changed.","Gerät getrennt oder gewechselt."),
            interrupted:t("Transfer interrupted; retry manually.","Übertragung unterbrochen; manuell erneut starten."),
            timeout:t("No transfer progress; retry manually.","Kein Fortschritt; manuell erneut starten."),
            "invalid-gpx":t("Invalid or unsupported GPX file.","Ungültige oder nicht unterstützte GPX-Datei."),
            folder:t("Garmin/GPX folder unavailable.","Garmin/GPX-Ordner nicht verfügbar."),
            "read-only":t("Storage is read-only. Mount writable explicitly (see GPX.md).","Speicher ist schreibgeschützt. Explizit schreibbar einhängen (siehe GPX.md)."),
            model:t("GPSMAP 66i identity could not be verified.","GPSMAP-66i-Identität konnte nicht bestätigt werden."),
            ambiguous:t("More than one target volume; insert only the intended storage.","Mehrere Zielspeicher; nur gewünschten Speicher einsetzen."),
            collision:t("Filename collision; no file overwritten.","Dateinamenskonflikt; keine Datei überschrieben."),
            "atomic-unsupported":t("Safe non-overwriting rename unavailable on this filesystem.","Sicheres Umbenennen ohne Überschreiben auf diesem Dateisystem nicht verfügbar."),
            limit:t("GPX file limit reached; some files may already have copied.","GPX-Dateilimit erreicht; Dateien wurden möglicherweise bereits kopiert."),
            io:t("File transfer failed; check mount, free space and cable.","Dateiübertragung fehlgeschlagen; Speicher, freien Platz und Kabel prüfen.")
        }
        return m[code] || message(code)
    }
    function sendGpx(action,device,token) {
        if(gpxRequesting) return
        gpxConfirm=""
        gpxRequesting=true
        py.call("mobile.request_gpx",[action,device,token||""],function(result) {
            gpxRequesting=false
            errorText=result.ok?"":gpxMessage(result.error)
            poll()
        })
    }
    function gpxBleMessage(code) {
        var labels={
            "no-ftp":t("No standard Bluetooth file transfer (FTP) advertised. Original GPX cannot be read over this profile.","Kein Standard-Bluetooth-Dateitransfer (FTP) gemeldet. Original-GPX kann so nicht gelesen werden."),
            "obex-unavailable":t("BlueZ OBEX service unavailable on this phone.","BlueZ-OBEX-Dienst auf diesem Telefon nicht verfügbar."),
            "obex-connect":t("Bluetooth file-transfer connection rejected or unavailable.","Bluetooth-Dateiübertragung abgelehnt oder nicht verfügbar."),
            "obex-transfer":t("Bluetooth file transfer interrupted.","Bluetooth-Dateiübertragung unterbrochen."),
            "no-activities":t("No recorded FIT activities exposed by the device.","Keine aufgezeichneten FIT-Aktivitäten vom Gerät bereitgestellt."),
            "not-paired":t("Discover and pair the GPSMAP first.","GPSMAP zuerst suchen und koppeln."),
            "discovery-expired":t("Discovery ended. Start a new scan.","Suche beendet. Neue Suche starten."),
            "discovery-failed":t("LE discovery could not start.","BLE-Suche konnte nicht gestartet werden."),
            "pair-device-changed":t("GPSMAP identity is no longer available. Scan again.","GPSMAP-Identität nicht mehr verfügbar. Erneut suchen."),
            "already-paired":t("This identity is already paired.","Diese Identität ist bereits gekoppelt."),
            "target-not-seen":t("The selected GPSMAP did not advertise or connect during discovery. Re-enter pairing mode and retry.","Der ausgewählte GPSMAP wurde während der Suche nicht erkannt oder verbunden. Kopplungsmodus erneut starten."),
            "pair-timeout":t("Pairing timed out. Check the system confirmation prompt.","Kopplung abgelaufen. Systemdialog prüfen."),
            "bluetooth-off":t("Switch on Bluetooth in system settings.","Bluetooth in den Systemeinstellungen einschalten."),
            "unsupported-protocol":t("This Garmin uses an unsupported Bluetooth protocol.","Dieses Garmin-Gerät verwendet ein nicht unterstütztes Bluetooth-Protokoll."),
            "link-properties-timeout":t("BlueZ did not answer the device-property checks.","BlueZ beantwortet Geräteabfragen nicht."),
            "link-timeout":t("Bluetooth link was not established within 60 seconds.","Bluetooth-Verbindung kam nicht innerhalb von 60 Sekunden zustande."),
            "link-lost":t("Garmin Bluetooth link disconnected or unpaired.","Garmin-Bluetooth-Verbindung getrennt oder Kopplung aufgehoben."),
            "registration-rejected":t("Garmin application registration rejected.","Garmin-Anwendungsregistrierung abgelehnt."),
            "busy-watch":t("Garmin application session busy.","Garmin-Anwendungsverbindung belegt."),
            "authentication":t("Additional Garmin authentication is required.","Weitere Garmin-Authentifizierung nötig."),
            "service-timeout":t("Bluetooth service discovery timed out.","Zeitüberschreitung bei der Bluetooth-Dienstsuche."),
            "bluetooth-error":t("Bluetooth connection or transfer failed.","Bluetooth-Verbindung oder Übertragung fehlgeschlagen."),
            "missing-dependency":t("Python Bluetooth dependencies unavailable; reinstall the complete ZIP.","Python-Bluetooth-Abhängigkeiten fehlen; vollständiges ZIP neu installieren."),
            "gpx-running":t("GPX Bluetooth transfer running","GPX-Bluetooth-Übertragung läuft"),
            "limit":t("Transfer limit reached; already copied files are retained.","Übertragungslimit erreicht; bereits kopierte Dateien bleiben erhalten."),
            "bad-size":t("Unexpected Bluetooth file size.","Unerwartete Bluetooth-Dateigröße."),
            "bad-directory":t("Invalid Garmin file directory.","Ungültiges Garmin-Dateiverzeichnis."),
            "bad-transfer":t("Incomplete or corrupt Bluetooth transfer.","Unvollständige oder beschädigte Bluetooth-Übertragung."),
            "timeout":t("Bluetooth transfer timed out; completed files retained.","Zeitüberschreitung; fertige Dateien bleiben erhalten.")
        }
        return labels[code] || gpxMessage(code)
    }
    function sendGpxBle(mode,device) {
        if(gpxBleRequesting) return
        gpxBleRequesting=true
        py.call("mobile.request_gpx_ble",[mode,device],function(result) {
            gpxBleRequesting=false
            errorText=result.ok?"":gpxBleMessage(result.error)
            poll()
        })
    }
    function selectGpxBle(job,device) {
        if(gpxBleRequesting) return
        gpxBleRequesting=true
        py.call("mobile.select_gpx_ble",[job,device],function(result) {
            gpxBleRequesting=false
            errorText=result.ok?"":gpxBleMessage(result.error)
            poll()
        })
    }
    function bleMessage(code) {
        var m={
            "gpx-running":t("GPX Bluetooth transfer running","GPX-Bluetooth-Übertragung läuft"),
            "helper-offline":t("Bluetooth helper offline","Bluetooth-Dienst offline"),
            "missing-dependency":t("Python D-Bus / GLib missing","Python D-Bus / GLib fehlt"),
            "bluetooth-off":t("Bluetooth switched off","Bluetooth ausgeschaltet"),
            "no-watch":t("No paired Garmin watch found","Keine gekoppelte Garmin-Uhr gefunden"),
             "explore-not-supported":t("ExploreSync protocol version not supported","ExploreSync-Protokollversion nicht unterstützt"),
            "explore-rejected":t("Watch declined ExploreSync","Uhr hat ExploreSync abgelehnt"),
            "explore-no-response":t("No ExploreSync response","Keine ExploreSync-Antwort"),
            "explore-limit":t("ExploreSync safety limit reached","ExploreSync-Sicherheitsgrenze erreicht"),
            "no-activity-exposed":t("No recorded activities exposed in legacy catalogs","Keine aufgezeichneten Aktivitäten in Legacy-Katalogen gemeldet"),
            "no-files":t("No compatible FIT files returned","Keine kompatiblen FIT-Dateien empfangen"),
            "no-files-imported":t("No files could be imported","Keine Dateien konnten importiert werden"),
            "link-timeout":t("Bluetooth link timed out","Bluetooth-Verbindung abgelaufen"),
            "link-lost":t("Bluetooth link lost","Bluetooth-Verbindung verloren"),
            "link-properties-timeout":t("Bluetooth device properties unavailable","Bluetooth-Geräteeigenschaften nicht verfügbar"),
            "registration-rejected":t("Garmin registration rejected","Garmin-Registrierung abgelehnt"),
            "ready":t("Choose a paired watch","Gekoppelte Uhr auswählen"),
            "connecting":t("Connecting over Bluetooth…","Bluetooth-Verbindung wird aufgebaut…"),
            "reading":t("Reading FIT directory…","FIT-Verzeichnis wird gelesen…"),
            "importing":t("Downloading activities and health files…","Aktivitäten und Gesundheitsdaten werden geladen…"),
            "done":t("Bluetooth sync complete","Bluetooth-Sync beendet"),
            "health-only":t("Health sync complete · no recorded activities","Gesundheitsdaten synchronisiert · keine aufgezeichneten Aktivitäten"),
            "authentication":t("Additional Garmin authentication required","Weitere Garmin-Authentifizierung nötig"),
            "unsupported-protocol":t("This watch protocol is not supported yet","Dieses Uhr-Protokoll wird noch nicht unterstützt"),
            "busy-watch":t("Watch already in use by another client","Uhr wird von einem anderen Client verwendet"),
            "not-paired":t("Pair the watch in system settings","Uhr in den Systemeinstellungen koppeln"),
            "service-timeout":t("Bluetooth services unavailable","Bluetooth-Dienste nicht verfügbar"),
            "timeout":t("Watch did not respond","Uhr antwortet nicht"),
            "download-rejected":t("Watch declined the download","Uhr hat den Download abgelehnt"),
            "bad-size":t("Invalid transfer size","Ungültige Übertragungsgröße"),
            "bad-transfer":t("Transfer integrity check failed","Übertragungsprüfung fehlgeschlagen"),
            "bad-frame":t("Invalid protocol frame","Ungültiger Protokollrahmen"),
            "bad-directory":t("Invalid watch file directory","Ungültiges Uhr-Dateiverzeichnis"),
            "bluetooth-error":t("Check Bluetooth, pairing and helper access","Bluetooth, Kopplung und Dienstzugriff prüfen")
        }
        return m[code] || message(code)
    }
    function summary(r) {
        var a=[]
        if(present(r.metres)) a.push(distance(r.metres))
        if(present(r.seconds)) a.push(clock(r.seconds))
        if(present(r.up)) a.push("↑ "+heightText(r.up))
        return a.join("   ·   ")
    }
    function healthValue(v) {
        return v===Math.round(v)?String(v):Number(v).toFixed(1)
    }
    function healthUnit(m) {
        return m.unit==="breaths/min"?t("breaths/min","Atemzüge/min"):m.unit==="steps"?t("steps","Schritte"):m.unit==="floors"?t("floors","Etagen"):m.unit==="years"?t("years","Jahre"):m.unit==="load"?t("load","Belastung"):m.unit
    }
    function metricValue(m) {
        var v=m.measured||{}, result=[]
        if(present(v.latest)) result.push(t("Latest","Letzter Wert")+" "+healthValue(v.latest)+" "+healthUnit(m))
        if(present(v.recorded)) result.push(healthValue(v.recorded)+" "+healthUnit(m))
        if(present(v.average)) result.push(t("Average","Mittelwert")+" "+healthValue(v.average)+" "+healthUnit(m))
        else if(present(v.sample_average)) result.push(t("Sample mean","Messwertmittel")+" "+healthValue(v.sample_average)+" "+healthUnit(m))
        if(present(v.minimum)) result.push(t("Min.","Min.")+" "+healthValue(v.minimum))
        if(present(v.maximum)) result.push(t("Max.","Max.")+" "+healthValue(v.maximum))
        return result.join("   ·   ")
    }
    function trackingNumber(m,v) {
        if(m.key==="walking_distance") {
            // Keep a small non-zero walking distance distinguishable from zero.
            return Number(v).toFixed(v>0 && v<0.01?5:2)
        }
        return periodNumber(v)
    }
    function floorExplanation(z) {
        var note=t("Estimate from daily ascent (3 m per floor), not watch floor count.","Schätzung aus Tagesaufstieg (3 m je Etage), kein Etagenzähler der Uhr.")
        if(present(z.ascent_m)) note+="\n"+t("Recorded ascent","Erfasster Aufstieg")+" "+Number(z.ascent_m*(imperial?3.28084:1)).toFixed(3)+(imperial?" ft":" m")
        return note
    }
    function isCalorie(key) {
        return ["calories","active_calories","resting_calories"].indexOf(key)>=0
    }
    function calorieTitle(m,z,period) {
        if(period && z.derived_days>0 && z.direct_days>0)
            return t("Recorded + calculated total","Erfasste + berechnete Summe")
        var calculated=period?z.derived_days>0:m.derived
        if(calculated)
            return !period && m.partial?t("Calculated subtotal","Berechnete Teilsumme"):t("Calculated total","Berechnete Summe")
        return !period && m.partial?t("Recorded subtotal","Erfasste Teilsumme"):t("Recorded total","Erfasste Summe")
    }
    function calorieDays(n) { return n+" "+(n===1?t("day","Tag"):t("days","Tage")) }
    function matchedCalories(z,period) {
        if(!present(z.paired_total) || !present(z.paired_active) || !present(z.paired_resting)) return ""
        var text=t("Matched total − active","Passend: Gesamt − aktiv")
        if(period) text+=" ("+calorieDays(z.matched_days)+")"
        return text+": "+periodNumber(z.paired_total)+" − "+periodNumber(z.paired_active)+" = "+periodNumber(z.paired_resting)+" kcal"
    }
    function counterText(m) {
        var v=m.measured||{}, text=(isCalorie(m.key)?calorieTitle(m,v,false):m.estimated?t("Estimated total","Geschätzte Summe"):t("Recorded total","Erfasste Summe"))+" "+trackingNumber(m,v.recorded)+" "+healthUnit(m)
        if(m.estimated) text+="\n"+floorExplanation(v)
        if(isCalorie(m.key)) {
            if(m.key==="resting_calories") {
                var matched=matchedCalories(v,false)
                if(matched) text+="\n"+matched
            }
            if(m.calorie_source==="snapshot")
                text+="\n"+t("Local TrueUp snapshot","Lokaler TrueUp-Datensatz")+(m.derived?" · "+t("calculated","berechnet"):"")
            if(m.key==="resting_calories" && m.partial)
                text+="\n"+t("Only compatible recordings included","Nur passende Aufzeichnungen berücksichtigt")
        }
        if(m.key==="walking_distance") text+="\n"+t("Walking only · excludes running and cycling","Nur Gehen · ohne Laufen und Radfahren")
        if(m.key==="intensity_minutes")
            text+="\n"+t("Moderate","Moderat")+" "+m.moderate+" min · "+t("Vigorous","Intensiv")+" "+m.vigorous+" min × 2"
        if(m.through) text+="\n"+t("Through","Bis")+" "+Qt.formatDateTime(new Date(m.through*1000),"dd.MM. HH:mm")
        if(m.partial) text+=" · "+t("Partial counter","Unvollständiger Zähler")
        return text
    }
    function localDay() { return Qt.formatDate(new Date(),"yyyy-MM-dd") }
    // A user selection breaks the binding of calendarDay to currentDay.
    // On a real local-date change, reset both to today, once (not every poll).
    function refreshCurrentDay() {
        var day=localDay()
        if(day===currentDay) return
        currentDay=day
        calendarDay=day
        // The daily Health detail follows the same rollover as Calendar.
        // Leave snapshots, statistics and measurement editors alone.
        if(dailyHealthVisible()) loadDay(day,false)
    }
    function dailyHealthVisible() {
        return page===4 && healthMode==="daily" && !!healthDay && !selected
    }
    function refreshVisibleHealth() {
        // Recompute the rolling six-hour plot from the cached observations.
        // No watch sync, FIT rescan or overlapping request is initiated here.
        if(ready && !busy && !dayPending && dailyHealthVisible() && healthDay===currentDay && !feed.moving)
            loadDay(healthDay,false)
    }
    function fitDate(stamp) {
        return stamp?Qt.formatDateTime(new Date(stamp*1000),"dd.MM.yyyy · HH:mm"):t("Unknown date","Unbekanntes Datum")
    }
    function dateText(day) {
        var p=day.split("-")
        return p.length===3?(de?p[2]+"."+p[1]+"."+p[0]:day):day
    }
    function shiftDay(day,delta) {
        var p=day.split("-")
        return new Date(Date.UTC(Number(p[0]),Number(p[1])-1,Number(p[2])+delta)).toISOString().slice(0,10)
    }
    function durationText(s) {
        var n=Math.round(s/60)
        return Math.floor(n/60)+" h "+("0"+n%60).slice(-2)+" min"
    }
    function loadDay(day,scroll) {
        var changed=day!==healthDay
        page=4; healthMode="daily"; selected=null; healthDay=day
        // A background data refresh must not restore yesterday after midnight.
        if(fromCalendar && scroll!==false) calendarDay=day
        if(scroll!==false || changed) dayStats={loading:true}
        if(scroll!==false) feed.positionViewAtBeginning()
        var token=++dayRequest
        dayPending=true
        py.call("mobile.daily_health",[day],function(result) {
            if(dayRequest!==token) return
            dayPending=false
            if(page===4 && healthMode==="daily" && healthDay===day && JSON.stringify(dayStats)!==JSON.stringify(result))
                dayStats=result
        })
    }
    function loadPeriod(mode,anchor,scroll) {
        page=6; selected=null; fromCalendar=false; dayRequest++
        periodMode=mode; periodAnchor=anchor||currentDay
        if(scroll!==false) { periodData={loading:true}; feed.positionViewAtBeginning() }
        var token=++periodRequest
        py.call("mobile.period_stats",[periodMode,periodAnchor],function(result) {
            if(page===6 && periodRequest===token) periodData=result
        })
    }
    function openScale(kind) {
        var target=kind==="bpm"?8:7
        go(target)
        scaleSelection=null; scaleSources={loading:true}
        var token=++scaleRequest
        py.call(target===8?"mobile.bpm_sources":"mobile.scale_sources",[],function(result) {
            if(page===target && scaleRequest===token) { scaleSources=result; refresh() }
        })
    }
    function loadScale(source,days) {
        scaleSelection=source; scaleDays=days; scaleResult={loading:true}
        feed.positionViewAtBeginning()
        var token=++scaleRequest, target=page
        py.call(target===8?"mobile.bpm_detail":"mobile.scale_detail",[source.file,source.profile,days],function(result) {
            if(page===target && scaleRequest===token) scaleResult=result
        })
    }
    function openStatistics(day) {
        periodOrigin=page
        loadPeriod(periodMode,day||currentDay)
    }
    function periodCaption() {
        var p=periodData||{}
        if(p.start && p.end) return p.mode==="year"?p.start.slice(0,4):dateText(p.start)+" – "+dateText(p.end)
        return p.error?t("Unavailable","Nicht verfügbar"):t("Loading…","Lade…")
    }
    function periodMetric(m) {
        // Preserve the actual stored data; convert display units only.
        var factor=1, unit=m.unit, result={}, key
        if(imperial && unit==="km") {factor=0.621371;unit="mi"}
        if(imperial && unit==="m" && m.key==="ascent") {factor=3.28084;unit="ft"}
        if(factor===1) return m
        for(key in m) result[key]=m[key]
        result.unit=unit
        result.points=(m.points||[]).map(function(p){return [p[0],p[1]*factor]})
        if(m.range) result.range=m.range.map(function(v){return v*factor})
        if(m.ranges) result.ranges=m.ranges.map(function(p){return [p[0],p[1]*factor,p[2]*factor]})
        result.measured={}
        for(key in m.measured) result.measured[key]=["recorded","total","mean","minimum","maximum"].indexOf(key)>=0?m.measured[key]*factor:m.measured[key]
        return result
    }
    function periodNumber(v) {
        if(Math.round(v)===v) return String(v)
        return Number(v).toFixed(Math.abs(v)<1?2:1)
    }
    function fitnessText(m,days) {
        var z=m.measured||{}, suffix=" "+healthUnit(m)
        var text=t("Latest recorded","Zuletzt erfasst")+" "+healthValue(z.latest)+suffix+" · "+dateText(z.latest_day)
        if(typeof days==="number") {
            text+="\n"+z.days+"/"+days+" "+t("recorded days","Tage mit Messwerten")
            if(present(z.change)) text+=" · "+t("Change","Änderung")+" "+(z.change>0?"+":"")+healthValue(z.change)+suffix
        } else {
            if(z.latest_day!==healthDay)
                text+="\n"+t("Earlier reading · no measurement on this day","Älterer Wert · keine Messung an diesem Tag")
            if((m.points||[]).length)
                text+="\n"+t("Last 30 days · recorded updates only","Letzte 30 Tage · nur erfasste Aktualisierungen")
            else
                text+="\n"+t("No updates in the last 30 days","Keine Aktualisierungen in den letzten 30 Tagen")
        }
        return text
    }
    function isBreathing(key) {
        return key==="respiration" || key==="spo2"
    }
    function breathingText(m,days) {
        var z=m.measured||{}, unit=" "+healthUnit(m)
        if(typeof days==="number") {
            var text=z.days+"/"+days+" "+t("recorded days","Tage mit Messwerten")
            if(present(z.mean)) text+=" · "+t("Mean","Mittelwert")+" "+healthValue(z.mean)+unit
            if(present(z.minimum) && present(z.maximum))
                text+="\n"+t("Range of daily means","Spanne der Tagesmittel")+" "+healthValue(z.minimum)+"–"+healthValue(z.maximum)+unit
            if(present(z.sample_count))
                text+="\n"+z.sample_count+" "+t("samples","Messwerte")+" · "+t("Sample range","Messwertspanne")+" "+healthValue(z.sample_minimum)+"–"+healthValue(z.sample_maximum)+unit
            return text
        }
        var body=t("Sample mean","Messwertmittel")+" "+healthValue(z.sample_average)+unit
        body+=" · "+t("Range","Spanne")+" "+healthValue(z.minimum)+"–"+healthValue(z.maximum)+unit
        body+="\n"+t("Latest","Letzter Wert")+" "+healthValue(z.latest)+unit
        if(present(z.latest_stamp)) body+=" · "+Qt.formatDateTime(new Date(z.latest_stamp*1000),"HH:mm")
        if(present(z.sample_count)) body+=" · "+z.sample_count+" "+t("samples","Messwerte")
        return body
    }
    function trainingText(m,days) {
        var z=m.measured||{}, period=typeof days==="number", value=""
        if(m.key==="training_status") {
            value=(de?z.latest_de:z.latest_en)+" ("+t("code","Code")+" "+z.latest_code+")"
        } else if(m.key==="recovery_time") {
            value=durationText(z.latest*3600)
        } else if(m.key==="training_readiness") {
            value=healthValue(z.latest)+"/100 · "+(de?z.band_de:z.band_en)
        } else {
            value=healthValue(z.latest)
        }
        var body=t("Latest recorded","Zuletzt erfasst")+" "+value+" · "+dateText(z.latest_day)
        if(!period && present(z.latest_stamp)) body+=" · "+Qt.formatDateTime(new Date(z.latest_stamp*1000),"HH:mm")
        if(!period && z.latest_day!==healthDay)
            body+="\n"+t("Earlier recording · not a current reading","Ältere Aufzeichnung · kein aktueller Wert")
        if(period) {
            body+="\n"+z.days+"/"+days+" "+t("recorded days","Tage mit Messwerten")
            if(m.key==="training_status") {
                var labels=m.categories||[],counts=z.counts||[],bits=[]
                for(var j=0;j<labels.length;j++) if(counts[j])
                    bits.push((de?labels[j].de:labels[j].en)+": "+counts[j])
                if(bits.length) body+="\n"+bits.join(" · ")
            } else if(m.key==="training_readiness") {
                if(present(z.mean)) body+=" · "+t("Mean of latest daily scores","Mittel der letzten Tageswerte")+" "+healthValue(z.mean)+"/100"
                if(present(z.minimum) && present(z.maximum))
                    body+="\n"+t("Range of latest daily scores","Spanne der letzten Tageswerte")+" "+healthValue(z.minimum)+"–"+healthValue(z.maximum)+"/100"
                if(m.granularity==="month") body+="\n"+t("Monthly means · whiskers show range of daily scores","Monatsmittel · Striche zeigen die Spanne der Tageswerte")
            } else if(present(z.minimum) && present(z.maximum)) {
                var range=m.key==="recovery_time"?durationText(z.minimum*3600)+" – "+durationText(z.maximum*3600):healthValue(z.minimum)+"–"+healthValue(z.maximum)
                body+="\n"+t("Range of recorded daily values","Spanne erfasster Tageswerte")+" "+range
            }
        } else if((m.points||[]).length) {
            body+="\n"+t("Last 30 days · latest recorded per day","Letzte 30 Tage · letzter erfasster Tageswert")
        } else {
            body+="\n"+t("No updates in the last 30 days","Keine Aktualisierungen in den letzten 30 Tagen")
        }
        if(m.key==="training_readiness") {
            if(!period && z.updates_today)
                body+="\n"+z.updates_today+" "+t("recorded updates on this day","erfasste Aktualisierungen an diesem Tag")+
                    " · "+t("Range","Spanne")+" "+z.today_minimum+"–"+z.today_maximum+"/100"
            body+="\n"+t("Level based on Garmin's published score bands; recorded score only.","Stufe nach veröffentlichten Garmin-Wertbereichen; nur erfasster Wert.")
        }
        if(m.key==="recovery_time") body+="\n"+t("Estimate at recording time, not a live countdown.","Schätzung zum Aufzeichnungszeitpunkt, kein Live-Countdown.")
        if(z.provisional || z.provisional_days)
            body+="\n"+t("* Status label based on an unverified FIT code mapping.","* Statusbezeichnung basiert auf nicht bestätigter FIT-Code-Zuordnung.")
        return body
    }
    function periodMetricText(m,days) {
        var z=m.measured||{}, unit=m.unit==="count"?"":m.unit==="days"?t("days","Tage"):healthUnit(m), suffix=unit?" "+unit:""
        if(m.fitness_trend) return fitnessText(m,days)
        if(m.training_trend) return trainingText(m,days)
        if(isBreathing(m.key) || m.key==="solar_intensity") return breathingText(m,days)
        if(m.health_total) {
            var text=(isCalorie(m.key)?calorieTitle(m,z,true):m.estimated?t("Estimated total","Geschätzte Summe"):t("Recorded total","Erfasste Summe"))+" "+trackingNumber(m,z.total)+suffix
            text+="\n"+z.days+"/"+days+" "+t("recorded days","Tage mit Messwerten")
            if(present(z.mean)) text+=" · "+t("Daily mean","Tagesmittel")+" "+trackingNumber(m,z.mean)+suffix
            if(m.estimated) text+="\n"+floorExplanation(z)
            if(isCalorie(m.key) && present(z.derived_days)) {
                if(z.derived_days || m.key==="resting_calories")
                    text+="\n"+t("Recorded","Erfasst")+": "+calorieDays(z.direct_days)+" · "+t("Calculated","Berechnet")+": "+calorieDays(z.derived_days)
                if(m.key==="resting_calories") {
                    if(z.snapshot_days) text+="\n"+t("Local snapshots","Lokale Datensätze")+": "+calorieDays(z.snapshot_days)
                    var matched=matchedCalories(z,true)
                    if(matched) text+="\n"+matched
                }
            }
            if(m.key==="walking_distance") text+="\n"+t("Walking only · excludes running and cycling","Nur Gehen · ohne Laufen und Radfahren")
            if(m.key==="intensity_minutes")
                text+="\n"+t("Moderate","Moderat")+" "+z.moderate+" min · "+t("Vigorous","Intensiv")+" "+z.vigorous+" min × 2"
            if((m.partial||[]).length) text+="\n"+t("Lighter bars: partial totals","Hellere Balken: Teilsummen")
            return text
        }
        if(m.mode==="bar") {
            var text=t("Total","Gesamt")+" "+periodNumber(z.total)+suffix
            if(present(z.known) && z.known<z.count)
                text+=" · "+z.known+"/"+z.count+" "+t("activities with value","Aktivitäten mit Messwert")
            if((m.partial||[]).length) text+="\n"+t("Lighter bars: partial totals","Hellere Balken: Teilsummen")
            return text
        }
        var text=(z.days||0)+"/"+days+" "+t("recorded days","Tage mit Messwerten")
        if(m.mode==="status" || m.mode==="status_months") {
            var labels=m.categories||[], counts=z.counts||[], bits=[]
            for(var k=0;k<labels.length;k++) if(counts[k])
                bits.push((de?labels[k].de:labels[k].en)+": "+counts[k])
            return text+(bits.length?"\n"+bits.join(" · "):"")
        }
        if(present(z.mean)) text+=" · "+t("Mean","Mittelwert")+" "+periodNumber(z.mean)+suffix
        if(present(z.minimum) && present(z.maximum))
            text+="\n"+t("Daily value range","Spanne der Tageswerte")+" "+periodNumber(z.minimum)+"–"+periodNumber(z.maximum)+suffix
        if(m.key==="sleep_hours") text+="\n"+t("Recorded light + deep + REM; partial stages may undercount.","Aufgezeichnete Leicht-, Tief- und REM-Phasen; unvollständige Phasen können die Dauer unterschätzen.")
        return text
    }
    function snapshotPreview(row) {
        var bits=[], metrics=row.metrics||[]
        for(var i=0;i<metrics.length;i++) {
            var m=metrics[i], v=m.measured||{}
            var n=present(v.average)?v.average:present(v.recorded)?v.recorded:v.sample_average
            if(present(n) && ["heart_rate","spo2","respiration","stress","rmssd"].indexOf(m.key)>=0)
                bits.push(healthValue(n)+" "+healthUnit(m))
        }
        return bits.slice(0,4).join("  ·  ")||t("Open recording","Aufzeichnung öffnen")
    }
    function pdfErrorMessage(error) {
        var messages={
            offline:t("Report helper offline. Install the complete release ZIP or restart openexpress-report.service.","Berichtsdienst offline. Vollständiges Release-ZIP installieren oder openexpress-report.service neu starten."),
            busy:t("Another PDF export is running.","Ein anderer PDF-Export läuft."),
            invalid:t("Invalid report date or period.","Ungültiges Berichtsdatum oder Zeitraum."),
            expired:t("Export request expired. Please try again.","Exportanfrage abgelaufen. Bitte erneut versuchen."),
            interrupted:t("Export interrupted by helper restart.","Export durch Neustart des Dienstes unterbrochen."),
            write:t("Cannot save PDF in Downloads. Check free space and folder access.","PDF kann nicht in Downloads gespeichert werden. Speicherplatz und Ordnerzugriff prüfen."),
            generate:t("Could not generate the report from local data.","Bericht konnte nicht aus lokalen Daten erstellt werden.")
        }
        return messages[error]||t("PDF export failed.","PDF-Export fehlgeschlagen.")
    }
    function exportReport(mode,anchor) {
        if(pdfRequesting) return
        pdfRequesting=true; pdfFeedback={}
        py.call("mobile.request_report",[mode,anchor,de],function(result) {
            pdfRequesting=false
            pdfFeedback=result&&result.ok?result:{code:"error",error:result?result.error:"generate"}
            poll()
        })
    }
    function exportDiagnostics() {
        if(diagnosticRequesting)return
        diagnosticRequesting=true
        diagnosticFeedback={}
        py.call("mobile.request_diagnostics",[],function(result) {
            diagnosticRequesting=false
            diagnosticFeedback=result&&result.ok?result:{code:"error",error:result?result.error:"generate"}
            poll()
        })
    }
    function openArchive(row) {
        archiveSelected=row
        archiveRaw=false
        archiveResult={loading:true}
        var token=++archiveRequest
        py.call("mobile.archive_detail",[row.id],function(result) {
            if(page===10 && archiveRequest===token) archiveResult=result||{error:true}
        })
        feed.positionViewAtBeginning()
    }
    function manualLabel(kind) {
        return kind==="scale"?t("Weight","Gewicht"):kind==="bpm"?t("Blood pressure","Blutdruck"):t("Pulse","Puls")
    }
    function manualErrorMessage(code) {
        var messages={
            "invalid-date":t("Enter a valid date (YYYY-MM-DD, 1989–2199).","Gültiges Datum eingeben (JJJJ-MM-TT, 1989–2199)."),
            "invalid-time":t("Enter a valid time (HH:MM or HH:MM:SS).","Gültige Uhrzeit eingeben (HH:MM oder HH:MM:SS)."),
            "invalid-weight":t("Enter a positive weight in kg, using up to three decimal places.","Positives Gewicht in kg mit bis zu drei Nachkommastellen eingeben."),
            "invalid-pressure":t("Enter both pressure values as positive whole numbers; systolic must not be lower than diastolic.","Beide Blutdruckwerte als positive Ganzzahlen eingeben; systolisch darf nicht kleiner als diastolisch sein."),
            "invalid-pulse":t("Enter a whole pulse value from 1 to 254 bpm.","Puls als Ganzzahl von 1 bis 254 bpm eingeben."),
            "duplicate":t("This exact measurement is already saved.","Dieser identische Messwert ist bereits gespeichert."),
            "stale":t("Entry has changed. Cancel and reopen it.","Eintrag wurde geändert. Abbrechen und erneut öffnen."),
            "limit":t("Manual entry storage limit reached.","Speicherlimit für manuelle Messwerte erreicht.")
        }
        return messages[code]||t("Measurement could not be saved.","Messwert konnte nicht gespeichert werden.")
    }
    function openManual(day) {
        page=9; selected=null; fromCalendar=false; manualDay=day||localDay()
        manualDraft=null; manualError=""; manualData={loading:true}
        var request=++manualRequest
        feed.positionViewAtBeginning()
        py.call("mobile.manual_entries",[manualDay],function(result){
            if(page===9 && request===manualRequest) manualData=result
        })
    }
    function beginManual(kind,existing) {
        manualRequest++; manualError=""
        manualDraft=existing||{kind:kind,date:manualDay||localDay(),time:Qt.formatTime(new Date(),"HH:mm"),values:{}}
    }
    function cancelManual() { if(!manualBusy) openManual(manualDay) }
    function saveManual(fields) {
        if(!manualDraft || manualBusy) return
        manualBusy=true; manualError=""
        var entry=manualDraft
        py.call("mobile.manual_save",[entry.kind,fields.date,fields.time,fields,entry.id||null,present(entry.version)?entry.version:null],function(result){
            manualBusy=false
            if(result && result.ok) {openManual(result.entry.date);refresh()}
            else manualError=manualErrorMessage(result?result.error:"")
        })
    }
    function deleteManual() {
        if(!manualDraft || !manualDraft.id || manualBusy) return
        manualBusy=true;manualError=""
        py.call("mobile.manual_delete",[manualDraft.id,manualDraft.version],function(result){
            manualBusy=false
            if(result && result.ok) {openManual(result.day);refresh()}
            else manualError=manualErrorMessage(result?result.error:"")
        })
    }
    function scaleHealthDates() {
        var dates=(dataSet.wellness_days||[]).concat(dataSet.scale_days||[],dataSet.bpm_days||[],dataSet.manual_pulse_days||[])
        return dates.filter(function(day,i){return dates.indexOf(day)===i}).sort().reverse()
    }
    function scaleValue(v) { return String(Math.round(Number(v)*100)/100) }
    function scaleCalendarText(values) {
        var fields=[["weight","Weight","Gewicht","kg"],["bmi","BMI","BMI","kg/m²"],
                    ["fat","Body fat","Körperfett","%"],["water","Body water","Körperwasser","%"],
                    ["muscle","Muscle mass","Muskelmasse","kg"],["bone","Bone mass","Knochenmasse","kg"]]
        var result=[]
        for(var i=0;i<fields.length;i++) {
            var f=fields[i]
            if(present(values[f[0]])) result.push((de?f[2]:f[1])+" "+scaleValue(values[f[0]])+" "+f[3])
        }
        return result.join(" · ")
    }
    function scaleMetricText(m,days,annual) {
        var z=m.measured||{}, unit=" "+m.unit
        var latest=z.latest_stamp||z.date||""
        var text=(z.latest_tied?t("Multiple readings at the latest time","Mehrere Messungen zur letzten Uhrzeit"):t("Latest recorded","Zuletzt erfasst")+" "+scaleValue(z.latest)+unit)+" · "+latest.replace("T"," ")
        if(present(z.days)) {
            text+="\n"+z.days+"/"+days+" "+t("recorded days","Tage mit Messwerten")
            if(present(z.mean)) text+=" · "+t("Daily mean","Tagesmittel")+" "+scaleValue(z.mean)+unit
            if(present(z.change)) text+="\n"+t("Change","Änderung")+" "+(z.change>0?"+":"")+scaleValue(z.change)+unit
            if(present(z.minimum) && present(z.maximum)) text+=" · "+t("Daily value range","Spanne der Tageswerte")+" "+scaleValue(z.minimum)+"–"+scaleValue(z.maximum)+unit
        } else {
            text+="\n"+z.count+" "+t("measurements","Messungen")
            if(z.count>1) text+=" · "+t("Measured range","Messwertspanne")+" "+scaleValue(z.minimum)+"–"+scaleValue(z.maximum)+unit
        }
        return text
    }
    function bpText(values) {
        if(values.tied) return t("Multiple readings at the latest time","Mehrere Messungen zur letzten Uhrzeit")
        if(!present(values.systolic) || !present(values.diastolic)) return ""
        var text=scaleValue(values.systolic)+"/"+scaleValue(values.diastolic)+" mmHg"
        if(present(values.pulse)) text+=" · "+t("Pulse","Puls")+" "+scaleValue(values.pulse)+" bpm"
        return text
    }
    function bpSummary(z,days) {
        var stamp=(z.latest_stamp||"").replace("T"," ")
        var text=z.latest_tied?t("Multiple readings at the latest time","Mehrere Messungen zur letzten Uhrzeit")+" · "+stamp:
            t("Latest recorded","Zuletzt erfasst")+" "+bpText({systolic:z.latest_systolic,diastolic:z.latest_diastolic,pulse:z.latest_pulse})+" · "+stamp
        text+="\n"+t("Mean","Mittelwert")+" "+scaleValue(z.mean_systolic)+"/"+scaleValue(z.mean_diastolic)+" mmHg"
        if(present(z.days)) text+=" · "+z.days+"/"+days+" "+t("recorded days","Tage mit Messwerten")
        text+="\n"+t("Recorded range (systolic / diastolic)","Erfasste Spanne (systolisch / diastolisch)")+" "+scaleValue(z.min_systolic)+"–"+scaleValue(z.max_systolic)+" / "+scaleValue(z.min_diastolic)+"–"+scaleValue(z.max_diastolic)+" mmHg"
        return text
    }
    function searchText(value) {
        var str=String(value===undefined || value===null?"":value).toLowerCase()
        // QT 5 engines support the German replacements even if normalize is absent.
        if(typeof str.normalize==="function") str=str.normalize("NFD").replace(/[\u0300-\u036f]/g,"")
        return str.replace(/ä/g,"a").replace(/ö/g,"o").replace(/ü/g,"u").replace(/ß/g,"ss")
    }
    function searchMatches(value,terms) {
        var hay=searchText(value)
        return terms.every(function(term){return hay.indexOf(term)!==-1})
    }
    function filterSearchRows(rows,query) {
        var needle=searchText(query).trim()
        // Hidden detail metadata is used for searching, not passed to list delegates.
        function view(row,excerpt) {
            if(!row.searchDetails) return row
            var copy=Object.assign({},row)
            delete copy.searchDetails
            if(excerpt && excerpt.length) copy.body+=(copy.body?"\n":"")+excerpt.join("\n")
            return copy
        }
        if(!needle) return rows.map(function(row){return view(row)})
        var terms=needle.split(/\s+/), keep={}, previews={}, group=-1, section=-1
        for(var i=0;i<rows.length;i++) {
            var row=rows[i]
            if(row.kind==="group") {group=i; section=-1; continue}
            if(row.kind==="section") {section=i; continue}
            var context=(group>=0?rows[group].heading+" ":"")+(section>=0?rows[section].heading+" ":"")
            var shown=context+row.heading+" "+row.body
            var details=row.searchDetails||[]
            var visibleMatch=searchMatches(shown,terms)
            if(!visibleMatch && !searchMatches(shown+" "+details.join(" "),terms)) continue
            keep[i]=true
            if(group>=0) keep[group]=true
            if(section>=0) keep[section]=true
            if(!visibleMatch) {
                // Show excerpts of already available collapsed diagnostics. Tapping the
                // original card still expands the complete detail; raw FIT remains opt-in.
                var missing=terms.filter(function(term){return !searchMatches(shown,[term])})
                previews[i]=details.filter(function(line){
                    return missing.some(function(term){return searchMatches(line,[term])})
                })
            }
        }
        var result=[]
        for(i=0;i<rows.length;i++) if(keep[i]) result.push(view(rows[i],previews[i]))
        if(!result.length) result.push({key:"search-no-results",heading:t("No matching results","Keine passenden Ergebnisse"),body:t("Try another keyword or clear the search.","Anderen Suchbegriff eingeben oder Suche löschen."),action:"",kind:""})
        return result
    }
    function setSearchQuery(value) {
        if(!searchVisible || value===activeSearch) return
        if(page===2) deviceSearch=value
        else if(page===3) settingsSearch=value
        else if(page===10) archiveSearch=value
        feed.cancelFlick()
        // The Devices tab uses stable rows; make the new first match visible
        // after reconciliation rather than restoring the scroll of the old search.
        Qt.callLater(function(){
            if(page===2) syncDeviceRows()
            feed.positionViewAtBeginning()
        })
    }
    function deviceGroup(name,group,gps) {
        if(gps || group==="gps") return "gps"
        if(group==="bpm" || group==="scale" || group==="watch") return group
        name=String(name||"").toLowerCase()
        if(/gpsmap/.test(name)) return "gps"
        if(/index\s*bpm|blood\s*pressure/.test(name)) return "bpm"
        if(/\bindex\b|\bscale\b/.test(name)) return "scale"
        return "watch"
    }
    function reconcileDeviceRows(model,rows) {
        var wanted={}
        for(var i=0;i<rows.length;i++) wanted[rows[i].key]=true
        for(i=model.count-1;i>=0;i--) if(!wanted[model.get(i).rowKey]) model.remove(i)
        for(i=0;i<rows.length;i++) {
            var row=rows[i], serialized=JSON.stringify(row), found=-1
            for(var j=i;j<model.count;j++) if(model.get(j).rowKey===row.key) {found=j;break}
            if(found<0) model.insert(i,{rowKey:row.key,rowJson:serialized})
            else {
                if(found!==i) model.move(found,i,1)
                if(model.get(i).rowJson!==serialized) model.setProperty(i,"rowJson",serialized)
            }
        }
    }
    function syncDeviceRows() {
        if(page===2) syncStableRows(deviceRows)
    }
    function syncHealthRows() {
        if(dailyHealthVisible()) syncStableRows(healthRows)
    }
    function syncStableRows(model) {
        if(feed.moving) return
        var unchanged=model.count===contentRows.length
        if(unchanged) for(var k=0;k<contentRows.length;k++) if(model.get(k).rowJson!==JSON.stringify(contentRows[k])) {unchanged=false;break}
        if(unchanged) return
        var oldY=feed.contentY, atTop=oldY<=feed.originY+1, anchor="", offset=0
        var wanted={}
        for(var w=0;w<contentRows.length;w++) wanted[contentRows[w].key]=true
        if(!atTop) {
            // Stable visible row and offset, even when preceding action rows disappear.
            for(var y=oldY;y<oldY+feed.height;y+=Math.max(1,u*2)) {
                var item=feed.itemAt(feed.width/2,y)
                if(item && item.entry && wanted[item.entry.key]) {anchor=item.entry.key;offset=oldY-item.y;break}
            }
        }
        reconcileDeviceRows(model,contentRows)
        if(anchor && !atTop) {
            for(var i=0;i<model.count;i++) if(model.get(i).rowKey===anchor) {
                feed.forceLayout()
                feed.positionViewAtIndex(i,ListView.Beginning)
                // PositionViewAtIndex may clamp near the bottom; use the actual
                // delegate position when the runtime exposes itemAtIndex.
                var placed=typeof feed.itemAtIndex==="function" ? feed.itemAtIndex(i) : null
                var target=(placed?placed.y:feed.contentY)+offset
                feed.contentY=Math.max(feed.originY,Math.min(feed.originY+Math.max(0,feed.contentHeight-feed.height),target))
                break
            }
        }
    }
    function buildRows() {
        var list=[], d=dataSet, l=live, a=stats, i, r, scope=dailyHealthVisible()?healthDay:"", keys={}
        function add(title,body,action,value,kind,stableKey) {
            var row={heading:title,body:body||"",action:action||"",value:value,kind:kind||""}
            if(page===2 || dailyHealthVisible()) {
                var base=scope+"|"+(stableKey || (action?action+"|"+JSON.stringify(value):title))
                var occurrence=keys[base]||0
                keys[base]=occurrence+1
                row.key=base+"|"+occurrence
            }
            list.push(row)
        }
        function section(title) { add(title,"","","","section") }
        function deviceHeading(title) {scope=title; add(title,"","","","group")}
        function diagnosticControls() {
            var service=info.diagnostics_export||{}, p=diagnosticFeedback.code?diagnosticFeedback:service
            var working=diagnosticRequesting || service.code==="queued" || service.code==="running" || p.code==="queued" || p.code==="running"
            if(working) add(t("Exporting diagnostics…","Diagnose wird exportiert…"))
            else add(t("Export sync diagnostics","Sync-Diagnose exportieren"),t("Local JSON · file types, counts and field layouts · no FIT values or filenames","Lokale JSON-Datei · Typen, Anzahlen und Felddefinitionen · keine FIT-Werte oder Dateinamen"),"diagnostics_export")
            if(p.code==="done" && p.file) add(t("Diagnostics saved","Diagnose gespeichert"),"~/Downloads/"+p.file)
            else if(p.code==="error") add(t("Diagnostics export failed","Diagnoseexport fehlgeschlagen"),p.error==="offline"?t("Install the full ZIP to update the report helper.","Vollständige ZIP installieren, um den Berichtsdienst zu aktualisieren."):t("Check Downloads access or retry.","Zugriff auf Downloads prüfen oder erneut versuchen."))
        }
        function detailCard(title,summaryText,lines,key) {
            var expanded=!!diagnosticExpanded[key]
            add(title,summaryText+(expanded&&lines.length?"\n"+lines.join("\n"):""),lines.length?"diagnostic_expand":"",key,"",key)
            if(!expanded && lines.length) list[list.length-1].searchDetails=lines
        }
        function findings(result,key) {
            var rows=result.issues||[], archived=result.archived_candidates||[]
            var groups=result.issue_groups||[], lines=[]
            var labels={ignored:t("Expected exclusions","Erwartete Ausschlüsse"),unrecognized:t("Unrecognized valid FITs","Gültige, nicht zugeordnete FITs"),failed:t("Failed or unreadable","Fehlerhaft oder unlesbar"),archived:t("Archived supplemental FITs","Archivierte zusätzliche FITs")}
            var categoryLabels={"sport-profile":t("Sport profiles","Sportprofile"),"device-log":t("Device data","Gerätedaten"),"device-info":t("Device information","Geräteinformationen"),"metrics":t("Unmapped metrics","Nicht zugeordnete Metriken"),"records":t("Personal records","Persönliche Rekorde"),"totals":t("Totals","Summen"),"course":t("Navigation courses","Navigationsstrecken"),"workout-plan":t("Workout plans","Trainingspläne"),"lha-backup":t("LHA backup","LHA-Sicherung"),"ptd-backup":t("PTD backup","PTD-Sicherung")}
            var sums={}
            if(groups.length) for(var j=0;j<groups.length;j++){
                var g=groups[j], disposition=g.disposition
                sums[disposition]=(sums[disposition]||0)+g.count
                lines.push((labels[disposition]||disposition)+" · "+(categoryLabels[g.category]||message(g.category))+(present(g.fit_type)?" · FIT "+g.fit_type:"")+" × "+g.count)
            }
            else if(rows.length){
                // Old 0.38 summaries did not distinguish ignored from failed.
                lines.push(rows.length+" "+t("older diagnostic entries (not categorized)","ältere Diagnoseeinträge (nicht kategorisiert)"))
            }
            var head=Object.keys(sums).map(function(k){return (labels[k]||k)+": "+sums[k]}).join(" · ")
            if(lines.length) detailCard(t("File findings","Dateibefunde"),head||t("Older import report","Älterer Importbericht"),lines,key+"-groups")
            if(archived.length){
                var archiveLines=archived.slice(0,40).map(function(x){return x.file+" · "+fitDiagnostic(x)})
                detailCard(t("Supplemental FIT details","Zusätzliche FIT-Details"),archived.length+" "+t("archived references · tap for details","archivierte Referenzen · Details öffnen"),archiveLines,key+"-archived")
            }
            if(rows.length){
                // Expand at most 40 examples in the phone UI. The JSON
                // report retains a much larger bounded set of structures.
                var ordered=rows.slice().sort(function(a,b){return (a.disposition==="ignored"?1:0)-(b.disposition==="ignored"?1:0)})
                var detailLines=ordered.slice(0,40).map(function(x){return x.file+" · "+message(x.category||x.code)+(x.folder?" · "+x.folder:"")+"\n"+fitDiagnostic(x)})
                var omit=Math.max(0,rows.length-40)+(result.issues_omitted||0)
                detailCard(t("File detail examples","Dateidetail-Beispiele"),rows.length+" "+t("entries","Einträge")+(omit?" · "+omit+" "+t("not shown; export report for structures","nicht angezeigt; Strukturen per Export"):""),detailLines,key+"-files")
            }
        }
        function pdfControls(mode,anchor) {
            var service=info.report_export||{}, p=pdfFeedback.code?pdfFeedback:service
            var working=pdfRequesting || service.code==="queued" || service.code==="running" || p.code==="queued" || p.code==="running"
            if(working) add(t("Creating health PDF…","Gesundheits-PDF wird erstellt…"),t("The file will be saved locally in Downloads.","Die Datei wird lokal in Downloads gespeichert."))
            else add(t("Export health report as PDF","Gesundheitsbericht als PDF exportieren"),t("Charts and recorded values · saved locally in Downloads","Diagramme und Messwerte · lokal in Downloads gespeichert"),"pdf_report",{mode:mode,anchor:anchor})
            if(p.code==="done" && p.file) add(t("PDF saved","PDF gespeichert"),"~/Downloads/"+p.file+"\n"+t("Open with your file manager.","Im Dateimanager öffnen."))
            else if(p.code==="error") add(t("PDF export failed","PDF-Export fehlgeschlagen"),pdfErrorMessage(p.error))
            else if(!service.online && !working) add(t("Report helper offline","Berichtsdienst offline"),t("Install the complete release ZIP to enable PDF export.","Vollständiges Release-ZIP installieren, um PDF-Export zu aktivieren."))
        }
        function scaleSection(value,days,annual) {
            var r=value||{}, periods=typeof days==="number", items=periods?(r.charts||[]):(r.metrics||[])
            section(t("BODY MEASUREMENTS","KÖRPERMESSWERTE"))
            if(r.error==="limit") add(t("Scale history too large","Waagenverlauf zu groß"),t("Remove some source selections to continue.","Einige Quellauswahlen entfernen, um fortzufahren."),"scale")
            else if(!r.included && !r.manual) {
                add(r.available?t("Choose your scale reports","Eigene Waagenberichte auswählen"):t("No scale report imported","Kein Waagenbericht importiert"),
                    r.available?t("Include only measurements belonging to you.","Nur eigene Messwerte einbeziehen."):t("Import a Garmin Index weight report or FIT file.","Garmin-Index-Gewichtsbericht oder FIT-Datei importieren."),"scale")
            } else {
                if(!items.length) add(t(periods?"No scale readings in this period":"No scale readings for this day",periods?"Keine Waagenmesswerte im Zeitraum":"Keine Waagenmesswerte für diesen Tag"))
                else {
                    add(r.count+" "+t("recorded measurements","aufgezeichnete Messungen"),
                        periods?(r.days+"/"+days+" "+t("days with scale readings","Tage mit Waagenmesswerten")+". "+(annual?t("Monthly means of latest daily values; whiskers show the daily value range.","Monatsmittel der letzten Tageswerte; Striche zeigen die Spanne der Tageswerte."):t("Latest recorded value per day; gaps mean no reading.","Letzter erfasster Tageswert; Lücken bedeuten fehlende Messwerte."))):t("Actual recordings on this date; no carried-forward values.","Tatsächliche Aufzeichnungen am gewählten Datum; keine aus Vortagen übernommenen Werte."),"","","hero")
                    for(var k=0;k<items.length;k++) {
                        var m=items[k]
                        add((de?m.de:m.en)+" ("+m.unit+")",scaleMetricText(m,days,annual),"",m,periods?"period_chart":"chart")
                    }
                }
                if(r.included) add(t("Included scale sources","Einbezogene Waagenquellen"),r.included+" "+t("selected · metric units","ausgewählt · metrische Einheiten"),"scale")
            }
            if(r.manual) add(t("Manual weight entries","Manuelle Gewichtseinträge"),r.manual+" "+t("in your history","im Verlauf"))
            if(r.missing) add(t("Some selected reports are unavailable","Einige ausgewählte Berichte fehlen"),t("A changed report must be selected again.","Geänderte Berichte müssen erneut ausgewählt werden."),"scale")
            if(r.conflicts) add(t("Conflicting values omitted","Widersprüchliche Werte ausgelassen"),r.conflicts+" "+t("fields with differing values at the same recorded time","Felder mit verschiedenen Werten zur gleichen Aufzeichnungszeit"))
        }
        function bpmSection(value,days,annual,standalone) {
            var r=value||{}, periods=typeof days==="number"
            section(t("BLOOD PRESSURE","BLUTDRUCK"))
            if(r.error==="limit") add(t("Blood-pressure history too large","Blutdruckverlauf zu groß"),t("Remove some source selections to continue.","Einige Quellauswahlen entfernen, um fortzufahren."),"bpm")
            else if(!standalone && !r.included && !r.manual) {
                add(r.available?t("Choose your blood pressure reports","Eigene Blutdruckberichte auswählen"):t("No blood pressure report imported","Kein Blutdruckbericht importiert"),
                    r.available?t("Include only measurements belonging to you.","Nur eigene Messwerte einbeziehen."):t("Import a Garmin Index BPM report or FIT file.","Garmin-Index-BPM-Bericht oder FIT-Datei importieren."),"bpm")
            } else {
                if(!r.pressure) add(t(periods?"No blood pressure readings in this period":"No blood pressure readings for this day",periods?"Keine Blutdruckmesswerte im Zeitraum":"Keine Blutdruckmesswerte für diesen Tag"))
                else {
                    add(r.count+" "+t("recorded measurements","aufgezeichnete Messungen"),
                        periods?(annual?t("Monthly means of recorded daily means; missing months stay blank.","Monatsmittel der erfassten Tagesmittelwerte; fehlende Monate bleiben leer."):t("Daily means of recorded pressure pairs; gaps mean no reading.","Tagesmittel der erfassten Blutdruckpaare; Lücken bedeuten fehlende Messwerte.")):t("Actual pressure pairs at their recorded times.","Tatsächliche Blutdruckpaare zu ihren Aufzeichnungszeiten."),"","","hero")
                    add(t("Systolic / diastolic (mmHg)","Systolisch / diastolisch (mmHg)"),bpSummary(r.pressure.measured,days),"",r.pressure,"bpm_chart")
                    if(r.pulse) add((de?r.pulse.de:r.pulse.en)+" (bpm)",scaleMetricText(r.pulse,days,annual),"",r.pulse,periods?"period_chart":"chart")
                    else add(t("Pulse with blood pressure","Puls bei Blutdruckmessung"),t("Not recorded in these measurements","In diesen Messungen nicht erfasst"))
                    if(!periods) {
                        var records=r.records||[]
                        for(var k=0;k<records.length;k++) {
                            var v=records[k]
                            add(v.date.replace("T"," "),bpText(v))
                        }
                        if(r.count>records.length) add(t("Showing latest 20 recordings","Letzte 20 Aufzeichnungen angezeigt"))
                    }
                }
                if(!standalone && r.included) add(t("Included blood pressure sources","Einbezogene Blutdruckquellen"),r.included+" "+t("selected","ausgewählt"),"bpm")
            }
            if(r.missing) add(t("Some selected reports are unavailable","Einige ausgewählte Berichte fehlen"),t("A changed report must be selected again.","Geänderte Berichte müssen erneut ausgewählt werden."),"bpm")
            if(!standalone && r.manual) add(t("Manual blood pressure entries","Manuelle Blutdruckeinträge"),r.manual+" "+t("in your history","im Verlauf"))
            if(r.conflicts) add(t("Conflicting pulse values omitted","Widersprüchliche Pulswerte ausgelassen"),r.conflicts+" "+t("paired readings with different pulse values at the same time","Messpaare mit verschiedenen Pulswerten zur gleichen Zeit"))
        }
        function pulseSection(value,days,annual) {
            var r=value||{}, m=r.chart, periods=typeof days==="number"
            if(!r.manual && !m) return
            section(t("STANDALONE PULSE","SEPARATE PULSMESSUNGEN"))
            if(!m) add(t("No pulse readings for this time range","Keine Pulsmesswerte im Zeitraum"))
            else {
                var body=scaleMetricText(m,days,annual)
                if(!periods) body+=" · "+t("Mean","Mittelwert")+" "+scaleValue(m.measured.mean)+" bpm"
                add((de?m.de:m.en)+" (bpm)",body,"",m,periods?"period_chart":"chart")
            }
        }
        function breathingSection(items,days) {
            var isPeriod=typeof days==="number"
            var names=[["respiration","Respiration rate","Atemfrequenz"],
                       ["spo2","Blood oxygen saturation (SpO₂)","Sauerstoffsättigung (SpO₂)"]]
            section(t("RESPIRATION & BLOOD OXYGEN","ATMUNG & BLUTSAUERSTOFF"))
            var available=0
            for(var k=0;k<names.length;k++) {
                var n=names[k], found=null
                for(var j=0;j<items.length;j++) if(items[j].key===n[0]) { found=items[j];break }
                if(found) {
                    available++
                    var name=isPeriod?(de?found.de:found.en):(de?n[2]:n[1])
                    add(name+" ("+healthUnit(found)+")",breathingText(found,days),"",found,isPeriod?"period_chart":"chart")
                } else {
                    var note=isPeriod?t("No supported readings in this period","Keine unterstützten Messwerte in diesem Zeitraum"):t("Not recorded in supported files on this day","An diesem Tag nicht in unterstützten Dateien erfasst")
                    if(n[0]==="spo2") note+="\n"+t("On your watch, check whether automatic Pulse Ox recording is enabled.","Prüfe auf der Uhr, ob die automatische Pulsoximeter-Aufzeichnung aktiviert ist.")
                    add(de?n[2]:n[1],note)
                }
            }
            if(available)
                add(t("Recorded monitoring samples","Erfasste Monitoring-Messwerte"),
                    isPeriod?t("Period mean weights recorded days equally. Health Snapshot and workout readings are not mixed into monitoring data.","Zeitraummittel gewichtet erfasste Tage gleich. Health-Snapshot- und Aktivitätsmesswerte werden nicht mit Monitoring-Daten vermischt."):
                    t("The graphs use actual sample times. Gaps are unrecorded intervals, not zero readings.","Diagramme verwenden tatsächliche Messzeiten. Lücken sind nicht aufgezeichnete Intervalle, keine Nullwerte."))
        }
        function trainingSection(items,days) {
            var isPeriod=typeof days==="number", hasStatus=false,hasLoad=false,hasRecovery=false,hasReadiness=false,available=0
            section(t("TRAINING & RECOVERY","TRAINING & ERHOLUNG"))
            var names=["training_readiness","training_status","acute_load","weekly_load","chronic_load","recovery_time"]
            for(var k=0;k<names.length;k++) {
                var m=null
                for(var j=0;j<items.length;j++) if(items[j].key===names[k] && items[j].training_trend) {m=items[j];break}
                if(!m) continue
                available++
                if(m.key==="training_readiness") hasReadiness=true
                else if(m.key==="training_status") hasStatus=true
                else if(m.key==="recovery_time") hasRecovery=true
                else hasLoad=true
                var unit=m.key==="recovery_time"?" (h)":m.key==="training_readiness"?" (1–100)":""
                var kind=(m.points||[]).length?(isPeriod||m.key==="training_status"?"period_chart":"chart"):""
                add((de?m.de:m.en)+unit,trainingText(m,days),"",m,kind)
                if(!isPeriod && m.intraday)
                    add(de?m.intraday.de:m.intraday.en,t("Actual estimates on this day","Tatsächlich erfasste Schätzwerte an diesem Tag"),"",m.intraday,"chart")
            }
            var missing=isPeriod?t("No supported readings in this period","Keine unterstützten Messwerte in diesem Zeitraum"):t("No supported recorded value as of this date","Kein unterstützter Messwert bis zu diesem Datum")
            if(!hasReadiness) add(t("Training readiness","Trainingsbereitschaft"),missing)
            if(!hasStatus) add(t("Training status","Trainingszustand"),missing)
            if(!hasLoad) add(t("Training load","Trainingsbelastung"),missing)
            if(!hasRecovery) add(t("Recovery time","Erholungszeit"),missing)
            if(available) add(t("Watch-recorded training estimates","Von der Uhr erfasste Trainingsschätzwerte"),
                isPeriod?t("Load and recovery: latest value per day or month, never summed. Status: recorded day categories; blank dates have no reading.","Belastung und Erholung: letzter Tages- oder Monatswert, nie summiert. Zustand: Kategorien erfasster Tage; leere Daten ohne Messwert."):
                t("Acute, 7-day and chronic load stay separate. No calculated training advice or predicted recovery time.","Akute, 7-Tage- und chronische Belastung bleiben getrennt. Keine berechneten Trainingsempfehlungen oder vorhergesagte Erholungszeit."))
        }
        function fitnessSection(items,days) {
            var isPeriod=typeof days==="number", hasVO2=false, hasAge=false
            section(t("FITNESS","FITNESS"))
            for(var k=0;k<items.length;k++) {
                var m=items[k]
                if(!m.fitness_trend) continue
                if(m.key==="fitness_age") hasAge=true
                else hasVO2=true
                add((de?m.de:m.en)+" ("+healthUnit(m)+")",fitnessText(m,days),"",m,
                    isPeriod?"period_chart":(m.points||[]).length?"chart":"")
            }
            var missing=isPeriod?t("No supported readings in this period","Keine unterstützten Messwerte in diesem Zeitraum"):t("No supported recorded value as of this date","Kein unterstützter Messwert bis zu diesem Datum")
            if(!hasVO2) add(t("VO₂ max","VO₂max"),missing)
            if(!hasAge) add(t("Fitness age","Fitnessalter"),missing)
            if(hasVO2 || hasAge)
                add(t("Recorded estimates","Erfasste Schätzwerte"),
                    isPeriod?t("Latest update per day or month. Missing dates stay blank. Fitness age is not calculated from VO₂ max.","Letzte Aktualisierung pro Tag oder Monat. Fehlende Daten bleiben leer. Fitnessalter wird nicht aus VO₂max berechnet."):
                    t("Watch-recorded estimates only. Fitness age may be unavailable even when VO₂ max is present.","Nur von der Uhr erfasste Schätzwerte. Fitnessalter kann trotz vorhandenem VO₂max fehlen."))
        }
        function calorieSection(items,days) {
            var isPeriod=typeof days==="number"
            var names=[["calories","Total calories burned","Verbrannte Kalorien gesamt"],
                       ["active_calories","Active calories","Aktive Kalorien"],
                       ["resting_calories","Resting calories","Ruhekalorien"]]
            section(t("CALORIES BURNED","VERBRANNTE KALORIEN"))
            var available=0
            for(var k=0;k<names.length;k++) {
                var n=names[k], found=null
                for(var j=0;j<items.length;j++) if(items[j].key===n[0]) { found=items[j]; break }
                if(found) {
                    available++
                    var name=isPeriod?(de?found.de:found.en):(de?n[2]:n[1])
                    add(name+(isPeriod?" (kcal)":""),isPeriod?periodMetricText(found,days):counterText(found),"",found,isPeriod?"period_chart":"chart")
                } else {
                    var missing=isPeriod?t("No supported readings in this period","Keine unterstützten Messwerte in diesem Zeitraum"):t("Not recorded in supported files","Nicht in unterstützten Dateien erfasst")
                    if(n[0]==="resting_calories")
                        missing+="\n"+t("Requires a recorded resting value or matching total and active calories.","Erfordert erfasste Ruhekalorien oder passende Gesamt- und Aktivkalorien.")
                    add(de?n[2]:n[1],missing)
                }
            }
            if(available)
                add(t("Calorie breakdown","Kalorienaufteilung"),t("Total = active + resting. Calculations use matching records only; chart coverage may differ. No metabolic-rate estimates.","Gesamt = aktiv + Ruhe. Berechnungen nutzen nur passende Aufzeichnungen; die Datenabdeckung kann je Diagramm abweichen. Keine Schätzung aus dem Grundumsatz."))
        }
        function activity(row) { add(sport(row)+"   /   "+(row.stamp?row.title:t("Unknown date","Unbekanntes Datum")),summary(row)+(row.derived_summary?" · "+t("ExploreSync summary (derived)","ExploreSync-Zusammenfassung (abgeleitet)"):row.file_type===20?" · "+t("Activity summary FIT","Aktivitätszusammenfassungs-FIT"):""),"open",row) }
        function fitDiagnostic(row) {
            var bits=[]
            if(present(row.catalog_type)) bits.push(t("Catalog type ","Katalogtyp ")+row.catalog_type)
            if(present(row.fit_bytes)) {
                bits.push(t("FIT type ","FIT-Typ ")+(present(row.fit_type)?row.fit_type:"?"))
                bits.push(row.fit_bytes+" B")
                bits.push(row.fit_integrity==="valid"?t("Valid FIT structure","Gültige FIT-Struktur"):row.fit_integrity)
                if((row.fit_messages||[]).length)
                    bits.push(t("Message IDs: ","Nachrichten-IDs: ")+row.fit_messages.join(", ")+(row.fit_message_count>row.fit_messages.length?"…":""))
            }
            return bits.join(" · ")
        }
        function issues(rows) {
            for(var k=0;k<rows.length;k++) {
                var r=rows[k], detail=fitDiagnostic(r), body=r.file
                if(r.folder) body+="\n"+r.folder
                if(r.session) body+=" · "+r.session
                if(detail) body+="\n"+detail
                if(r.code==="unsupported"&&r.fit_integrity==="valid")
                    body+="\n"+t("Valid FIT, but no supported recording or health payload was recognized.","Gültige FIT-Datei, aber keine unterstützte Aufzeichnung oder Gesundheitsdaten erkannt.")
                add(message(r.code),body)
            }
        }
        function candidateDetails(rows,key) {
            if(!rows.length)return
            var lines=[]
            for(var k=0;k<rows.length;k++) {
                var c=rows[k]
                lines.push(c.file+" · "+(c.kind==="snapshot"?t("Health Snapshot","Health Snapshot"):c.kind==="activity"?t("Activity","Aktivität"):c.kind)+" · "+(c.known?t("known","bekannt"):t("new","neu"))+"\n"+fitDiagnostic(c))
            }
            detailCard(t("Activity candidate details","Details möglicher Aktivitäten"),rows.length+" "+t("examples · tap for details","Beispiele · Details öffnen"),lines,key)
        }
        function metric(name,key,unit,convert) {
            var v=a[key]
            if(present(v)) add(name,convert?convert(v):v+(unit||""))
        }
        if(errorText) add(t("Notice","Hinweis"),errorText)
        if(page===0) {
            section(t("THIS WEEK","DIESE WOCHE"))
            add(distance(d.week[1]),d.week[0]+" "+tabs[1]+"   ·   "+clock(d.week[2]),"all",0,"hero")
            add(t("Statistics","Statistik"),t("Weekly, monthly and yearly trends","Wochen-, Monats- und Jahresverlauf"),"statistics",currentDay)
            add(message(l.code),l.model||t("Device settings","Geräteeinstellungen"),"devices")
            add(t("Health","Gesundheit"),scaleHealthDates().length+" "+t("days","Tage")+" · "+(d.snapshots||[]).length+" Snapshots","health")
            section(t("RECENT ACTIVITIES","LETZTE AKTIVITÄTEN"))
            for(i=0;i<Math.min(4,d.rows.length);i++) activity(d.rows[i])
            if(!d.rows.length) add(t("Your first activity","Deine erste Aktivität"),t("Connect a watch or copy FIT files to the inbox.","Uhr anschließen oder FIT-Dateien in den Eingang kopieren."),"devices")
            add(t("View all","Alle anzeigen")+"  ·  "+d.rows.length,"","all")
        } else if(page===1 && selected) {
            add(fromCalendar?t("Back to calendar","Zurück zum Kalender"):t("Back to activities","Zurück zur Liste"),"",fromCalendar?"calendar":"back")
            add(sport(selected),fitDate(selected.stamp)+"\n"+summary(selected),"","","hero")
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
            add(t("FIT sport codes","FIT-Sportcodes"),(present(selected.sport)?selected.sport:"—")+" / "+(present(selected.sub_sport)?selected.sub_sport:"—")+(selected.sport_name?" · "+selected.sport_name:""))
            if(selected.created)
                add(t("FIT creation date","FIT-Erstellungsdatum"),fitDate(selected.created))
            else
                add(t("FIT creation date","FIT-Erstellungsdatum"),t("Not recorded in file","Nicht in Datei vorhanden"))
            if(selected.recorded_stamp && selected.recorded_stamp!==selected.created)
                add(t("Recording start","Aufzeichnungsbeginn"),fitDate(selected.recorded_stamp))
            add(t("Source file","Quelldatei"),selected.file)
            var exported=info.export_last||{}
            if(exported.id===selected.id) {
                if(exported.code==="export-pending") add(t("Export requested…","Export angefordert…"))
                else if(exported.code==="exported") add(t("Exported to Downloads","In Downloads exportiert"),exported.file)
                else if(exported.code==="export-error") add(t("Export failed","Export fehlgeschlagen"))
            }
            if(selected.derived_summary) add(t("ExploreSync summary (derived)","ExploreSync-Zusammenfassung (abgeleitet)"),t("First recorded point time and reported totals; no original FIT, route or sensor series.","Zeit des ersten aufgezeichneten Punktes und gemeldete Summen; keine Original-FIT-Datei, Route oder Sensor-Zeitreihe."))
            add(selected.derived_summary?t("Export derived summary FIT","Abgeleitete FIT-Zusammenfassung exportieren"):t("Export FIT for Garmin Connect","FIT für Garmin Connect exportieren"),selected.derived_summary?t("Copies a locally generated summary to Downloads; Garmin Connect acceptance is not verified.","Kopiert eine lokal erzeugte Zusammenfassung nach Downloads; Garmin-Connect-Kompatibilität nicht geprüft."):t("Copies private activity data to Downloads for manual upload.","Kopiert private Aktivitätsdaten für den manuellen Upload nach Downloads."),"export_fit",selected.id)
            add(t("Open Garmin Connect","Garmin Connect öffnen"),t("Upload the exported FIT in the browser.","Exportierte FIT-Datei im Browser hochladen."),"garmin_web")
        } else if(page===1) {
            add(t("Statistics","Statistik"),t("Weekly, monthly and yearly trends","Wochen-, Monats- und Jahresverlauf"),"statistics",currentDay)
            add(t("Filter","Filter")+"   ·   "+(filterName||t("All","Alle")),"","filter")
            add(busy?t("Scanning…","Lese…"):t("Scan inbox","Eingang durchsuchen"),"","scan")
            if(d.summaries_merged) add(t("Matching summary files merged","Passende Zusammenfassungen zusammengeführt"),d.summaries_merged+" "+t("summary entries represented by full recordings; originals retained","Zusammenfassungen durch vollständige Aufzeichnungen dargestellt; Originale behalten"))
            var n=0
            for(i=0;i<d.rows.length;i++) if(!filterName || sport(d.rows[i])===filterName) { activity(d.rows[i]); n++ }
            if(!n) {
                if(d.rows.length) add(t("No matching activities","Keine passenden Aktivitäten"),"","all")
                else {
                    var br=info.ble_last||{}
                    var ur=info.last||{}
                    var onlyHealth=br.health_only||(!br.error&&br.catalog_read&&present(br.activities_known)&&!(br.activities_added||br.activities_known)&&(br.snapshots_added||br.snapshots_known||br.wellness_added||br.wellness_known))
                    add(t("No recorded activities imported","Keine aufgezeichneten Aktivitäten importiert"),(onlyHealth||ur.recovery_scan)?t("No ordinary recordings were recognized. In Devices, use USB Verify all files and Verify all Bluetooth files. Watch history may retain summaries without transferable FIT recordings.","Keine gewöhnlichen Aufzeichnungen erkannt. Unter Geräte alle USB- und Bluetooth-Dateien prüfen. Der Uhrenverlauf kann Zusammenfassungen ohne übertragbare FIT-Aufzeichnungen enthalten."):t("Save a recorded activity on the watch, then sync or import its FIT file.","Eine aufgezeichnete Aktivität auf der Uhr speichern, dann synchronisieren oder ihre FIT-Datei importieren."),"devices")
                }
            }
            if(d.issues.length) { section(t("SKIPPED FILES","ÜBERSPRUNGENE DATEIEN")); issues(d.issues) }
        } else if(page===4) {
            var snapshots=d.snapshots||[]
            if(!selected && d.archive_count) add(t("Additional FIT data","Zusätzliche FIT-Daten"),d.archive_count+" "+t("local files · metrics, totals, records and backups","lokale Dateien · Metriken, Summen, Rekorde und Sicherungen"),"fit_archive")
            if(selected) {
                add(fromCalendar?t("Back to calendar","Zurück zum Kalender"):t("Back to snapshots","Zurück zu Snapshots"),"",fromCalendar?"calendar":"snapshots")
                add("Health Snapshot",fitDate(selected.stamp)+(present(selected.seconds)?"   ·   "+clock(selected.seconds):""),"","","hero")
                if(a.loading) add(t("Reading…","Lese…"))
                else if(a.error) add(t("Recording unavailable","Aufzeichnung nicht verfügbar"))
                else {
                    var metrics=a.metrics||[]
                    for(i=0;i<metrics.length;i++) {
                        var m=metrics[i]
                        var body=metricValue(m)
                        if(!(m.points||[]).length && m.key!=="rmssd" && m.key!=="sdrr")
                            body+=(body?"\n":"")+t("Summary only · no timed samples","Nur Zusammenfassung · keine zeitlichen Messwerte")
                        add((de?m.de:m.en)+" ("+healthUnit(m)+")",body,"",m,(m.points||[]).length?"chart":"")
                    }
                    if(!metrics.length) add(t("No supported readings in this FIT","Keine unterstützten Messwerte in dieser FIT-Datei"),t("The original file is retained locally.","Die Originaldatei bleibt lokal gespeichert."))
                    add(t("About these readings","Über diese Messwerte"),t("Recorded watch measurements only. Missing samples are not estimated; not a medical assessment.","Nur Messwerte der Uhr. Fehlende Werte werden nicht geschätzt; keine medizinische Bewertung."))
                    if(!metrics.length) add(t("FIT diagnostics","FIT-Diagnose"),t("File type ","Dateityp ")+a.file_type+" · "+t("Message IDs: ","Nachrichten-IDs: ")+(a.message_ids||[]).join(", "))
                    if(selected.created)
                        add(t("FIT creation date","FIT-Erstellungsdatum"),fitDate(selected.created))
                    else
                        add(t("FIT creation date","FIT-Erstellungsdatum"),t("Not recorded in file","Nicht in Datei vorhanden"))
                    if(selected.recorded_stamp && selected.recorded_stamp!==selected.created)
                        add(t("Recording start","Aufzeichnungsbeginn"),fitDate(selected.recorded_stamp))
                    add(t("Source file","Quelldatei"),selected.file)
                }
            } else if(healthMode==="snapshots") {
                add(t("Back to daily health","Zurück zu Tageswerten"),"","health")
                add(t("Health Snapshots","Health Snapshots"),t("Stored on this phone · no cloud upload","Auf diesem Gerät gespeichert · kein Cloud-Upload"),"","","hero")
                add(busy?t("Scanning…","Lese…"):t("Scan inbox","Eingang durchsuchen"),"","scan")
                for(i=0;i<snapshots.length;i++) add(fitDate(snapshots[i].stamp),snapshotPreview(snapshots[i]),"open_health",snapshots[i])
                if(!snapshots.length) add(t("No snapshots yet","Noch keine Health Snapshots"),t("Record a Health Snapshot on your watch, then sync via Bluetooth or USB mass storage.","Health Snapshot auf der Uhr aufzeichnen und per Bluetooth oder USB-Massenspeicher synchronisieren."),"devices")
                if(d.issues.length) { section(t("SKIPPED FILES","ÜBERSPRUNGENE DATEIEN")); issues(d.issues) }
            } else if(healthDay) {
                var h=dayStats||{}
                add(fromCalendar?t("Back to calendar","Zurück zum Kalender"):t("All health days","Alle Gesundheitstage"),"",fromCalendar?"calendar":"health")
                add(dateText(healthDay),t("Daily health · on this phone","Tageswerte · auf diesem Gerät"),"","","hero")
                add(t("Previous day","Vorheriger Tag"),dateText(shiftDay(healthDay,-1)),"open_daily",shiftDay(healthDay,-1))
                if(healthDay<currentDay) add(t("Next day","Nächster Tag"),dateText(shiftDay(healthDay,1)),"open_daily",shiftDay(healthDay,1))
                if(healthDay!==currentDay) add(t("Today","Heute"),dateText(currentDay),"open_daily",currentDay)
                add(t("Refresh health data","Gesundheitsdaten aktualisieren"),t("Read locally imported recordings","Lokal importierte Aufzeichnungen lesen"),"scan")
                add(t("Enter / edit measurements","Messwerte erfassen / bearbeiten"),t("Blood pressure, pulse, weight","Blutdruck, Puls, Gewicht"),"manual_open",healthDay)
                if(!h.loading && !h.error && h.date) pdfControls("day",healthDay)
                if(h.loading) add(t("Reading…","Lese…"))
                else if(h.error) add(t("Readings unavailable","Messwerte nicht verfügbar"))
                else {
                    var dailyMetrics=h.metrics||[], rest=h.resting||{}, hrv=h.hrv_status||{}, sleep=h.sleep||[], dailyTotals=h.totals||[]
                    bpmSection(h.bpm)
                    pulseSection(h.manual_pulse)
                    scaleSection(h.scale)
                    breathingSection(dailyMetrics)
                    var solar=dailyMetrics.filter(function(m){return m.key==="solar_intensity"})
                    section(t("SOLAR CHARGING","SOLARLADUNG"))
                    if(solar.length) add(t("Solar intensity (%)","Solarintensität (%)"),breathingText(solar[0]),"",solar[0],"chart")
                    else add(t("Solar intensity not recorded","Keine Solarintensität erfasst"),t("Sync a solar watch over USB or verify Bluetooth files to import available Device logs.","Solaruhr per USB synchronisieren oder Bluetooth-Dateien prüfen, um verfügbare Gerätelogs zu importieren."))
                    if(h.solar_six_hours) {
                        var recentSolar=h.solar_six_hours
                        if(recentSolar.points.length) add(t("Solar intensity · last 6 hours (%)","Solarintensität · letzte 6 Stunden (%)"),breathingText(recentSolar),"",recentSolar,"chart")
                        else add(t("Last 6 hours · no imported solar samples","Letzte 6 Stunden · keine importierten Solarwerte"),t("Compare with the watch's Solar Intensity glance after syncing. Darkness alone does not prove a missing reading was zero.","Nach dem Sync mit der Solarintensitätsansicht der Uhr vergleichen. Dunkelheit allein bedeutet nicht, dass ein fehlender Messwert null war."))
                    }

                    trainingSection(h.training||[])
                    section(t("ACTIVITY TRACKING","AKTIVITÄTSTRACKING"))
                    for(i=0;i<dailyTotals.length;i++) {
                        var cm=periodMetric(dailyTotals[i])
                        if(isCalorie(cm.key)) continue
                        add(de?cm.de:cm.en,counterText(cm),"",cm,"chart")
                    }
                    var availableTotals=dailyTotals.map(function(m){return m.key})
                    var counterNames=[["steps","Steps","Schritte"],["walking_distance","Distance walked","Gehstrecke"],["floors_climbed","Floors climbed (est.)","Etagen (geschätzt)"],["intensity_minutes","Intensity minutes","Intensitätsminuten"]]
                    for(i=0;i<counterNames.length;i++) {
                        var cn=counterNames[i]
                        if(availableTotals.indexOf(cn[0])<0)
                            add(de?cn[2]:cn[1],t("Not recorded in supported files","Nicht in unterstützten Dateien erfasst"))
                    }
                    if(dailyTotals.length) add(t("Daily tracking","Tagestracking"),t("Values accumulate over the day. Some days may be incomplete; floors are labelled as estimates.","Werte summieren sich im Tagesverlauf. Manche Tage sind unvollständig; Etagen sind als Schätzung gekennzeichnet."))
                    calorieSection(dailyTotals)
                    fitnessSection(h.fitness||[])
                    section(t("HEALTH READINGS","GESUNDHEITSMESSWERTE"))
                    if(present(rest.current)) add(t("Resting heart rate · this day","Ruheherzfrequenz · dieser Tag"),healthValue(rest.current)+" bpm")
                    if(present(rest.recorded)) add(t("Recorded resting heart rate","Gespeicherte Ruheherzfrequenz"),healthValue(rest.recorded)+" bpm")
                    for(i=0;i<dailyMetrics.length;i++) {
                        var dm=dailyMetrics[i]
                        if(isBreathing(dm.key) || dm.key==="solar_intensity") continue
                        add((de?dm.de:dm.en)+" ("+healthUnit(dm)+")",metricValue(dm),"",dm,"chart")
                    }
                    if(sleep.length || present(h.sleep_score)) section(t("SLEEP","SCHLAF"))
                    for(i=0;i<sleep.length;i++) {
                        var sl=sleep[i], lines=[]
                        var span=Qt.formatDateTime(new Date(sl.start*1000),"dd.MM. HH:mm")+" – "+Qt.formatDateTime(new Date(sl.end*1000),"dd.MM. HH:mm")
                        lines.push(span)
                        lines.push((sl.explicit?t("Recorded interval","Aufzeichnungszeitraum"):t("Observed stages interval","Beobachteter Phasenzeitraum"))+": "+durationText(sl.end-sl.start))
                        if(present(sl.score)) lines.push(t("Sleep score","Schlafscore")+": "+healthValue(sl.score)+"/100")
                        var stageList=sl.stages||[]
                        for(var j=0;j<stageList.length;j++) {
                            var stage=stageList[j], v=(sl.durations||{})[String(stage.value)]
                            if(present(v)) lines.push((de?stage.de:stage.en)+": "+durationText(v))
                        }
                        var drawn=(sl.segments||[]).length || Object.keys(sl.durations||{}).length
                        add(t("Sleep recording","Schlafaufzeichnung"),lines.join("\n"),"",sl,drawn?"sleep":"")
                    }
                    if(!sleep.length && present(h.sleep_score)) add(t("Sleep score","Schlafscore"),healthValue(h.sleep_score)+"/100")
                    if(Object.keys(hrv).length || h.hrv_trend) {
                        section(t("HRV STATUS","HFV-STATUS"))
                        var statusLabels=de?["Kein Status","Schlecht","Niedrig","Unausgeglichen","Ausgeglichen"]:["No status","Poor","Low","Unbalanced","Balanced"]
                        if(present(hrv.status)) add(t("Watch-reported HRV status","HFV-Status der Uhr"),statusLabels[hrv.status]||String(hrv.status))
                        if(present(hrv.last_night_average)) add(t("Last night · average","Letzte Nacht · Mittelwert"),healthValue(hrv.last_night_average)+" ms")
                        if(present(hrv.last_night_high)) add(t("Last night · recorded high","Letzte Nacht · gespeicherter Höchstwert"),healthValue(hrv.last_night_high)+" ms")
                        if(present(hrv.weekly_average)) add(t("Watch-reported 7-day average","7-Tage-Mittelwert der Uhr"),healthValue(hrv.weekly_average)+" ms")
                        if(present(hrv.baseline_lower) && present(hrv.baseline_upper)) add(t("Watch baseline","Referenzbereich der Uhr"),healthValue(hrv.baseline_lower)+" – "+healthValue(hrv.baseline_upper)+" ms")
                        if(h.hrv_trend) add(de?h.hrv_trend.de:h.hrv_trend.en,metricValue(h.hrv_trend),"",h.hrv_trend,"chart")
                    }
                    if(!(h.bpm||{}).count && !(h.manual_pulse||{}).count && !(h.scale||{}).count && !(h.training||[]).length && !(h.fitness||[]).length && !dailyTotals.length && !dailyMetrics.length && !sleep.length && !present(h.sleep_score) && !Object.keys(rest).length && !Object.keys(hrv).length && !h.hrv_trend)
                        add(t("No supported readings for this day","Keine unterstützten Messwerte für diesen Tag"),t("Sync the watch to receive available monitoring files.","Uhr synchronisieren, um verfügbare Monitoring-Dateien zu erhalten."),"devices")
                    add(t("About these readings","Über diese Messwerte"),t("Values are based on local watch, selected scale and blood pressure recordings and manual entries. Floors are estimated from ascent; calories may be calculated from matching components. Missing readings stay unavailable. No cloud upload.","Werte basieren auf lokalen Aufzeichnungen der Uhr, ausgewählten Waagen- und Blutdruckberichten sowie manuellen Einträgen. Etagen werden aus Aufstieg geschätzt; Kalorien können aus passenden Teilwerten berechnet werden. Fehlende Werte bleiben nicht verfügbar. Kein Cloud-Upload."))
                }
            } else {
                var dates=scaleHealthDates()
                add(t("Daily health","Tagesgesundheit"),t("Local history · no cloud upload","Lokaler Verlauf · kein Cloud-Upload"),"","","hero")
                add(t("Statistics","Statistik"),t("Weekly, monthly and yearly trends","Wochen-, Monats- und Jahresverlauf"),"statistics",currentDay)
                add(t("Today","Heute"),dateText(currentDay),"open_daily",currentDay)
                add(t("Manual measurements","Manuelle Messwerte"),t("Enter blood pressure, pulse and weight","Blutdruck, Puls und Gewicht erfassen"),"manual_open",currentDay)
                add(t("Blood pressure","Blutdruck"),t("Garmin Index BPM · local readings","Garmin Index BPM · lokale Messwerte"),"bpm")
                add(t("Scale measurements","Waagenmesswerte"),t("Garmin Index / Index S2 · local file import","Garmin Index / Index S2 · lokaler Dateiimport"),"scale")
                add("Health Snapshots",snapshots.length+" "+t("recordings","Aufzeichnungen"),"snapshots")
                add(busy?t("Scanning…","Lese…"):t("Scan inbox","Eingang durchsuchen"),"","scan")
                if(!dates.length) add(t("No daily health files yet","Noch keine Tagesgesundheitsdaten"),t("Sync your watch via Bluetooth or USB. Only data made available by the watch can be displayed.","Uhr per Bluetooth oder USB synchronisieren. Nur von der Uhr bereitgestellte Daten sind verfügbar."),"devices")
                else {
                    section(t("RECORDED DAYS","AUFGEZEICHNETE TAGE"))
                    for(i=0;i<dates.length;i++) if(dates[i]!==currentDay) {
                        var dayRecord=(d.calendar_days||{})[dates[i]]||{}
                        var tags=[]
                        if(dayRecord.scale) tags.push(dayRecord.scale+" "+t("scale measurements","Waagenmessungen"))
                        if(dayRecord.manual_pulse) tags.push(dayRecord.manual_pulse+" "+t("pulse readings","Pulsmessungen"))
                        if(dayRecord.bpm) tags.push(dayRecord.bpm+" "+t("blood pressure readings","Blutdruckmessungen"))
                        add(dateText(dates[i]),tags.join(" · "),"open_daily",dates[i])
                    }
                }
            }
        } else if(page===5) {
            var day=calendarDay, index=d.calendar_days||{}, records=index[day]||{}
            add("","","",null,"calendar")
            var nActivities=records.activities||0, nSnapshots=records.snapshots||0, nScale=records.scale||0, nBpm=records.bpm||0, nPulse=records.manual_pulse||0
            add(dateText(day),nActivities+" "+t(nActivities===1?"activity":"activities",nActivities===1?"Aktivität":"Aktivitäten")+" · "+nSnapshots+" "+t("snapshots","Snapshots")+(nScale?" · "+nScale+" "+t("scale measurements","Waagenmessungen"):"")+(nBpm?" · "+nBpm+" "+t("BP readings","Blutdruckmessungen"):"")+(nPulse?" · "+nPulse+" "+t("pulse readings","Pulsmessungen"):""),"","","hero")
            add(t("Statistics","Statistik"),t("Week, month or year of this date","Woche, Monat oder Jahr dieses Datums"),"statistics",day)
            add(t("Enter / edit measurements","Messwerte erfassen / bearbeiten"),t("Blood pressure, pulse, weight","Blutdruck, Puls, Gewicht"),"manual_open",day)
            if(records.wellness || nScale || nBpm || nPulse)
                add(t("Daily health charts","Tagesgesundheit"),t("Open available measurements","Verfügbare Messwerte öffnen"),"open_daily",day)
            else
                add(t("Daily health charts","Tagesgesundheit"),t("No daily health file indexed for this day","Keine Tagesgesundheitsdatei für diesen Tag"),"open_daily",day)
            if(nScale) add(t("Body measurements","Körpermesswerte"),nScale+" "+t("recorded scale measurements · latest values","aufgezeichnete Waagenmessungen · letzte Werte")+"\n"+scaleCalendarText(records.scale_values||{}),"open_daily",day)
            if(nBpm) add(t("Blood pressure","Blutdruck"),nBpm+" "+t("recorded measurements · latest","aufgezeichnete Messungen · zuletzt")+"\n"+bpText(records.bpm_values||{}),"open_daily",day)
            if(nPulse) {
                var pv=records.manual_pulse_values||{}
                add(t("Standalone pulse","Separater Puls"),nPulse+" "+t("recordings","Messungen")+" · "+(pv.latest_tied?t("Multiple latest readings","Mehrere letzte Messwerte"):scaleValue(pv.latest)+" bpm"),"open_daily",day)
            }
            if(nActivities) {
                section(t("ACTIVITIES","AKTIVITÄTEN"))
                for(i=0;i<d.rows.length;i++) if(d.rows[i].day===day) activity(d.rows[i])
            }
            if(nSnapshots) {
                section(t("HEALTH SNAPSHOTS","HEALTH SNAPSHOTS"))
                var daySnapshots=d.snapshots||[]
                for(i=0;i<daySnapshots.length;i++) if(daySnapshots[i].day===day)
                    add(fitDate(daySnapshots[i].stamp),snapshotPreview(daySnapshots[i]),"open_health",daySnapshots[i])
            }
            if(!nActivities && !nSnapshots && !records.wellness && !nScale && !nBpm && !nPulse)
                add(t("No recordings for this date","Keine Aufzeichnungen für diesen Tag"))
        } else if(page===6) {
            var p=periodData||{}
            add(t("Back","Zurück")+" · "+tabs[periodOrigin],"","statistics_back")
            add("","","",null,"period_control")
            if(p.loading || !p.activity) {
                add(p.error?t("Statistics unavailable","Statistik nicht verfügbar"):t("Reading recordings…","Aufzeichnungen werden gelesen…"))
            } else {
                pdfControls(p.mode||periodMode,periodAnchor)
                var aa=p.activity, hh=p.health||{}, charts=aa.charts||[], sports=aa.sports||[]
                section(t("ACTIVITIES","AKTIVITÄTEN"))
                var totals=[aa.count+" "+t(aa.count===1?"activity":"activities",aa.count===1?"Aktivität":"Aktivitäten"),
                            aa.active_days+" "+t("active days","aktive Tage")]
                if(aa.metres && present(aa.metres.total)) totals.push(distance(aa.metres.total))
                if(aa.seconds && present(aa.seconds.total)) totals.push(clock(aa.seconds.total))
                if(aa.up && present(aa.up.total)) totals.push("↑ "+heightText(aa.up.total))
                add(t("Recorded totals","Erfasste Summen"),totals.join("   ·   "),"","","hero")
                if(!aa.count) add(t("No recorded activities in this period","Keine aufgezeichneten Aktivitäten in diesem Zeitraum"))
                else {
                    add(t("Activity dates","Aktivitätsdaten"),t("FIT creation date, as shown in the Calendar. Totals include only available values.","FIT-Erstellungsdatum wie im Kalender. Summen enthalten nur verfügbare Werte."))
                    for(i=0;i<charts.length;i++) {
                        var pc=periodMetric(charts[i])
                        add((de?pc.de:pc.en)+(pc.unit && pc.unit!=="count"?" ("+healthUnit(pc)+")":""),periodMetricText(pc,p.day_count),"",pc,"period_chart")
                    }
                    if(sports.length) {
                        section(t("BY SPORT","NACH SPORT"))
                        for(i=0;i<sports.length;i++) {
                            var sp=sports[i], spBody=sp.count+" "+t(sp.count===1?"activity":"activities",sp.count===1?"Aktivität":"Aktivitäten")
                            if(sp.timed) spBody+=" · "+clock(sp.seconds)
                            if(sp.timed<sp.count) spBody+=" · "+sp.timed+"/"+sp.count+" "+t("timed","mit Zeit")
                            add(de?sp.de:sp.en,spBody,"",{count:sp.count,total:aa.count},"progress")
                        }
                    }
                }
                bpmSection(p.bpm,p.day_count,p.mode==="year")
                pulseSection(p.manual_pulse,p.day_count,p.mode==="year")
                scaleSection(p.scale,p.day_count,p.mode==="year")
                section(t("DAILY HEALTH","TAGESGESUNDHEIT"))
                var healthCharts=hh.charts||[]
                add((hh.days||0)+"/"+p.day_count+" "+t("days with watch readings","Tage mit Messwerten der Uhr"),
                    p.mode==="year"?t("Monthly sums for activity tracking; monthly means for sampled health values. Annual averages weight each recorded day equally; blank months have no available readings.","Monatssummen für Aktivitätstracking; Monatsmittel für Gesundheitsmesswerte. Jahresmittel gewichten jeden erfassten Tag gleich; leere Monate enthalten keine verfügbaren Messwerte."):t("Daily activity-tracking totals; sample means and ranges for health readings. Period averages weight recorded days equally. Gaps mean no available reading.","Tagessummen für Aktivitätstracking; Tagesmittel und Spannweiten für Gesundheitsmesswerte. Zeitraum-Mittelwerte gewichten erfasste Tage gleich. Lücken bedeuten fehlende Messwerte."),"","","hero")
                if(!healthCharts.length) add(((p.scale||{}).count || (p.bpm||{}).count || (p.manual_pulse||{}).count)?t("No watch health readings for this period","Keine Gesundheitsmesswerte der Uhr im Zeitraum"):t("No supported health readings for this period","Keine unterstützten Gesundheitsmesswerte für diesen Zeitraum"))
                breathingSection(healthCharts,p.day_count)
                trainingSection(healthCharts,p.day_count)
                for(i=0;i<healthCharts.length;i++) {
                    var hc=periodMetric(healthCharts[i])
                    if(isCalorie(hc.key) || hc.fitness_trend || hc.training_trend || isBreathing(hc.key)) continue
                    add((de?hc.de:hc.en)+(hc.unit?" ("+(hc.unit==="days"?t("days","Tage"):healthUnit(hc))+")":""),periodMetricText(hc,p.day_count),"",hc,"period_chart")
                }
                var trackedKeys=healthCharts.map(function(m){return m.key})
                var trackedNames=[["steps","Steps","Schritte"],["walking_distance","Distance walked","Gehstrecke"],["floors_climbed","Floors climbed (est.)","Etagen (geschätzt)"],["intensity_minutes","Intensity minutes","Intensitätsminuten"]]
                for(i=0;i<trackedNames.length;i++) {
                    var tn=trackedNames[i]
                    if(trackedKeys.indexOf(tn[0])<0)
                        add(de?tn[2]:tn[1],t("No supported readings in this period","Keine unterstützten Messwerte in diesem Zeitraum"))
                }
                calorieSection(healthCharts,p.day_count)
                fitnessSection(healthCharts,p.day_count)
                if(healthCharts.some(function(m){return m.health_total}))
                    add(t("Activity-tracking totals","Aktivitätstracking-Summen"),t("Based on recorded monitoring values; floors are estimated from daily ascent. Missing days are blank; recorded days may be incomplete.","Basiert auf erfassten Monitoring-Werten; Etagen werden aus Tagesaufstieg geschätzt. Fehlende Tage bleiben leer; erfasste Tage können unvollständig sein."))
                if(healthCharts.length) add(t("Chart guide","Diagrammhinweis"),p.mode==="year"?t("Months 01–12. Bars: monthly totals; sampled health line: monthly mean; fitness/load/recovery: last recorded value in month; readiness: monthly mean of latest daily scores; whiskers: range of daily values within that month. Stacked status bars count recorded days in each category.","Monate 01–12. Balken: Monatssummen; Messwertlinie: Monatsmittel; Fitness/Belastung/Erholung: letzter Monatswert; Trainingsbereitschaft: Monatsmittel der letzten Tageswerte; Striche: Spanne der Tageswerte im Monat. Gestapelte Statusbalken zählen erfasste Tage je Kategorie."):t("Bars: daily totals; line: daily value; vertical whiskers: recorded daily min/max. Status dots or coloured tiles show recorded categories.","Balken: Tagessummen; Linie: Tageswert; vertikale Striche: erfasstes Tagesminimum/-maximum. Statuspunkte oder farbige Felder zeigen erfasste Kategorien."))
            }
        } else if(page===7) {
            if(scaleSelection) {
                add(t("Back to scale files","Zurück zu Waagendateien"),"","scale")
                add(scaleSelection.file,scaleSelection.profile==="csv"?t("Single exported account","Exportiertes Einzelkonto"):scaleSelection.profile.indexOf("unknown-")===0?t("Unassigned reading","Nicht zugeordnete Messung"):t("Profile in this FIT file","Profil in dieser FIT-Datei")+" "+scaleSelection.profile,"","","hero")
                if(scaleSelection.id)
                    add(scaleSelection.included?t("Remove from my health history","Aus meinem Gesundheitsverlauf entfernen"):t("Include in my health history","In meinen Gesundheitsverlauf aufnehmen"),
                        scaleSelection.included?t("This report is included in Daily Health, Calendar and Statistics.","Dieser Bericht ist in Tagesgesundheit, Kalender und Statistik enthalten."):t("Only select reports and profiles that contain your own measurements. Selected sources are combined.","Nur Berichte und Profile mit eigenen Messwerten auswählen. Ausgewählte Quellen werden zusammengeführt."),"scale_include",scaleSelection)
                for(i=0;i<3;i++) {
                    var n=[7,30,365][i]
                    add((n===scaleDays?"✓  ":"")+n+" "+t("days","Tage"),t("Ending on the last recorded date","Bis zum letzten Aufzeichnungstag"),"scale_days",n)
                }
                var sr=scaleResult||{}
                if(sr.loading) add(t("Reading…","Lese…"))
                else if(sr.error || !sr.start) add(t("File changed or unavailable","Datei geändert oder nicht verfügbar"))
                else {
                    add(dateText(sr.start)+" – "+dateText(sr.end),sr.count+" "+t("recordings · metric units","Messungen · metrische Einheiten"),"","","hero")
                    for(i=0;i<(sr.metrics||[]).length;i++) {
                        var sm=sr.metrics[i], sv=sm.measured
                        add((de?sm.de:sm.en)+" ("+sm.unit+")",t("Latest","Letzter Wert")+" "+scaleValue(sv.latest)+" "+sm.unit+" · "+sv.date.replace("T"," ")+"\n"+sv.count+" "+t("recordings","Messungen"),"",sm,"chart")
                    }
                    add(t("Recorded measurements only","Nur aufgezeichnete Messwerte"),t("Files and FIT profiles remain separate; no inferred body composition, ratings or recommendations.","Dateien und FIT-Profile bleiben getrennt; keine berechnete Körperzusammensetzung, Bewertung oder Empfehlung."))
                }
            } else {
                add(t("Back to devices","Zurück zu Geräten"),"","devices")
                add(t("Scale measurements","Waagenmesswerte"),"Garmin Index / Index S2","","","hero")
                add(t("Manual measurements","Manuelle Messwerte"),t("Enter weight","Gewicht erfassen"),"manual_open",currentDay)
                add(t("Direct Wi-Fi sync unavailable","Direkter WLAN-Sync nicht verfügbar"),t("The scale sends Wi-Fi measurements to Garmin Connect. No verified local protocol is available; openExpress does not connect to Garmin servers.","Die Waage sendet WLAN-Messwerte an Garmin Connect. Kein verifiziertes lokales Protokoll; openExpress verbindet sich nicht mit Garmin-Servern."))
                add(t("Import existing files","Vorhandene Dateien importieren"),t("Copy an English Garmin Connect Weight CSV (explicit kg/lb units) or a weight FIT file to the private Scale folder. No upload by this app.","Englische Garmin-Connect-Gewichts-CSV (mit kg/lb) oder Gewichts-FIT-Datei in den privaten Ordner Scale kopieren. Kein Upload durch diese App.")+"\n~/.local/share/openexpress.private/inbox/Scale/")
                add(t("Refresh scale files","Waagendateien aktualisieren"),"","scale")
                if(scaleSources.loading) add(t("Reading…","Lese…"))
                else {
                    var sources=scaleSources.sources||[], si=scaleSources.issues||[]
                    if(sources.length) add(t("My health history","Mein Gesundheitsverlauf"),(scaleSources.included||0)+" "+t("included sources · open a report to include or remove it","einbezogene Quellen · Bericht öffnen, um ihn aufzunehmen oder zu entfernen"))
                    if(scaleSources.missing) add(t("Selected reports unavailable","Ausgewählte Berichte fehlen"),scaleSources.missing+" "+t("missing or changed · reselect replacements","fehlend oder geändert · Ersatz erneut auswählen"))
                    if(scaleSources.included || scaleSources.missing) add(t("Clear included sources","Einbezogene Quellen zurücksetzen"),t("Removes selections, not files.","Entfernt nur die Auswahl, keine Dateien."),"scale_clear")
                    for(i=0;i<sources.length;i++) {
                        var source=sources[i]
                        var profile=source.profile==="csv"?t("CSV report","CSV-Bericht"):source.profile.indexOf("unknown-")===0?t("Unassigned FIT reading","Nicht zugeordnete FIT-Messung"):t("FIT file profile","FIT-Dateiprofil")+" "+source.profile
                        add(source.file,(source.included?t("Included · ","Einbezogen · "):"")+profile+" · "+source.count+" "+t("measurements","Messungen")+" · "+source.latest.replace("T"," "),"scale_file",source)
                    }
                    if(!sources.length) add(t("No scale reports yet","Noch keine Waagenberichte"))
                    for(i=0;i<si.length;i++) {
                        var issue=si[i]
                        add(issue.code==="skipped"?t("Rows skipped","Zeilen übersprungen")+" ("+issue.count+")":issue.code==="limit"?t("File or profile limit reached","Datei- oder Profillimit erreicht"):t("Unsupported or unreadable scale file","Nicht unterstützte oder unlesbare Waagendatei"),issue.file)
                    }
                }
            }
        } else if(page===8) {
            if(scaleSelection) {
                add(t("Back to blood pressure files","Zurück zu Blutdruckdateien"),"","bpm")
                add(scaleSelection.file,scaleSelection.profile==="csv"?t("Single exported account","Exportiertes Einzelkonto"):scaleSelection.profile.indexOf("unknown-")===0?t("Unassigned reading","Nicht zugeordnete Messung"):t("Profile in this FIT file","Profil in dieser FIT-Datei")+" "+scaleSelection.profile,"","","hero")
                if(scaleSelection.id)
                    add(scaleSelection.included?t("Remove from my health history","Aus meinem Gesundheitsverlauf entfernen"):t("Include in my health history","In meinen Gesundheitsverlauf aufnehmen"),
                        scaleSelection.included?t("This report is included in Daily Health, Calendar and Statistics.","Dieser Bericht ist in Tagesgesundheit, Kalender und Statistik enthalten."):t("Only select reports and profiles that contain your own measurements.","Nur Berichte und Profile mit eigenen Messwerten auswählen."),"bpm_include",scaleSelection)
                for(i=0;i<3;i++) {
                    var bpDays=[7,30,365][i]
                    add((bpDays===scaleDays?"✓  ":"")+bpDays+" "+t("days","Tage"),t("Ending on the last recorded date","Bis zum letzten Aufzeichnungstag"),"scale_days",bpDays)
                }
                var bpResult=scaleResult||{}
                if(bpResult.loading) add(t("Reading…","Lese…"))
                else if(bpResult.error || !bpResult.start) add(t("File changed or unavailable","Datei geändert oder nicht verfügbar"))
                else {
                    add(dateText(bpResult.start)+" – "+dateText(bpResult.end),"","","","hero")
                    bpmSection(bpResult,scaleDays,false,true)
                }
            } else {
                add(t("Back to devices","Zurück zu Geräten"),"","devices")
                add("Garmin Index BPM",t("Local blood pressure history","Lokaler Blutdruckverlauf"),"","","hero")
                add(t("Manual measurements","Manuelle Messwerte"),t("Enter blood pressure or pulse","Blutdruck oder Puls erfassen"),"manual_open",currentDay)
                add(t("Bluetooth · experimental","Bluetooth · experimentell"),t("If the paired monitor exposes compatible Garmin file transfer, use Bluetooth sync under Devices. Physical hardware support is unverified. No direct Wi-Fi synchronization.","Bei kompatibler Garmin-Dateiübertragung des gekoppelten Messgeräts Bluetooth-Sync unter Geräte verwenden. Hardware nicht verifiziert. Kein direkter WLAN-Sync."),"devices")
                add(t("Import existing files","Vorhandene Dateien importieren"),t("Copy an English Garmin Connect Blood Pressure CSV or a blood pressure FIT file into the private folder. No cloud upload by this app.","Englische Garmin-Connect-Blutdruck-CSV oder Blutdruck-FIT-Datei in den privaten Ordner kopieren. Kein Cloud-Upload durch diese App.")+"\n~/.local/share/openexpress.private/inbox/BloodPressure/")
                add(t("Refresh blood pressure files","Blutdruckdateien aktualisieren"),"","bpm")
                if(scaleSources.loading) add(t("Reading…","Lese…"))
                else {
                    var bpSources=scaleSources.sources||[], bpIssues=scaleSources.issues||[]
                    if(bpSources.length) add(t("My health history","Mein Gesundheitsverlauf"),(scaleSources.included||0)+" "+t("included sources · open a report to include or remove it","einbezogene Quellen · Bericht öffnen, um ihn aufzunehmen oder zu entfernen"))
                    if(scaleSources.missing) add(t("Selected reports unavailable","Ausgewählte Berichte fehlen"),scaleSources.missing+" "+t("missing or changed · reselect replacements","fehlend oder geändert · Ersatz erneut auswählen"))
                    if(scaleSources.included || scaleSources.missing) add(t("Clear included sources","Einbezogene Quellen zurücksetzen"),t("Removes selections, not files.","Entfernt nur die Auswahl, keine Dateien."),"bpm_clear")
                    for(i=0;i<bpSources.length;i++) {
                        var bpSource=bpSources[i]
                        var bpProfile=bpSource.profile==="csv"?t("CSV report","CSV-Bericht"):bpSource.profile.indexOf("unknown-")===0?t("Unassigned FIT reading","Nicht zugeordnete FIT-Messung"):t("FIT file profile","FIT-Dateiprofil")+" "+bpSource.profile
                        add(bpSource.file,(bpSource.included?t("Included · ","Einbezogen · "):"")+bpProfile+" · "+bpSource.count+" "+t("measurements","Messungen")+" · "+bpSource.latest.replace("T"," "),"scale_file",bpSource)
                    }
                    if(!bpSources.length) add(t("No blood pressure reports yet","Noch keine Blutdruckberichte"))
                    for(i=0;i<bpIssues.length;i++){
                        var bpIssue=bpIssues[i]
                        add(bpIssue.code==="skipped"?t("Rows skipped","Zeilen übersprungen")+" ("+bpIssue.count+")":bpIssue.code==="limit"?t("File or profile limit reached","Datei- oder Profillimit erreicht"):t("Unsupported or unreadable report","Nicht unterstützter oder unlesbarer Bericht"),bpIssue.file)
                    }
                }
            }
        } else if(page===9) {
            if(!manualDraft) {
                add(t("Back to health","Zurück zu Gesundheit"),"","health")
                add(dateText(manualDay),t("Manual measurements · private","Manuelle Messwerte · privat"),"","","hero")
                add(t("Previous day","Vorheriger Tag"),dateText(shiftDay(manualDay,-1)),"manual_open",shiftDay(manualDay,-1))
                if(manualDay<currentDay) add(t("Next day","Nächster Tag"),dateText(shiftDay(manualDay,1)),"manual_open",shiftDay(manualDay,1))
                add(t("Enter blood pressure","Blutdruck erfassen"),t("Systolic, diastolic, optional pulse","Systolisch, diastolisch, optional Puls"),"manual_new","bpm")
                add(t("Enter pulse","Puls erfassen"),t("Standalone measurement · bpm","Separate Messung · bpm"),"manual_new","pulse")
                add(t("Enter weight","Gewicht erfassen"),"kg","manual_new","scale")
                add(t("Daily health charts","Tagesgesundheit"),dateText(manualDay),"open_daily",manualDay)
                section(t("SAVED ENTRIES","GESPEICHERTE EINTRÄGE"))
                var md=manualData||{}, entries=md.entries||[], listedDays=md.days||[]
                if(md.loading) add(t("Reading…","Lese…"))
                else if(md.error) add(t("Measurements unavailable","Messwerte nicht verfügbar"))
                else {
                    if(!entries.length) add(t("No manual entries for this date","Keine manuellen Messwerte an diesem Datum"))
                    for(i=0;i<entries.length;i++) {
                        var e=entries[i], v=e.values||{}
                        var body=e.kind==="bpm"?bpText(v):e.kind==="scale"?String(v.weight)+" kg":String(v.pulse)+" bpm"
                        add(e.time+" · "+manualLabel(e.kind),body+" · "+t("Tap to edit","Zum Bearbeiten antippen"),"manual_edit",e)
                    }
                    if(listedDays.length) section(t("OTHER RECORDED DATES","WEITERE MESSTAGE"))
                    for(i=0;i<listedDays.length;i++) if(listedDays[i].day!==manualDay)
                        add(dateText(listedDays[i].day),listedDays[i].count+" "+t("entries","Einträge"),"manual_open",listedDays[i].day)
                }
            }
        } else if(page===10) {
            add(t("Back to devices","Zurück zu Geräten"),"","devices")
            if(archiveSelected) {
                add(t("All supplementary FIT files","Alle zusätzlichen FIT-Dateien"),"","fit_archive")
                var ar=archiveResult||{}
                if(ar.loading) add(t("Reading…","Lese…"))
                else if(ar.error) add(t("FIT file unavailable","FIT-Datei nicht verfügbar"))
                else {
                    add(t("FIT type ","FIT-Typ ")+ar.file_type+" · "+ar.category,ar.bytes+" B · "+(ar.created?fitDate(ar.created):t("No creation date","Kein Erstellungsdatum")))
                    if((ar.totals||[]).length){
                        section(t("DEVICE TOTALS","GERÄTESUMMEN"))
                        for(i=0;i<ar.totals.length;i++){
                            var v=ar.totals[i], bits=[]
                            if(present(v.seconds))bits.push(t("Timer ","Timer ")+clock(v.seconds))
                            if(present(v.elapsed_seconds))bits.push(t("Elapsed ","Vergangen ")+clock(v.elapsed_seconds))
                            if(present(v.active_seconds))bits.push(t("Active ","Aktiv ")+clock(v.active_seconds))
                            if(present(v.sport_index))bits.push(t("Sport index ","Sport-Index ")+v.sport_index)
                            if(present(v.metres))bits.push(distance(v.metres))
                            if(present(v.calories))bits.push(v.calories+" kcal")
                            if(present(v.sessions))bits.push(v.sessions+" "+t("sessions","Einheiten"))
                            add(t("Sport code ","Sport-Code ")+(present(v.sport)?v.sport:"?"),bits.join(" · "))
                        }
                        add(t("Cumulative device totals","Kumulative Gerätesummen"),t("These records are not added to daily activity or calorie totals.","Diese Werte werden nicht zu Tagesaktivitäten oder Kaloriensummen addiert."))
                    }
                    if((ar.records||[]).length){
                        section(t("PERSONAL RECORDS","PERSÖNLICHE REKORDE"))
                        for(i=0;i<ar.records.length;i++){
                            var rec=ar.records[i]
                            add(t("Sport / metric code ","Sport- / Metrik-Code ")+rec.sport+" / "+rec.metric_code,t("Stored value (unscaled): ","Gespeicherter Wert (unskaliert): ")+(present(rec.record_raw)?rec.record_raw:"?")+(present(rec.distance_raw)?" · "+t("distance field ","Distanzfeld ")+rec.distance_raw:""))
                        }
                    }
                    if((ar.community_metrics||[]).length){
                        section(t("COMMUNITY-DOCUMENTED METRICS","COMMUNITY-DOKUMENTIERTE METRIKEN"))
                        add(t("Stored supplemental estimates","Gespeicherte Zusatzschätzungen"),t("Community FIT profile; not a new measurement. Backup data stay separate from the health timeline. Raw altitude units and HRV array dates are unconfirmed.","Community-FIT-Profil; keine neue Messung. Sicherungsdaten bleiben vom Gesundheitsverlauf getrennt. Rohe Höheneinheiten und HRV-Array-Daten sind unbestätigt."))
                        for(i=0;i<ar.community_metrics.length;i++){
                            var cm=ar.community_metrics[i], parts=[]
                            if(cm.timestamp)parts.push(fitDate(cm.timestamp))
                            if(cm.sleep_start && cm.sleep_end)parts.push(fitDate(cm.sleep_start)+" – "+fitDate(cm.sleep_end))
                            for(var ci=0;ci<cm.values.length;ci++){
                                var cv=cm.values[ci]
                                var val=Array.isArray(cv.value)?cv.value.map(function(x){return x===null?"–":String(x)}).join(", "):cv.unit==="s"?clock(cv.value):String(cv.value)
                                parts.push(cv.label+": "+val+(cv.unit==="s"?"":" "+cv.unit))
                            }
                            if(cm.array_dates_unknown)parts.push(t("Stored array order; dates unknown","Gespeicherte Array-Reihenfolge; Daten unbekannt"))
                            add(cm.name,parts.join("\n"))
                        }
                        if(ar.community_metrics_truncated)add(t("Additional records retained in original FIT","Weitere Datensätze im Original-FIT gespeichert"))
                    }
                    var profiles=ar.metric_profiles||[]
                    if(profiles.length){
                        section(t("METRIC STRUCTURE","METRIKSTRUKTUR"))
                        add(t("FIT field definitions","FIT-Felddefinitionen"),t("Unmapped fields have no verified names or units. Values remain in the private archive, not in health graphs.","Nicht zugeordnete Felder haben keine bestätigten Namen oder Einheiten. Werte bleiben im privaten Archiv, nicht in Gesundheitsdiagrammen."))
                        for(i=0;i<profiles.length;i++){
                            var profile=profiles[i]
                            add(t("Message ","Nachricht ")+profile.message,profile.count+" × · "+(profile.observed_layout?t("Matches Instinct 2S diagnostic layout","Entspricht Instinct 2S-Diagnosestruktur"):t("Unmapped layout","Nicht zugeordnete Struktur"))+"\n"+profile.fields.map(function(f){return "#"+f.number+" · "+f.base_type+" · "+f.size+" B"+(f.timestamp?" · FIT "+t("timestamp","Zeitstempel"):"")}).join(" | "))
                        }
                    }
                    if((ar.timestamp_ranges||[]).length){
                        for(i=0;i<ar.timestamp_ranges.length;i++){
                            var ts=ar.timestamp_ranges[i]
                            add(t("FIT timestamp range · message ","FIT-Zeitstempelbereich · Nachricht ")+ts.message,ts.count+" · "+fitDate(ts.first)+" – "+fitDate(ts.last))
                        }
                    }
                    if(archiveRaw && (ar.field_stats||[]).length) detailCard(t("Decoded field coverage","Dekodierte Feldabdeckung"),t("Valid / invalid elements (not health values)","Gültige / ungültige Elemente (keine Gesundheitswerte)"),ar.field_stats.map(function(f){return f.message+" #"+f.field+" · "+f.records+" × · "+f.valid+" / "+f.invalid}),"fit-field-coverage")
                    add(t("Message definitions","Nachrichtendefinitionen"),(ar.messages||[]).map(function(m){return m.id+" × "+m.count}).join(" · "))
                    add(archiveRaw?t("Hide unscaled FIT fields","Unskalierte FIT-Felder ausblenden"):t("Show unscaled FIT fields","Unskalierte FIT-Felder anzeigen"),t("Private local inspection only. Unknown fields have no verified units or interpretation.","Nur lokale private Prüfung. Unbekannte Felder haben keine verifizierten Einheiten oder Bedeutung."),"fit_raw")
                    if(archiveRaw) for(i=0;i<(ar.raw||[]).length;i++) {
                        var rec=ar.raw[i]
                        add(t("Message ","Nachricht ")+rec.message,(rec.fit_timestamp?fitDate(rec.fit_timestamp)+" · ":"")+rec.fields.map(function(f){return "#"+f[0]+": "+JSON.stringify(f[1])}).join(" · "))
                    }
                    if(archiveRaw && ar.raw_truncated)add(t("Preview limited","Vorschau begrenzt"),t("The complete original FIT is retained locally.","Die vollständige FIT-Originaldatei bleibt lokal gespeichert."))
                }
            } else {
                add(t("Private FIT archive","Privates FIT-Archiv"),(d.archive_count||0)+" "+t("supplemental files · not counted as workouts","zusätzliche Dateien · nicht als Aktivitäten gezählt"),"","","hero")
                for(i=0;i<(d.archive||[]).length;i++){
                    var row=d.archive[i]
                    add("FIT "+row.file_type+" · "+row.category,(row.created?fitDate(row.created)+" · ":"")+row.bytes+" B · "+t("Messages: ","Nachrichten: ")+row.messages.map(function(m){return m.id}).join(", "),"fit_archive_open",row)
                }
                if((d.archive_count||0)>(d.archive||[]).length)add(t("List limited to 300 files","Liste auf 300 Dateien begrenzt"))
            }
        } else if(page===2) {
            add(t("Optional device services","Optionale Gerätedienste"),t("The Click alone is a local viewer. For USB, Bluetooth and PDF export, use the matching verified release ZIP and install-store-helpers.sh. See the project documentation; no services are installed automatically.","Das Click-Paket ist ein lokaler Betrachter. Für USB, Bluetooth und PDF-Export das passende verifizierte Release-ZIP und install-store-helpers.sh verwenden. Siehe Projektdokumentation; Dienste werden nicht automatisch installiert."))
            diagnosticControls()
            if(d.archive_count) add(t("Additional FIT data","Zusätzliche FIT-Daten"),d.archive_count+" "+t("local archived files","lokal archivierte Dateien"),"fit_archive")
            var gp=info.gpx||{}, gpBusy=gpxRequesting || gp.code==="queued" || gp.code==="running"
            var gb=info.gpx_ble||{}, gbActive=gpxBleRequesting || gb.code==="queued" || gb.code==="running"
            var b=bluetooth, active=gbActive || !!b.pending || ["connecting","reading","importing","gpx-running"].indexOf(b.code)>=0
            var usbGroup=deviceGroup(l.model,l.group)
            var ua=info.usb_attempt||{}
            function usbRows(group) {
            var match=!!l.id && usbGroup===group
            if(group==="watch" || match) add(match?(l.model||"Garmin USB"):"Garmin USB",message(match||!l.id?l.code:"waiting")+(match&&l.backend?"   ·   "+l.backend:""),"","","hero","usb-status-"+group)
            if(group==="watch" || match) {
                if(l.code!=="offline") add(t("USB helper version","USB-Dienstversion"),l.helper_build||t("Not reported · install the complete ZIP","Nicht gemeldet · vollständige ZIP installieren"))
            }
            if(ua.requested && (ua.group||"watch")===group) {
                var scanMode=ua.mode==="verify"?t("Verify all files","Alle Dateien prüfen"):ua.mode==="auto"?t("Automatic sync","Automatisch synchronisieren"):t("Sync now","Jetzt synchronisieren")
                var attemptText=scanMode+" · "+new Date(ua.requested*1000).toLocaleString()
                var attemptState=message(ua.error||ua.code)
                if(ua.started) attemptText+=" · "+t("Started ","Gestartet ")+new Date(ua.started*1000).toLocaleTimeString()
                if(ua.finished) attemptText+=" · "+t("Ended ","Beendet ")+new Date(ua.finished*1000).toLocaleTimeString()
                add(t("Latest USB attempt","Letzter USB-Versuch")+" · "+attemptState,attemptText)
                if(ua.code==="failed") add(t("Last completed import unchanged","Letzter abgeschlossener Import unverändert"),(ua.phase?t("Phase: ","Phase: ")+ua.phase+" · ":"")+(ua.error_class?ua.error_class+" · ":"")+(present(ua.exit_code)?t("Exit code: ","Exit-Code: ")+ua.exit_code:""))
                if(ua.code==="queued") add(t("Waiting for USB scan","Warte auf USB-Prüfung"),t("Keep the selected watch connected","Die gewählte Uhr angeschlossen lassen"))
            }
            if(match) {
                add("USB "+l.bus+" / "+l.addr+"   ·   "+l.id.slice(0,6),(l.firmware?"Firmware "+l.firmware:"")+(present(l.space)?"   ·   "+l.space+" GiB "+t("free","frei"):""))
                if(l.transport==="mass") add(t("USB Mass Storage","USB-Massenspeicher"),t("Read-only FIT import; MTP is not needed","FIT-Import ohne Schreibzugriff; MTP nicht nötig"))
                if(l.code==="mass-mount-required" || l.code==="mass-mount-failed") add(t("Mount Garmin storage","Garmin-Speicher einhängen"),t("In the extracted ZIP run bash mount-garmin.sh; then Sync now.","Im entpackten ZIP bash mount-garmin.sh ausführen; danach synchronisieren."))
                if(l.code==="importing" || l.code==="reading") {
                    var stages={detecting:t("Detecting device","Gerät erkennen"),mounting:t("Mounting read-only","Schreibgeschützt einhängen"),opening:t("Opening storage","Speicher öffnen"),listing:t("Listing FIT files","FIT-Dateien auflisten"),copying:t("Copying FIT files","FIT-Dateien kopieren")}
                    add(t("Progress","Fortschritt"),(stages[l.phase]||"")+"   "+(l.count||0)+" / "+(l.total||0))
                }
                else if(!gpBusy && !info.usb_pending && l.helper_build!=="0.52.11") {
                    add(t("Update USB helper","USB-Dienst aktualisieren"),t("Run install-store-helpers.sh from the verified complete 0.52.11 ZIP after installing the matching Click.","install-store-helpers.sh aus dem verifizierten vollständigen 0.52.11-ZIP nach Installation des passenden Click ausführen."))
                }
                else if(!gpBusy && !info.usb_pending) {
                    add(t("Sync now","Jetzt synchronisieren"),"","sync",l.id)
                    add(t("Verify all files","Alle Dateien prüfen"),t("Read files again and search all Garmin subfolders","Dateien erneut lesen und alle Garmin-Unterordner durchsuchen"),"verify",l.id)
                }
                if(l.stable && !l.trusted) add(t("Trust this device","Diesem Gerät vertrauen"),t("Sync automatically on connection","Beim Anschließen automatisch synchronisieren"),"trust",l.id)
                if(!l.stable) add(t("Manual sync only","Nur manueller Sync"),t("No stable serial number","Keine stabile Seriennummer"))
            } else if(group==="watch") add(t("USB setup","USB-Einrichtung"),t("Install the helper from the ZIP. Connect one watch via OTG in data transfer mode.","Dienst aus dem ZIP installieren. Eine Uhr per OTG im Datenübertragungsmodus anschließen."))
            if(match) for(var n=0;n<d.notes.length;n++) add("GarminDevice.xml",d.notes[n])
            var trusted=(info.trusted||[]).filter(function(x){return deviceGroup(x.label)===group})
            for(var j=0;j<trusted.length;j++) add(trusted[j].label,t("Remove trust","Vertrauen entfernen"),"forget",trusted[j].id)
            var r=info.last||{}
            if(r.finished && (r.group||"watch")===group) {
                section(t("LAST COMPLETED IMPORT","LETZTER ABGESCHLOSSENER IMPORT"))
                add(new Date(r.finished*1000).toLocaleString(),r.added+t(" new · "," neu · ")+r.skipped+t(" known · "," bekannt · ")+r.failed+t(" failed"," fehlerhaft")+(r.ignored?" · "+r.ignored+t(" excluded"," ausgeschlossen"):"")+(r.unrecognized?" · "+r.unrecognized+t(" unrecognized"," nicht zugeordnet"):""))
                if(present(r.wellness_added)) add(t("Imported content","Importierte Inhalte"),(r.activities_added||0)+" "+t("new activities","neue Aktivitäten")+(present(r.activities_known)?" · "+r.activities_known+" "+t("known activities","bekannte Aktivitäten"):"")+" · "+(r.snapshots_added||0)+" "+t("new snapshots","neue Snapshots")+(present(r.snapshots_known)?" · "+r.snapshots_known+" "+t("known snapshots","bekannte Snapshots"):"")+" · "+(r.wellness_added||0)+" "+t("new health files","neue Gesundheitsdateien")+(present(r.wellness_known)?" · "+r.wellness_known+" "+t("known health files","bekannte Gesundheitsdateien"):"")+(r.bpm_added?" · "+r.bpm_added+" "+t("BP files","Blutdruckdateien"):""))
                if(present(r.catalog_folder_count)) {
                    var usbLines=(r.file_catalog||[]).map(function(c){
                        return c.folder+" · "+c.total+" FIT · "+((c.activity_added||0)+(c.activity_known||0))+" "+t("activities","Aktivitäten")+" · "+((c.snapshot_added||0)+(c.snapshot_known||0))+" "+t("snapshots","Snapshots")+" · "+(c.failed||0)+" "+t("failed","fehlerhaft")+(c.ignored?" · "+c.ignored+" "+t("excluded","ausgeschlossen"):"")+(c.unrecognized?" · "+c.unrecognized+" "+t("unrecognized","nicht zugeordnet"):"")
                    })
                    var usbTitle=r.recovery_scan?t("Full USB recovery scan","Vollständiger USB-Wiederherstellungsscan"):t("USB file catalog","USB-Dateikatalog")
                    detailCard(usbTitle,r.catalog_folder_count+" "+t("folders containing FIT files · tap for details","Ordner mit FIT-Dateien · Details öffnen"),usbLines,"usb-catalog-"+group)
                    if(group==="watch" && !(r.activities_added||r.activities_known))
                        add(t("No activity recognized over USB","Keine Aktivität per USB erkannt"),t("No ordinary activity was recognized in the scanned FIT files. The watch history may retain summaries even if the original FIT is no longer available.","Keine gewöhnliche Aktivität in den gelesenen FIT-Dateien erkannt. Der Uhrenverlauf kann Zusammenfassungen speichern, auch wenn die ursprüngliche FIT-Datei nicht mehr verfügbar ist."))
                    candidateDetails(r.activity_candidates||[],"usb-candidates-"+group)
                }
                if(present(r.unique_files)) add(t("Verified FIT payloads","Geprüfte FIT-Dateien"),uniqueText(r))
                if(r.metrics_added||r.metrics_known||r.auxiliary_added||r.auxiliary_known) add(t("Additional FIT files retained","Zusätzliche FIT-Dateien gespeichert"),(r.metrics_added||0)+" / "+(r.metrics_known||0)+" "+t("metrics new / known","Metriken neu / bekannt")+" · "+(r.auxiliary_added||0)+" / "+(r.auxiliary_known||0)+" "+t("other new / known","andere neu / bekannt"),"fit_archive")
                findings(r,"usb-findings-"+group)
            }
            }
            function bluetoothRows(group) {
            var devices=(b.devices||[]).filter(function(x){return deviceGroup(x.name,x.group,x.gps)===group})
            var bl=info.ble_last||{}
            var current=group===(b.group||deviceGroup(b.model)) && b.code!=="gpx-running"
            var ownActive=active && current && !gbActive
            if(group==="watch" || devices.length) add(current&&b.model?b.model:"Garmin Bluetooth",active&&!current?t("Another Bluetooth operation is running","Anderer Bluetooth-Vorgang läuft"):bleMessage(current?(b.code==="ready"&&!devices.length?"no-watch":b.code):(devices.length?"ready":"no-watch")),"","","hero","ble-status-"+group)
            if(ownActive) add(t("Files processed","Dateien verarbeitet"),(b.count||0)+" / "+(b.total||0), "",
                {count:b.count||0,total:b.total||0},"progress")
            if(ownActive && present(b.snapshots_added))
                add(t("New imports","Neue Importe"),(b.activities_added||0)+" "+t("activities","Aktivitäten")+" · "+(b.snapshots_added||0)+" "+t("snapshots","Snapshots")+" · "+(b.wellness_added||0)+" "+t("health files","Gesundheitsdateien")+(b.bpm_added?" · "+b.bpm_added+" "+t("BP files","Blutdruckdateien"):""))
            if(!devices.length && group==="watch") add(t("Bluetooth setup","Bluetooth-Einrichtung"),t("Put the watch in phone pairing mode and pair it in system Bluetooth settings. Install the helper from the ZIP.","Uhr in den Telefon-Kopplungsmodus versetzen und in den Bluetooth-Systemeinstellungen koppeln. Dienst aus dem ZIP installieren."))
            if(!devices.length && group==="bpm") add(t("No paired blood pressure monitor","Kein gekoppeltes Blutdruckmessgerät"),t("Compatible Garmin file transfer only; physical support is unverified.","Nur kompatibler Garmin-Dateitransfer; Hardware nicht verifiziert."))
            if(current && b.stage) add(t("Sync stage","Sync-Phase"),(b.stage==="activity-link-wait"?t("Listening for activity file announcements","Warte auf Aktivitäts-Dateimeldungen"):b.stage==="explore-read"?t("Reading historical activity summaries","Historische Aktivitätszusammenfassungen werden gelesen"):b.stage==="watch-sync-wait"?t("Waiting for watch sync — start sync on the watch now","Warte auf Uhrensync — jetzt Sync an der Uhr starten"):b.stage)+(b.transport?" · "+b.transport:""),"","","","ble-stage-"+group)
            if(group==="watch") {
                var cc=b.companion_config||{}, cs=b.companion||{}
                if(cs.commands_received) {
                    add(t("Music command results","Musiksteuerungs-Ergebnisse"),t("Next","Weiter")+": "+(cs.next_dispatched||0)+" "+t("sent","gesendet")+" · "+(cs.next_changed||0)+" "+t("changed","gewechselt")+" · "+(cs.next_restarted||0)+" "+t("restarted","neu gestartet")+" · "+(cs.next_unchanged||0)+" "+t("unchanged","unverändert")+"\n"+t("Previous","Zurück")+": "+(cs.previous_dispatched||0)+" "+t("sent","gesendet")+" · "+(cs.previous_changed||0)+" "+t("changed","gewechselt")+" · "+(cs.previous_restarted||0)+" "+t("restarted","neu gestartet")+" · "+(cs.previous_unchanged||0)+" "+t("unchanged","unverändert")+"\n"+t("Unverified or superseded","Nicht bestätigt oder überholt")+": "+((cs.next_unverified||0)+(cs.previous_unverified||0)+(cs.next_superseded||0)+(cs.previous_superseded||0)))
                }
                var wt=b.weather_test||{}
                var testBusy=wt.result==="queued"||wt.result==="running"
                var testLabels={"queued":t("Queued","Vorgemerkt"),"running":t("In progress","Läuft"),"acknowledged":t("FIT transfer acknowledged · display not verified","FIT-Übertragung bestätigt · Anzeige nicht geprüft"),"failed":t("Test incomplete","Test unvollständig"),"cancelled":t("Cancelled","Abgebrochen")}
                var outcomeLabels={"pending":t("Pending","Ausstehend"),"sent":t("Sent","Gesendet"),"sending":t("Sending","Wird gesendet"),"acknowledged":t("Acknowledged","Bestätigt"),"rejected":t("Rejected","Abgelehnt"),"timeout":t("Timed out","Zeitüberschreitung"),"unsupported":t("Not advertised","Nicht angekündigt"),"unavailable":t("Unavailable","Nicht verfügbar")}
                if(wt.requested_utc_ms) {
                    var testBody=(testLabels[wt.result]||wt.result)+" · "+new Date(wt.requested_utc_ms).toLocaleTimeString()
                    if(testBusy) testBody+=" · "+(wt.phase||"")
                    if(wt.reason) testBody+=" · "+wt.reason
                    testBody+="\n"+t("Location","Standort")+": "+(outcomeLabels[wt.location]||wt.location||"—")+" · "+t("FIT","FIT")+": "+(outcomeLabels[wt.fit]||wt.fit||"—")
                    testBody+="\n"+t("Definition / data ACKs","Definitions- / Datenbestätigungen")+": "+(wt.weather_definition_acks||0)+" / "+(wt.weather_data_acks||0)
                    add(t("Last weather synchronization test","Letzter Wetter-Synchronisationstest"),testBody,"","","","weather-test-result")
                }
                if(cc.device) {
                    var cst=cs.state||"waiting-device"
                    var cLabel=cst==="connected"?t("Connected","Verbunden"):cst==="connecting"?t("Connecting","Verbindet"):cst==="paused-for-sync"?t("Paused for sync","Für Sync pausiert"):cst==="retry-wait"?t("Reconnecting","Verbindet erneut"):t("Waiting for watch","Warte auf Uhr")
                    add(t("Companion connection · experimental","Begleitverbindung · experimentell"),cLabel+(cs.retry_seconds?" · "+cs.retry_seconds+" s":"")+(cs.error?" · "+cs.error:"")+(cs.connected_seconds?"\n"+t("Connected for","Verbunden seit")+" "+Math.floor(cs.connected_seconds/60)+" min":"")+((cs.link_failures||cs.intentional_disconnects)?"\n"+t("Unexpected / intentional disconnects","Unerwartete / geplante Trennungen")+": "+(cs.link_failures||0)+" / "+(cs.intentional_disconnects||0):""))
                    var on=t("On","An"), off=t("Off","Aus")
                    var featureSummary=t("Music","Musik")+": "+(cc.music?on:off)+" · "+t("Calls","Anrufe")+": "+(cc.calls?on:off)+" · "+t("Weather","Wetter")+": "+(cc.weather?on:off)+" · "+t("Notifications","Benachrichtigungen")+": "+(cc.notifications?on:off)
                    if(!cc.music&&!cc.calls&&!cc.weather&&!cc.notifications&&!cc.findphone) featureSummary+="\n"+t("No companion services enabled. Enable the features below.","Keine Funktionen aktiviert. Gewünschte Funktionen unten einschalten.")
                    featureSummary+=" · "+t("Find phone","Telefon finden")+": "+(cc.findphone?on:off)
                    add(t("Companion services","Begleitfunktionen"),featureSummary,"","","","companion-features")
                    if(cc.weather) {
                        add(t("Test weather synchronization","Wetter-Synchronisation testen"),
                            testBusy?t("Test in progress; wait for its result","Test läuft; auf Ergebnis warten"):t("Send cached location, allow a short settling interval, then send FIT forecast. Normal settings are preserved.","Gespeicherten Standort senden, kurz warten, dann FIT-Vorhersage senden. Normale Einstellungen bleiben erhalten."),
                            testBusy?"":"ble_weather_test",cc.device,"","weather-test-action")
                        if(!wt.requested_utc_ms) add(t("Weather test result","Wetter-Testergebnis"),t("No dedicated test recorded yet. Regular weather transfers are counted separately.","Noch kein eigener Test aufgezeichnet. Reguläre Wetterübertragungen werden getrennt gezählt."))
                    }
                    if(cc.music&&cc.calls) {
                        add(t("Resume music after calls","Musik nach Anrufen fortsetzen"),
                            (cc.music_resume===true?on:off)+" · "+t("Prefer native recovery; wait at least 12 seconds after calls. Correlate delayed SMS signals for up to 15 seconds after a verified post-call pause.","Natürliche Fortsetzung bevorzugen; nach Anrufen mindestens 12 Sekunden warten. Verzögerte SMS-Signale bis 15 Sekunden nach einer bestätigten Pause berücksichtigen."),
                            "ble_music_resume",cc.music_resume!==true,"","music-resume-toggle")
                        add(t("Resume music after standalone SMS","Musik nach einzelnen SMS fortsetzen"),
                            (cc.music_resume_sms===true?on:off)+" · "+t("Optional recovery after a detected SMS interrupts playing music. Only arrival time is used.","Optionale Fortsetzung nach einer erkannten SMS-Unterbrechung. Nur der Eingangszeitpunkt wird verwendet."),
                            "ble_music_resume_sms",cc.music_resume_sms!==true,"","sms-resume-toggle")
                        if(cc.music_resume===true||cc.music_resume_sms===true) {
                            add(t("SMS interruption detection","SMS-Unterbrechungserkennung"),t("Signal listener","Signalüberwachung")+": "+(cs.sms_signal_state||"disabled")+" · "+t("SMS signals observed","Beobachtete SMS-Signale")+": "+(cs.sms_signals_received||0))
                            if(cs.music_resume_delayed_state&&cs.music_resume_delayed_state!=="idle")
                                add(t("Delayed SMS recovery","Verzögerte SMS-Fortsetzung"),(cs.music_resume_delayed_state||"")+" · "+t("Correlated","Zugeordnet")+": "+(cs.music_resume_delayed_sms_correlated||0)+(cs.music_resume_delayed_sms_ms!==undefined?" · "+(cs.music_resume_delayed_sms_ms/1000).toFixed(1)+" s":""))
                            add(t("Music resumption","Musik-Fortsetzung"),
                            t("Call lifecycle","Anrufstatus")+": "+(cs.call_lifecycle_busy===true?t("Call in progress","Anruf läuft"):cs.call_lifecycle_busy===false?t("No active call","Kein aktiver Anruf"):t("Unknown","Unbekannt"))+" · "+(cs.music_resume_state||"idle")+"\n"+t("Play attempts / observed / stable","Startversuche / beobachtet / stabil")+": "+(cs.music_resume_attempted||0)+" / "+(cs.music_resume_observed||0)+" / "+(cs.music_resume_stable||0)+"\n"+t("Status-only / interrupted","Nur Status / unterbrochen")+": "+(cs.music_resume_stable_status_only||0)+" / "+(cs.music_resume_interrupted||0)+(cs.music_resume_last_result?" · "+cs.music_resume_last_result:"")+(cs.music_resume_stability_ms!==undefined?" · "+(cs.music_resume_stability_ms/1000).toFixed(1)+" s":"")+(cs.music_resume_cause?"\n"+t("Recovery trigger","Auslöser")+": "+cs.music_resume_cause:""))
                        }
                    }
                    if(cc.music) {
                        add(t("Music controls","Musiksteuerung"),(cs.music_peer?t("Watch music supported","Uhr unterstützt Musik"):t("Waiting for watch music capability","Warte auf Musikfunktion der Uhr"))+" · "+(cs.player_available?t("Player available","Player verfügbar"):t("No active compatible player","Kein kompatibler Player"))+"\n"+(cs.commands_applied||0)+" / "+(cs.commands_received||0)+" "+t("commands dispatched","Befehle gesendet"))
                        if(cs.player_available) add(t("Music timing","Musik-Zeitangaben"),(cs.duration_available?t("Duration available","Titellänge verfügbar"):t("Duration unavailable from player","Titellänge vom Player nicht verfügbar"))+" · "+(cs.position_available?t("Position available","Position verfügbar"):t("Position unavailable from player","Position vom Player nicht verfügbar"))+(cs.position_nanoseconds?" · "+t("Nanosecond position corrected","Nanosekunden-Position korrigiert"):cs.position_unit_pending?" · "+t("Checking position units","Positionseinheiten werden geprüft"):"")+"\n"+(cs.playback_updates||0)+" "+t("playback updates","Wiedergabe-Updates")+" · "+(cs.position_advances||0)+" "+t("observed position advances","beobachtete Positionsänderungen"))
                        add(t("Disable music controls","Musiksteuerung deaktivieren"),t("Keep companion connection","Begleitverbindung beibehalten"),"ble_music_disable",true)
                    } else add(t("Enable music controls","Musiksteuerung aktivieren"),t("Send song metadata to this watch and allow remote media buttons","Titelinformationen an diese Uhr senden und Fernsteuerung erlauben"),"ble_music_enable",cc.device)
                    if(cc.calls) {
                        add(t("Incoming calls · experimental","Anrufe · experimentell"),(cs.call_backend_available?t("Phone service available","Telefondienst verfügbar"):t("Waiting for phone service","Warte auf Telefondienst"))+(cs.call_backend_issue?" · "+cs.call_backend_issue:"")+" · "+(cs.call_subscribed?t("Watch subscribed","Uhr angemeldet"):t("Waiting for watch subscription","Warte auf Anmeldung der Uhr"))+(cs.call_ringing?" · "+t("Call notification sent","Anrufmeldung gesendet"):"")+"\n"+t("Accept / decline sent","Annehmen / Ablehnen gesendet")+": "+(cs.call_accept_dispatched||0)+" / "+(cs.call_reject_dispatched||0))
                        add(t("Call outcomes","Anrufergebnisse"),t("Accept / decline observed","Annehmen / Ablehnen beobachtet")+": "+(cs.call_accept_observed||0)+" / "+(cs.call_reject_observed||0)+"\n"+t("Method reply errors / unverified outcomes","Methodenfehler / unbestätigte Ergebnisse")+": "+(cs.call_method_errors||0)+" / "+(cs.call_action_unverified||0))
                        var cl=cs.call_latency||{}
                        var callTiming=cs.call_signal_listening?t("Signal listener active, polling fallback","Signalüberwachung aktiv, Abfrage als Rückfall"):t("Polling fallback","Abfrage als Rückfall")
                        if(cl.signal_to_detect) callTiming+="\n"+t("Signal to detection","Signal bis Erkennung")+": "+cl.signal_to_detect.last_ms+" ms"
                        if(cl.detect_to_update) callTiming+="\n"+t("Detection to Bluetooth update","Erkennung bis Bluetooth-Meldung")+": "+cl.detect_to_update.last_ms+" ms"
                        if(cl.detect_to_attributes_ack) callTiming+="\n"+t("Detection to watch data acknowledgement","Erkennung bis Datenbestätigung der Uhr")+": "+cl.detect_to_attributes_ack.last_ms+" ms"
                        add(t("Call delivery timing","Anruf-Übertragungszeiten"),callTiming)
                        add(t("Disable call controls","Anrufsteuerung deaktivieren"),t("Keep music controls and companion connection","Musiksteuerung und Begleitverbindung beibehalten"),"ble_calls_disable",true)
                    } else add(t("Enable call controls","Anrufsteuerung aktivieren"),t("Allow accepting or declining incoming cellular calls. No caller ID or call audio.","Eingehende Mobilfunkanrufe annehmen oder ablehnen. Keine Anrufer-ID oder Gesprächsaudios."),"ble_calls_enable",cc.device)
                    if(cc.notifications) {
                        var noticeCount=cs.notification_phone_count!==undefined?cs.notification_phone_count:"—"
                        add(t("Notifications · experimental","Benachrichtigungen · experimentell"),
                            (cs.notification_subscribed?t("Watch subscribed","Uhr angemeldet"):t("Waiting for watch subscription","Warte auf Anmeldung der Uhr"))+" · "+(cs.notification_source_state||"waiting-source")+(cs.notification_source?" · "+cs.notification_source:"")+"\n"+t("Phone menu / sent to watch","Telefonmenü / an Uhr gesendet")+": "+noticeCount+" / "+(cs.notification_mirrored_count!==undefined?cs.notification_mirrored_count:"—")+"\n"+t("Data ACKs / errors","Datenbestätigungen / Fehler")+": "+(cs.notification_data_acks||0)+" / "+((cs.notification_data_errors||0)+(cs.notification_data_timeouts||0)+(cs.notification_attribute_errors||0))+(cs.notification_transport_failed?" · "+t("Transfer stopped; reconnect to retry","Übertragung gestoppt; neu verbinden"):""))
                        add(t("SMS arrival fallback","SMS-Eingangsbenachrichtigung"),
                            (cc.sms_fallback===true?on:off)+" · "+t("If the phone menu misses an incoming SMS, share a temporary sender and text preview directly from its arrival signal. Automatically expires after two minutes.","Wenn eine neue SMS im Telefonmenü fehlt, Absender und Textvorschau vorübergehend aus dem Eingangssignal senden. Läuft nach zwei Minuten ab."),
                            "ble_sms_fallback",cc.sms_fallback!==true,"","sms-fallback-toggle")
                        if(cc.sms_fallback===true) add(t("SMS fallback status","SMS-Eingangsstatus"),(cs.notification_sms_listener_state||"waiting")+" · "+t("Signals / matched in menu / fallback sent","Signale / im Menü erkannt / Ersatz gesendet")+": "+(cs.notification_sms_signals||0)+" / "+(cs.notification_sms_menu_matches||0)+" / "+(cs.notification_sms_fallback_added||0))
                        add(t("Calendar reminders and alerts","Kalendererinnerungen und Alarme"),t("Missed calendar reminders in phone menu","Verpasste Kalendererinnerungen im Telefonmenü")+": "+(cs.notification_calendar_count!==undefined?cs.notification_calendar_count:"—")+"\n"+t("New alert requests","Neue Alarmanforderungen")+": "+(cs.notification_foreground_updates||0)+" · "+t("Enable vibration on the watch for texts and apps.","Vibration an der Uhr für SMS und Apps aktivieren."))
                        add(t("Disable notification sync","Benachrichtigungen deaktivieren"),t("Stops sharing notification text with this watch. Phone messages are unchanged.","Sendet keine Nachrichtentexte mehr an diese Uhr. Telefonmeldungen bleiben unverändert."),"ble_notifications_disable",true)
                    } else add(t("Enable notification sync","Benachrichtigungen aktivieren"),t("Share titles and text from the phone's message menu with this paired watch, including when locked. Read-only; no replies or phone dismissal.","Titel und Text aus dem Telefon-Nachrichtenmenü an diese Uhr senden, auch bei gesperrtem Telefon. Nur Lesen; keine Antworten oder Löschung am Telefon."),"ble_notifications_enable",cc.device)
                    if(cc.weather) {
                        var requestOnly=cc.weather_request_only!==false, forecastDates=cc.weather_fit_forecast_dates!==false
                        var locationPush=cc.weather_proactive_location===true
                        add(t("Weather delivery mode","Wetter-Übertragungsmodus"),requestOnly?t("Request only · tap for automatic FIT push","Nur auf Anfrage · antippen für automatisches FIT"):t("Automatic FIT push · tap for request only","Automatisches FIT · antippen für nur auf Anfrage"),"ble_weather_request_only",!requestOnly)
                        add(t("FIT daily forecast timestamp","FIT-Zeitstempel Tagesvorhersage"),forecastDates?t("Forecast date · tap for compatibility mode","Vorhersagedatum · antippen für Kompatibilitätsmodus"):t("Observation time · tap for forecast date","Beobachtungszeit · antippen für Vorhersagedatum"),"ble_weather_fit_forecast_dates",!forecastDates)
                        add(t("Proactive phone location · experimental","Proaktiver Telefonstandort · experimentell"),(locationPush?t("On · one cached location after connection","An · ein gespeicherter Standort nach Verbindung"):t("Off · tap to send cached location once after connection","Aus · antippen für einmaliges Senden nach Verbindung"))+"\n"+t("Not live GPS; changing mode briefly reconnects","Kein Live-GPS; Moduswechsel verbindet kurz neu"),"ble_weather_proactive_location",!locationPush)
                        var weatherState=cs.weather_transfer_state||"waiting-peer"
                        var weatherLabels={"waiting-peer":t("Waiting for watch capability","Warte auf Wetterfunktion der Uhr"),"waiting-source":t("Waiting for fresh current-location forecast","Warte auf frische Standortvorhersage"),"waiting-cache":t("Refreshing weather cache","Wettercache wird neu gelesen"),"request-queued":t("Weather request queued","Wetteranfrage vorgemerkt"),"activating":t("Enabling weather on watch","Wetter auf Uhr aktivieren"),"activation-failed":t("Weather activation not confirmed","Wetteraktivierung nicht bestätigt"),"waiting-request":t("Waiting for weather request from watch","Warte auf Wetteranfrage der Uhr"),"sending":t("Sending weather","Wetter wird gesendet"),"acknowledged":t("Transfer acknowledged","Übertragung bestätigt"),"rejected":t("Watch rejected transfer","Uhr hat Übertragung abgelehnt"),"timeout":t("Watch acknowledgement timed out","Zeitüberschreitung der Uhrbestätigung"),"source-changed":t("Source changed during transfer","Quelle während Übertragung geändert"),"disabled":t("Disabled","Deaktiviert")}
                        add(t("Weather sync · experimental","Wetter-Sync · experimentell"),(cs.weather_source_available?t("Current-location forecast available","Standortvorhersage verfügbar"):t("Open Weather and refresh current location","Wetter öffnen und aktuellen Standort aktualisieren"))+(cs.weather_source_issue?" · "+cs.weather_source_issue:"")+"\n"+(weatherLabels[weatherState]||weatherState)+" · "+(cs.weather_transfers_completed||0)+" "+t("acknowledged transfers (display not verified)","bestätigte Übertragungen (Anzeige nicht geprüft)"))
                        var activationLabels={"not-sent":t("Waiting to enable weather","Warte auf Wetteraktivierung"),"waiting":t("Waiting for setting acknowledgement","Warte auf Einstellungsbestätigung"),"acknowledged":t("Weather enable acknowledged","Wetteraktivierung bestätigt"),"rejected":t("Watch rejected weather enable","Uhr lehnt Wetteraktivierung ab"),"unexpected-reply":t("Unexpected setting reply","Unerwartete Einstellungsantwort"),"extended-reply":t("Extended setting reply; requests only","Erweiterte Einstellungsantwort; nur Anfragen"),"timeout":t("No setting acknowledgement","Keine Einstellungsbestätigung"),"disabled":t("Disabled","Deaktiviert")}
                        var readyLabels={"not-observed":t("Not observed","Nicht beobachtet"),"acknowledged":t("Acknowledged","Bestätigt"),"rejected":t("Rejected","Abgelehnt")}
                        var activation=cs.weather_activation_state||"not-sent"
                        add(t("Weather activation","Wetteraktivierung"),(activationLabels[activation]||activation)+(cs.weather_activation_reply?" · "+cs.weather_activation_reply:"")+(cs.weather_activation_reply_shape?" · "+cs.weather_activation_reply_shape:"")+"\n"+t("Sync ready","Sync-Bereitschaft")+": "+(readyLabels[cs.weather_sync_ready_state||"not-observed"])+" · "+(cs.weather_activation_acks||0)+" / "+(cs.weather_activation_sent||0)+"\n"+t("Watch requests accepted","Uhranfragen angenommen")+": "+(cs.weather_requests_accepted||0)+" / "+(cs.weather_requests_received||0)+" · "+t("Request-only transfers","Übertragungen auf Anfrage")+": "+(cs.weather_request_transfers||0))
                        if(cs.weather_peer_capabilities_known) {
                            var weatherCaps=[]
                            if(cs.weather_peer_legacy)weatherCaps.push("FIT")
                            if(cs.weather_peer_ciq_http)weatherCaps.push("Connect IQ HTTP")
                            if(cs.weather_peer_raw_http)weatherCaps.push("Raw HTTP")
                            if(cs.weather_peer_oauth)weatherCaps.push("OAuth")
                            if(cs.weather_peer_oauth2)weatherCaps.push("OAuth2")
                            if(cs.weather_peer_generic_credentials)weatherCaps.push(t("Credentials","Zugangsdaten"))
                            if(cs.weather_peer_location_update||cs.weather_peer_location_provider)weatherCaps.push(t("Location updates","Standortaktualisierungen"))
                            add(t("Watch weather capabilities","Wetterfunktionen der Uhr"),weatherCaps.length?weatherCaps.join(" · "):t("No relevant capabilities advertised","Keine relevanten Funktionen angekündigt"))
                        }
                        add(t("Local HTTP weather · experimental","Lokales HTTP-Wetter · experimentell"),t("Raw HTTP requests / successful ACKs","Raw HTTP Anfragen / Erfolgsbestätigungen")+": "+(cs.weather_http_raw_requests||0)+" / "+(cs.weather_http_raw_success_acks||0)+"\n"+t("Connect IQ requests / successful ACKs","Connect IQ Anfragen / Erfolgsbestätigungen")+": "+(cs.weather_http_ciq_requests||0)+" / "+(cs.weather_http_ciq_success_acks||0)+"\n"+t("Unsupported GDI / other endpoints","Nicht unterstützte GDI / andere Endpunkte")+": "+(cs.weather_gdi_unsupported||0)+" / "+(cs.weather_http_endpoint_refused||0)+"\n"+t("Weather download items / reads","Wetter-Downloadobjekte / Lesevorgänge")+": "+(cs.weather_http_xfer_offered||0)+" / "+(cs.weather_http_xfer_reads||0))
                        add(t("Phone location · cached","Telefonstandort · Cache"),t("Requests / valid location replies acknowledged","Anfragen / gültige Standortantworten bestätigt")+": "+(cs.weather_location_requests||0)+" / "+(cs.weather_location_responses_acked||0)+"\n"+t("Proactive sent / acknowledged / timed out","Proaktiv gesendet / bestätigt / Zeitüberschreitung")+": "+(cs.weather_location_push_sent||0)+" / "+(cs.weather_location_push_acks||0)+" / "+(cs.weather_location_push_timeouts||0)+"\n"+t("Uses Weather app location, not live GPS","Nutzt Wetter-App-Standort, kein Live-GPS"))
                        var authRequested=cs.weather_auth_state==="credentials-requested"
                        var authCapability=cs.weather_auth_state==="credentials-capability-query"
                        var authHttp=cs.weather_auth_state==="http-auth-requested"
                        var authText=authRequested?t("Watch requested Garmin credentials; no credentials supplied","Uhr fordert Garmin-Zugangsdaten an; keine Zugangsdaten gesendet"):authHttp?t("Garmin OAuth endpoint requested; no login provided","Garmin-OAuth-Endpunkt angefragt; keine Anmeldung erfolgt"):authCapability?t("Watch queried credential service capability","Uhr fragt Zugangsdaten-Dienst ab"):t("No credential request observed in this connection","Keine Zugangsdaten-Anfrage in dieser Verbindung beobachtet")
                        add(t("Weather authentication","Wetter-Authentifizierung"),authText+"\n"+(cs.weather_requests_received||0)+" "+t("weather requests","Wetteranfragen")+" · "+(cs.weather_request_transfers||0)+" "+t("requested transfers","angeforderte Übertragungen")+" · "+(cs.weather_gdi_packets||0)+" "+t("GDI packets","GDI-Pakete")+" · "+(cs.weather_http_weather_requests||0)+" "+t("recognized HTTP weather requests","erkannte HTTP-Wetteranfragen")+" · "+(cs.weather_http_rpc_oauth||0)+" "+t("Connect IQ OAuth requests","Connect IQ OAuth-Anfragen"))
                        var events=cs.weather_events||[]
                        add(t("Weather protocol timeline","Wetter-Protokollverlauf"),events.length?t("Latest event: ","Letztes Ereignis: ")+events[events.length-1].event+" · "+new Date(events[events.length-1].utc_ms).toLocaleTimeString()+"\n"+events.length+" "+t("events in exported diagnostics","Ereignisse im Diagnoseexport"):t("No events yet","Noch keine Ereignisse"))
                        add(t("Disable weather sync","Wetter-Sync deaktivieren"),t("Keep music, calls and companion connection","Musik, Anrufe und Begleitverbindung beibehalten"),"ble_weather_disable",true)
                    } else add(t("Enable weather sync","Wetter-Sync aktivieren"),t("Send the Weather app’s current-location forecast and cached location to the selected watch on request. No live GPS or Garmin login.","Standortvorhersage und gespeicherten Standort der Wetter-App auf Anfrage an die ausgewählte Uhr senden. Kein Live-GPS und keine Garmin-Anmeldung."),"ble_weather_enable",cc.device)
                    if(cc.findphone) {
                        var fpState=cs.findphone_state||"idle"
                        var fpLabels={"idle":t("Waiting for watch","Warte auf Uhr"),"playing":t("Alert playing","Signal wird abgespielt"),"cancelled":t("Cancelled","Abgebrochen"),"timeout":t("Timed out","Zeit abgelaufen"),"interrupted":t("Interrupted","Unterbrochen"),"audio-error":t("Audio error","Audiofehler"),"completed":t("Completed","Beendet")}
                        add(t("Find my phone","Telefon finden"),(fpLabels[fpState]||fpState)+" · "+t("Requests / alerts / cancels","Anfragen / Signale / Abbrüche")+": "+(cs.findphone_requests||0)+" / "+(cs.findphone_started||0)+" / "+(cs.findphone_cancels||0)+(cs.findphone_audio_available===false&&cst==="connected"?"\n"+t("PulseAudio player unavailable","PulseAudio-Player nicht verfügbar"):""))
                        add(t("Disable Find my phone","Telefon finden deaktivieren"),t("Stop local alerts. Other services stay enabled.","Lokale Signale stoppen. Andere Funktionen bleiben aktiv."),"ble_findphone_disable",true)
                    } else add(t("Enable Find my phone","Telefon finden aktivieren"),t("Allow the paired watch to play a local alert for up to 30 seconds. Uses phone audio settings.","Der gekoppelten Uhr ein lokales Signal bis zu 30 Sekunden erlauben. Nutzt Telefontoneinstellungen."),"ble_findphone_enable",cc.device)
                    add(t("Disconnect companion","Begleitverbindung trennen"),t("Stop reconnecting; keep this watch’s feature preferences for next time","Keine neue Verbindung; Funktionseinstellungen dieser Uhr bleiben gespeichert"),"ble_companion_stop",true)
                }
                var xp=(b.explore_progress||{}).explore_counts||{}
                if(ownActive && present(xp.activity_references)) {
                    var classified=(xp.snapshots||0)+(xp.cached_snapshots||0)+(xp.activities_added||0)+(xp.activities_known||0)
                    add(t("Historical activity recovery","Historische Aktivitätswiederherstellung"),classified+" / "+xp.activity_references+" "+t("classified or saved","klassifiziert oder gespeichert")+" · "+(xp.pending_retry||0)+" "+t("pending / retry","offen / erneut versuchen")+" · "+(xp.pages||0)+" "+t("pages","Seiten"),"",{count:classified,total:xp.activity_references},"progress")
                }
                var diag=ownActive?b:((bl.group||"watch")==="watch"?bl:{})
                var attempts=diag.catalog_attempts||[], attemptLines=[]
                for(var ci=0;ci<attempts.length;ci++) {
                    var ca=attempts[ci], mode=!present(ca.filter)?t("Original","Original"):ca.filter===3?t("Pending","Ausstehend"):ca.filter===1?t("Default","Standard"):t("All","Alle")
                    var prefix=(ca.session==="active"?t("Active","Aktiv"):t("Standard","Standard"))+" / "+mode
                    if(present(ca.filter) && present(ca.status)) prefix+=" ["+(ca.status===0?"OK":ca.status===-1?t("no ACK","keine ACK"):String(ca.status))+"]"
                    var line=prefix+": "+(ca.error?message(ca.error):present(ca.bytes)?ca.bytes+" B · "+ca.entries+" "+t("entries","Einträge")+" · "+ca.fit+" FIT · "+ca.supported+" "+t("supported","unterstützt"):t("Reading…","Lese…"))
                    if(present(ca.activity_entries)) line+=" · "+ca.activity_entries+" "+t("activity candidates","mögliche Aktivitäten")
                    if(present(ca.activities_added)) line+=" · "+ca.activities_added+" "+t("new activities","neue Aktivitäten")+" / "+(ca.activities_known||0)+" "+t("known activities","bekannte Aktivitäten")
                    var pairs=ca.types||[], other=[]
                    for(var pi=0;pi<pairs.length;pi++) if(pairs[pi].type!==128) other.push(pairs[pi].type+"/"+pairs[pi].subtype+"×"+pairs[pi].count)
                    if(other.length) line+=" ("+t("other types","andere Typen")+": "+other.slice(0,6).join(", ")+(other.length>6?"…":"")+")"
                    attemptLines.push(line)
                }
                if(attemptLines.length) {
                    var last=attempts[attempts.length-1]
                    var details="Helper "+(diag.helper_build||"?")+(last.protocol?" · GFDI "+last.protocol:"")+(present(last.advertised_count)?" · "+last.advertised_count+" "+t("advertised types","gemeldete Typen"):"")
                    detailCard(t("Watch directory attempts","Verzeichnisversuche der Uhr"),details+" · "+attemptLines.length+" "+t("catalog views · tap for details","Katalogansichten · Details öffnen"),attemptLines,"ble-attempts-watch")
                } else if(b.helper_build) add(t("Bluetooth helper","Bluetooth-Dienst"),b.helper_build,"","","","ble-attempts-watch")
            }
            if(group==="watch"){
                var legacy=info.ble_legacy_history_last||{}
                if(legacy.finished){
                    add(t("Last legacy history recovery","Letzte Legacy-Verlaufswiederherstellung"),fitDate(legacy.finished)+" · "+(legacy.error==="no-activity-exposed"?t("No activities exposed by the watch","Uhr meldet keine Aktivitäten"):(legacy.error?bleMessage(legacy.error):t("Complete","Abgeschlossen")))+"\n"+(present(legacy.unique_files)?uniqueText(legacy):""))
                    if(present(legacy.file_types_count))add(t("Legacy file-type response","Legacy-Dateityp-Antwort"),descriptorText(legacy))
                    if((legacy.catalog_attempts||[]).length) detailCard(t("Legacy catalog attempts","Legacy-Katalogversuche"),t("Read-only alternate sync · tap for details","Alternativer Nur-Lese-Sync · Details öffnen"),legacy.catalog_attempts.map(function(v){return (v.connection_mode||"")+" · "+(v.transport||"")+" · "+v.filter+" · "+(v.error||((v.activity_entries||0)+" FIT "+t("candidates","Kandidaten")))+" · "+descriptorText(v)}),"legacy-views")
                }
                var at=info.ble_activity_test_last||{}
                if(at.finished){
                    add(t("Activity transfer test","Aktivitätsübertragungstest"),fitDate(at.finished)+" · "+(at.error==="no-activity-exposed"?t("No activities exposed by the watch","Uhr meldet keine Aktivitäten"):(at.error?bleMessage(at.error):t("Complete","Abgeschlossen")))+"\n"+(at.recent_activities||0)+" "+t("unique activities in last 24 h","eindeutige Aktivitäten der letzten 24 h")+" · "+(at.older_activities||0)+" "+t("older activities","ältere Aktivitäten")+" · "+(at.activity_time_unknown||0)+" "+t("time unknown","Zeit unbekannt"))
                    if(at.device_xml && at.device_xml.status) add(t("Watch file capabilities","Dateifunktionen der Uhr"),at.device_xml.status+" · "+(at.device_xml.data_types||[]).join(", "))
                    if((at.catalog_attempts||[]).length)detailCard(t("Activity-only catalog views","Nur-Aktivitäts-Katalogansichten"),t("Tap for details","Details öffnen"),at.catalog_attempts.map(function(v){return v.session+" · "+v.filter+" · "+(v.error||((v.activity_entries||0)+" "+t("candidates","Kandidaten")))+" · "+(v.entries||0)+" "+t("entries","Einträge")}),"ble-activity-test-views")
                }
                var al=info.ble_activity_link_last||{}
                if(al.finished){
                    var an=al.announcement_counts||{}
                    add(t("Activity-link result","Aktivitätslink-Ergebnis"),fitDate(al.finished)+" · "+(al.error?bleMessage(al.error):t("Complete","Abgeschlossen"))+"\n"+(al.activities_added||0)+" "+t("new activities","neue Aktivitäten")+" · "+(al.activities_known||0)+" "+t("known activities","bekannte Aktivitäten")+" · "+(an.received||0)+" "+t("file announcements","Dateimeldungen")+" · "+(an.candidates||0)+" "+t("activity candidates","Aktivitätskandidaten"))
                }
                var ex=info.ble_explore_last||{}
                if(ex.finished){
                    var ec=ex.explore_counts||{}
                    add(t("ExploreSync history result","ExploreSync-Verlaufsergebnis"),fitDate(ex.finished)+" · "+(ex.error?bleMessage(ex.error):ex.status==="complete"?t("Complete","Abgeschlossen"):ex.status==="partial"?t("Partial recovery","Teilweise Wiederherstellung"):bleMessage(ex.status))+"\n"+(ex.activities_added||0)+" "+t("new derived summaries","neue abgeleitete Zusammenfassungen")+" · "+(ex.activities_known||0)+" "+t("known","bekannt")+" · "+(ec.activity_references||0)+" "+t("activity references","Aktivitätsreferenzen")+" · "+(ex.failed||0)+" "+t("failed / retryable","fehlgeschlagen / erneut versuchbar")+"\n"+((ec.snapshots||0)+(ec.cached_snapshots||0))+" "+t("Health Snapshots excluded","Health Snapshots ausgeschlossen")+" · "+(ec.pending_retry||0)+" "+t("pending / retry","offen / erneut versuchen")+(ex.explore_stop?" · "+ex.explore_stop:""))
                    if(ec.track_replies) add(t("Activity references returned as tracks","Aktivitätsreferenzen als Tracks beantwortet"),(ec.track_replies||0)+" "+t("track replies","Track-Antworten")+" · "+(ec.track_derived_activities||0)+" "+t("validated derived activities","validierte abgeleitete Aktivitäten")+" · "+(ec.track_unconfirmed||0)+" "+t("unconfirmed tracks","unbestätigte Tracks"))
                    if(ec.track_probe_lines) add(t("Alternative TRACK retrieval","Alternativer TRACK-Abruf"),(ec.track_probe_lines||0)+" "+t("probed","geprüft")+" · "+(ec.track_probe_recovered||0)+" "+t("recovered","wiederhergestellt")+" · "+(ec.track_probe_deferred||0)+" "+t("deferred","zurückgestellt"))
                    var xl=(ex.explore_sports||[]).map(function(v){return t("Sport code","Sportcode")+" "+v.sport+": "+v.count})
                    xl=xl.concat((ex.explore_reasons||[]).map(function(v){return v.reason+": "+v.count}))
                    xl=xl.concat((ex.explore_parts||[]).map(function(v){return v.part+" · "+v.count+" "+t("pages","Seiten")}))
                    xl=xl.concat((ex.explore_fields||[]).map(function(v){return v.field+" · "+v.count+" "+t("present","vorhanden")}))
                    if(ec.fallback_lines)xl.push(t("Alternate retrieval","Alternativer Abruf")+": "+(ec.fallback_recovered||0)+" / "+ec.fallback_lines)
                    var xa=(ex.explore_anomalies||[]).map(function(v){return v.reason+" · "+t("requested part","angeforderter Teil")+" "+v.requested+" · "+t("status","Status")+" "+v.status+" · "+t("line type","Zeilentyp")+" "+v.line_type+" · "+t("ID relation","ID-Beziehung")+" "+v.uuid_relation+" · "+t("parts","Teile")+" "+(v.parts||[]).join(", ")+(v.fallback?" · "+t("alternate","alternativ"):"")})
                    if(xa.length)detailCard(t("ExploreSync response anomalies","ExploreSync-Antwortabweichungen"),(ec.protocol_anomalies||0)+" "+t("observations · tap for details","Beobachtungen · Details öffnen"),xa,"ble-explore-anomalies")
                    if(xl.length)detailCard(t("ExploreSync classification and diagnostics","ExploreSync-Klassifizierung und Diagnose"),t("Tap for detailed outcomes","Details öffnen"),xl,"ble-explore-outcomes")
                }
                var history=info.ble_history_last||{}
                if(history.finished){
                    var hs=history.status
                    var historyText=history.error?bleMessage(history.error):hs==="fileaccess-not-advertised"?t("Watch did not advertise FileAccess","Uhr meldet FileAccess nicht"):hs==="capability-no-response"?t("No capability response","Keine Funktionsantwort"):hs==="capability-rejected"?t("Capability request refused","Funktionsanfrage abgelehnt"):hs==="complete"?t("Catalog recovery complete","Katalogwiederherstellung beendet"):hs==="partial"?t("Partial recovery; see diagnostics","Teilweise Wiederherstellung; siehe Diagnose"):t("Recovery unsuccessful","Wiederherstellung nicht erfolgreich")
                    add(t("Last historical Bluetooth recovery","Letzte Bluetooth-Verlaufswiederherstellung"),fitDate(history.finished)+" · "+historyText+"\n"+(history.activities_added||0)+" "+t("new activities","neue Aktivitäten")+" · "+(history.activities_known||0)+" "+t("known activities","bekannte Aktivitäten")+" · "+((history.snapshots_added||0)+(history.snapshots_known||0))+" "+t("snapshots (not activities)","Snapshots (keine Aktivitäten)")+"\n"+(history.pages||0)+" "+t("catalog pages","Katalogseiten")+" · "+(history.activity_candidates||0)+" "+t("FIT candidates","FIT-Kandidaten")+" · "+(history.failed||0)+" "+t("failed","fehlerhaft")+(history.limited?" · "+history.limited+" "+t("limited","begrenzt"):""))
                    if((history.views||[]).length)detailCard(t("Historical catalog views","Verlaufskatalogansichten"),t("Read-only FileAccess · tap for details","Nur lesender FileAccess · Details öffnen"),history.views.map(function(v){return (v.subtype===null?t("All types","Alle Typen"):"FIT "+v.subtype)+" · "+v.status+" · "+v.items+" "+t("items","Einträge")+" · "+v.pages+" "+t("pages","Seiten")+(v.complete?"":" · "+t("not complete","nicht vollständig"))}),"ble-history-views")
                }
                var probe=info.ble_probe_last||{}
                if(probe.finished) {
                    var probeText=probe.error?bleMessage(probe.error):probe.status==="catalog"?t("FileAccess catalog returned","FileAccess-Katalog empfangen")+" · "+(probe.catalog_items||0)+" "+t("items","Einträge")+" · "+(probe.activity_candidates||0)+" "+t("activity candidates","mögliche Aktivitäten")+(probe.unknown_items?" · "+probe.unknown_items+" "+t("unclassified","nicht zugeordnet"):"")+(probe.more_pages?" · "+t("more pages available","weitere Seiten verfügbar"):""):probe.status==="fileaccess-not-advertised"?t("Capability response did not advertise FileAccess","Antwort meldet FileAccess nicht"):probe.status==="capability-no-response"?t("No capability response; support is not established","Keine Funktionsantwort; Unterstützung nicht belegt"):probe.status==="catalog-no-response"?t("FileAccess advertised; catalog did not respond","FileAccess gemeldet; keine Katalogantwort"):probe.status==="catalog-rejected"?t("FileAccess catalog request refused","FileAccess-Kataloganfrage abgelehnt"):t("Capability request refused","Funktionsanfrage abgelehnt")
                    if(present(probe.catalog_status)) probeText+=" · "+t("status","Status")+" "+probe.catalog_status
                    add(t("Newer Bluetooth catalog check","Neuerer Bluetooth-Katalogtest"),probeText+". "+t("Catalog only; no activity files downloaded.","Nur Katalog; keine Aktivitätsdateien geladen."),"","","","ble-fileaccess-probe")
                }
            }
            if(!ownActive && bl.finished && (bl.group||"watch")===group) {
                add(t("Last Bluetooth import","Letzter Bluetooth-Import"),bl.added+t(" new · "," neu · ")+bl.skipped+t(" known · "," bekannt · ")+bl.failed+t(" failed"," fehlerhaft")+(bl.ignored?" · "+bl.ignored+t(" excluded"," ausgeschlossen"):"")+(bl.unrecognized?" · "+bl.unrecognized+t(" unrecognized"," nicht zugeordnet"):"")+(bl.error?" · "+bleMessage(bl.error):""))
                var sleepCounts=(bl.catalog_types||[]).filter(function(x){return x.subtype===49})
                var sleepNote=sleepCounts.length?" · "+(sleepCounts[0].added||0)+" "+t("new sleep files","neue Schlafdateien")+" · "+(sleepCounts[0].known||0)+" "+t("known sleep files","bekannte Schlafdateien"):""
                if(present(bl.snapshots_added))
                    add(t("Imported content","Importierte Inhalte"),(bl.activities_added||0)+" "+t("new activities","neue Aktivitäten")+(present(bl.activities_known)?" · "+bl.activities_known+" "+t("known activities","bekannte Aktivitäten"):"")+" · "+(bl.snapshots_added||0)+" "+t("new snapshots","neue Snapshots")+" · "+(bl.snapshots_known||0)+" "+t("known snapshots","bekannte Snapshots")+" · "+(bl.wellness_added||0)+" "+t("new health files","neue Gesundheitsdateien")+" · "+(bl.wellness_known||0)+" "+t("known health files","bekannte Gesundheitsdateien")+(bl.bpm_added||bl.bpm_known?" · "+(bl.bpm_added||0)+" "+t("new BP files","neue Blutdruckdateien")+" · "+(bl.bpm_known||0)+" " +t("known BP files","bekannte Blutdruckdateien"):"")+sleepNote)
            }
            for(var j=0;j<devices.length;j++) {
                var watch=devices[j]
                add(watch.name,watch.connected?t("Connected","Verbunden"):t("Paired","Gekoppelt"),"","","","paired-"+watch.id)
                if(!active) {
                    if(group==="watch" && (b.companion_config||{}).device!==watch.id)
                        add(t("Enable persistent companion connection","Dauerhafte Begleitverbindung aktivieren"),t("Restore this watch’s saved preferences; reconnects when awake, pauses for sync","Gespeicherte Einstellungen dieser Uhr wiederherstellen; verbindet bei aktivem Telefon erneut, pausiert für Sync"),"ble_companion_start",watch.id)
                    add(t("Sync over Bluetooth","Per Bluetooth synchronisieren"),watch.active_default?watch.name+" · "+t("Active Garmin session + standard activity check; may answer a clock request","Aktive Garmin-Sitzung + Standard-Aktivitätsprüfung; kann eine Uhrzeitanfrage beantworten"):watch.name,"ble_sync",watch.id)
                    add(t("Verify all Bluetooth files","Alle Bluetooth-Dateien prüfen"),watch.active_default?t("Historical recovery: check both sessions and all directory views; read summaries and supplemental files","Verlaufswiederherstellung: beide Sitzungen und alle Katalogansichten prüfen; Zusammenfassungen und Zusatzdateien lesen"):watch.name,"ble_verify",watch.id)
                    if(group==="watch") add(t("Sync activities on this connection","Aktivitäten über diese Verbindung synchronisieren"),t("Current-link request; checks activity files and listens for new file announcements for up to 60 s. Save an activity first.","Anfrage über aktuelle Verbindung; prüft Aktivitätsdateien und wartet bis zu 60 s auf Dateimeldungen. Zuerst eine Aktivität speichern."),"ble_activity_link",watch.id)
                    if(group==="watch") add(t("Recover activity summaries (ExploreSync)","Aktivitätszusammenfassungen wiederherstellen (ExploreSync)"),t("Read-only history recovery; resumes earlier progress, up to six minutes. Saves derived summaries, not original FIT recordings.","Nur-Lese-Verlaufswiederherstellung; setzt früheren Fortschritt fort, bis zu sechs Minuten. Speichert abgeleitete Zusammenfassungen, keine Original-FIT-Aufzeichnungen."),"ble_explore_history",watch.id)
                    if(group==="watch") add(t("Recheck ExploreSync history","ExploreSync-Verlauf erneut prüfen"),t("Reclassify all announced references for this watch. Keeps every imported FIT file.","Alle gemeldeten Referenzen dieser Uhr neu klassifizieren. Bereits importierte FIT-Dateien bleiben erhalten."),"ble_explore_recheck",watch.id)
                    if(group==="watch") add(t("Test activity transfer / recover history","Aktivitätsübertragung testen / Verlauf laden"),t("Save a short activity first. Activity-only active check; if needed, start sync on the watch during the 15 s wait. Read-only capability check.","Zuerst kurze Aktivität speichern. Nur Aktivitäten aktiv prüfen; falls nötig während 15 s Wartezeit Sync an der Uhr starten. Dateifunktionen nur lesen."),"ble_activity_test",watch.id)
                    if(group==="watch") add(t("Recover legacy activity history","Legacy-Aktivitätsverlauf wiederherstellen"),t("Alternate phone-initiated sync and supported registration channels, read-only.","Alternativer vom Telefon gestarteter Sync und unterstützte Registrierungskanäle, nur lesend."),"ble_legacy_history",watch.id)
                    if(group==="watch") add(t("Recover historical activities","Historische Aktivitäten wiederherstellen"),t("Experimental read-only FileAccess catalog and transfer. May answer a clock request. Use USB if the watch does not expose history.","Experimenteller nur lesender FileAccess-Katalog und Transfer. Kann eine Uhrzeitanfrage beantworten. USB nutzen, wenn die Uhr keinen Verlauf meldet."),"ble_history",watch.id)
                    if(group==="watch") add(t("Inspect newer activity catalog","Neueren Aktivitätskatalog prüfen"),t("Experimental FileAccess capability and one catalog page; no file downloads. May answer a clock request.","Experimentelle FileAccess-Funktionsprüfung und eine Katalogseite; kein Dateidownload. Kann eine Uhrzeitanfrage beantworten."),"ble_fileaccess_probe",watch.id)
                    if(group==="watch" && watch.active_default) add(t("Sync using standard session","Mit Standardsitzung synchronisieren"),t("Check the original catalog without active initialization","Originalkatalog ohne aktive Initialisierung prüfen"),"ble_standard",watch.id)
                    else if(group==="watch") add(t("Sync health data (active session)","Gesundheitsdaten synchronisieren (aktive Sitzung)"),t("Experimental: try pending, default and all-file catalogs; retry the original session if empty. May answer a clock request.","Experimentell: ausstehende, Standard- und vollständige Kataloge versuchen; bei leerem Katalog Originalsitzung wiederholen. Kann eine Uhrzeitanfrage beantworten."),"ble_recovery",watch.id)
                    if(b.auto!==watch.id) add(t("Enable automatic Bluetooth sync","Automatischen Bluetooth-Sync aktivieren"),t("Every 15 minutes while the phone is awake","Alle 15 Minuten bei aktivem Telefon"),"ble_auto",watch.id)
                }
            }
            if(b.auto && (devices.some(function(x){return x.id===b.auto}) || (group==="watch" && !(b.devices||[]).some(function(x){return x.id===b.auto})))) add(t("Disable automatic Bluetooth sync","Automatischen Bluetooth-Sync deaktivieren"),t("Stops future automatic attempts","Stoppt zukünftige automatische Versuche"),"ble_stop_auto",true)
            if(bl.finished && (bl.group||"watch")===group) {
                if(bl.stage) add(t("Last sync stage","Letzte Sync-Phase"),bl.stage+(bl.transport?" · "+bl.transport:"")+(bl.dbus_error?" · "+bl.dbus_error:""))
                if(bl.catalog_read || (!present(bl.catalog_read) && present(bl.total))) add(t("Available FIT files","Verfügbare FIT-Dateien"),String(bl.total)+" "+(bl.recovery_scan?t("selected references","ausgewählte Referenzen"):t("supported","unterstützt"))+(present(bl.activity_files)?" · "+bl.activity_files+" "+(bl.dual_catalog?t("activity catalog candidates","mögliche Aktivitäten in Katalogen"):t("activities","Aktivitäten")):"")+(present(bl.wellness_files)?" · "+bl.wellness_files+" "+t("daily health files","tägliche Gesundheitsdateien"):"")+(present(bl.snapshot_files)?" · "+bl.snapshot_files+" "+t("separate Health Snapshot files","separate Health-Snapshot-Dateien"):""))
                if(group==="watch" && !(bl.catalog_attempts||[]).length && present(bl.directory_filter_status)) add(t("Full catalog request","Vollständigen Katalog anfordern"),bl.directory_filter_status===0?t("Accepted","Akzeptiert"):bl.directory_filter_status===-1?t("No response; using available catalog","Keine Antwort; verfügbarer Katalog wird verwendet"):t("Not accepted; using available catalog","Nicht akzeptiert; verfügbarer Katalog wird verwendet"))
                if(group==="watch" && bl.catalog_read) {
                    if(present(bl.solar_available) && bl.solar_available>0) {
                        var solarImported=bl.solar_available-(bl.solar_remaining||0)
                        var solarSyncText=solarImported+"/"+bl.solar_available+" "+t("listed references verified","gelistete Referenzen geprüft")+" · "+(bl.solar_added||0)+" "+t("new files","neue Dateien")+" · "+(bl.solar_known||0)+" "+t("known files","bekannte Dateien")
                        solarSyncText+="\n"+(bl.solar_complete?t("All listed solar references verified","Alle gelisteten Solarreferenzen geprüft"):(bl.solar_remaining||0)+" "+t("references still unresolved. Sync again to retry.","Referenzen noch offen. Erneut synchronisieren."))
                        add(t("Solar history sync","Solarverlauf synchronisieren"),solarSyncText)
                    }
                    var names={4:t("Activities / possible snapshots","Aktivitäten / mögliche Snapshots"),20:t("Activity summaries","Aktivitätszusammenfassungen"),33:t("Multisport","Multisport"),14:t("Blood pressure","Blutdruck"),15:t("Monitoring","Monitoring"),28:t("Monitoring (A)","Monitoring (A)"),32:t("Monitoring (B)","Monitoring (B)"),44:t("Health metrics","Gesundheitsmetriken"),49:t("Sleep","Schlaf"),58:t("Solar / device logs","Solar- / Gerätelogs"),68:"HRV",70:"Health Snapshot"}
                    var types=bl.catalog_types||[], lines=[]
                    for(var k=0;k<types.length;k++) {
                        var c=types[k]
                        lines.push((names[c.subtype]||t("FIT type ","FIT-Typ ")+c.subtype)+" · "+c.available+" "+t("available","verfügbar")+(c.selected?" / "+c.added+" "+t("new","neu")+" / "+c.known+" "+t("known","bekannt")+" / "+c.failed+" "+t("rejected","abgelehnt"):" · "+t("not selected","nicht ausgewählt")))
                    }
                    if(lines.length) detailCard(t("Watch file catalog","Dateikatalog der Uhr"),lines.length+" "+t("file types · tap for details","Dateitypen · Details öffnen"),lines,"ble-catalog-"+group)
                    else add(t("Watch file catalog","Dateikatalog der Uhr"),t("No FIT entries in the returned directories. This does not mean data were deleted from the watch.","Keine FIT-Einträge in den erhaltenen Verzeichnissen. Das bedeutet nicht, dass Daten von der Uhr gelöscht wurden."),"","","","ble-catalog-"+group)
                    if(bl.recovery_scan) add(t("Additional FIT investigation","Zusätzliche FIT-Prüfung"),(bl.inspected_extra||0)+" "+t("extra FIT references selected (types 58, 72, 74)","zusätzliche FIT-Referenzen ausgewählt (Typen 58, 72, 74)")+(bl.inspection_limited?" · "+bl.inspection_limited+" "+t("not inspected due to safety limit","wegen Sicherheitslimit nicht geprüft"):"")+(bl.inspection_error?" · "+t("Diagnostic interrupted: ","Diagnose unterbrochen: ")+message(bl.inspection_error):""))
                    candidateDetails(bl.activity_candidates||[],"ble-candidates-watch")
                    if(bl.dual_catalog && !bl.error && !bl.activities_added) {
                        var standardAttempts=(bl.catalog_attempts||[]).filter(function(a){return a.purpose==="activity-check"})
                        var standardCount=standardAttempts.reduce(function(n,a){return n+(a.activity_entries||0)},0)
                        add(t("No new activity imported","Keine neue Aktivität importiert"),(bl.activities_known||0)+" "+t("known activity references","bekannte Aktivitätsreferenzen")+" · "+standardCount+" "+t("standard catalog candidates","mögliche Aktivitäten im Standardkatalog")+". "+t("A candidate can be a Health Snapshot. Use Verify all Bluetooth files and USB Verify all files to check for historical FITs.","Ein Kandidat kann ein Health Snapshot sein. Alle Bluetooth-Dateien und USB-Dateien prüfen, um ältere FIT-Dateien zu finden."),"","","","ble-activity-result-watch")
                    }
                    if(!bl.wellness_files) add(t("Daily health files not exposed","Keine täglichen Gesundheitsdateien bereitgestellt"),t("The watch did not list supported daily health files. Try the active-session sync or USB.","Die Uhr listete keine unterstützten täglichen Gesundheitsdateien. Aktive Sitzung oder USB versuchen."))
                    if(!bl.snapshots_added && !bl.snapshots_known) add(t("No Health Snapshot imported","Kein Health Snapshot importiert"),bl.snapshot_files?t("Snapshot files were listed but none could be imported. See rejected files below.","Snapshot-Dateien wurden gelistet, aber keine konnte importiert werden. Abgelehnte Dateien siehe unten."):t("No separate Snapshot file was listed; snapshots may also be stored as activities. Try the active-session sync or USB.","Keine separate Snapshot-Datei gelistet; Snapshots können auch als Aktivitäten vorliegen. Aktive Sitzung oder USB versuchen."))
                }
                if(present(bl.unique_files)) add(t("Verified FIT payloads","Geprüfte FIT-Dateien"),uniqueText(bl))
                if(present(bl.file_types_count)){
                    add(t("Advertised file types","Gemeldete Dateitypen"),descriptorText(bl))
                    if((bl.file_type_entries||[]).length)detailCard(t("File-type descriptors","Dateityp-Deskriptoren"),t("Tap for type and subtype","Typ und Subtyp öffnen"),bl.file_type_entries.map(function(v){return v.type+"/"+v.subtype+" · "+(v.label||"")+" · "+v.label_length+" B"}),"ble-type-descriptors")
                }
                if(bl.metrics_added||bl.metrics_known||bl.auxiliary_added||bl.auxiliary_known) add(t("Additional FIT files retained","Zusätzliche FIT-Dateien gespeichert"),(bl.metrics_added||0)+" / "+(bl.metrics_known||0)+" "+t("metrics new / known","Metriken neu / bekannt")+" · "+(bl.auxiliary_added||0)+" / "+(bl.auxiliary_known||0)+" "+t("other new / known","andere neu / bekannt"),"fit_archive")
                if(bl.connection_attempts && bl.connection_attempts.length) detailCard(t("Bluetooth connection attempts","Bluetooth-Verbindungsversuche"),bl.connection_attempts.length+" "+t("attempts","Versuche")+" · "+(bl.link_retries||0)+" "+t("link retries","Link-Wiederholungen"),bl.connection_attempts.map(function(x){return x.session+" #"+x.attempt+" · "+(x.error||x.stage)+(x.connect_reason?" · "+x.connect_reason:"")}),"ble-links-"+group)
                findings(bl,"ble-findings-"+group)
            }
            }
            deviceHeading(t("WATCHES","UHREN"))
            section("USB")
            usbRows("watch")
            section(t("Bluetooth · experimental","Bluetooth · experimentell"))
            bluetoothRows("watch")
            add("Garmin Connect",t("Manual upload in browser; no automatic cloud upload.","Manueller Upload im Browser; kein automatischer Cloud-Upload."),"garmin_web")

            deviceHeading(t("BLOOD PRESSURE DEVICES","BLUTDRUCKMESSGERÄTE"))
            add("Garmin Index BPM",t("View and import blood pressure measurements","Blutdruckmesswerte anzeigen und importieren"),"bpm")
            section("USB")
            usbRows("bpm")
            add(t("Local file import","Lokaler Dateiimport"),t("Import compatible blood pressure FIT or CSV files; direct USB sync is unverified.","Kompatible Blutdruck-FIT- oder CSV-Dateien importieren; direkter USB-Sync nicht verifiziert."),"bpm")
            section(t("Bluetooth · experimental","Bluetooth · experimentell"))
            bluetoothRows("bpm")

            deviceHeading(t("SCALES","WAAGEN"))
            add("Garmin Index / Index S2",t("View and import weight measurements","Gewichtsmesswerte anzeigen und importieren"),"scale")
            section("USB")
            add(t("Local file import","Lokaler Dateiimport"),t("Direct USB scale sync is not implemented. Import existing scale reports.","Direkter USB-Waagen-Sync nicht implementiert. Vorhandene Waagenberichte importieren."),"scale")
            section("Bluetooth")
            add(t("Direct Bluetooth scale sync unavailable","Direkter Bluetooth-Waagen-Sync nicht verfügbar"),t("Use existing reports. Direct Wi-Fi sync is also unavailable.","Vorhandene Berichte verwenden. Direkter WLAN-Sync ebenfalls nicht verfügbar."))

            deviceHeading(t("HANDHELD GPS · GPX","HAND-GPS · GPX"))
            section("USB")
            usbRows("gps")
            
            var gpReady=gp.online && (usbGroup==="gps" || !l.model || l.model==="Garmin") && l.id && l.transport==="mass" && l.code!=="reading" && l.code!=="importing" && !gpBusy && !info.usb_pending
            add("Garmin GPSMAP 66i",t("GPX tracks, routes and waypoints","GPX-Tracks, Routen und Wegpunkte"))
            if(!gp.online) add(t("GPX helper offline","GPX-Dienst offline"),t("Install the complete release ZIP.","Vollständiges Release-ZIP installieren."))
            else {
                if(gpReady) add(t("Copy GPX files from Garmin","GPX-Dateien von Garmin kopieren"),t("Saves files to Downloads/openExpress-UT/GPX/FromDevice","Speichert Dateien in Downloads/openExpress-UT/GPX/FromDevice"),"gpx_pull",l.id)
                else if(!gpBusy) add(t("Connect Garmin via USB OTG","Garmin per USB-OTG verbinden"),t("Mass storage mode required for GPX transfer.","Für GPX ist Massenspeichermodus erforderlich."))
                if(gp.code) {
                    var gpt=gp.code==="error"?gpxMessage(gp.error):gpxMessage(gp.code)
                    if(gp.code==="done" || gp.code==="running") gpt+=" · "+(gp.added||0)+" "+t("copied","kopiert")+" · "+(gp.skipped||0)+" "+t("known","bekannt")+" · "+(gp.failed||0)+" "+t("rejected","abgelehnt")
                    if(gp.file) gpt+=" · "+gp.file
                    add(gpt)
                }
                add(t("Send GPX to GPSMAP 66i","GPX an GPSMAP 66i senden"),t("Place GPX files in Downloads/openExpress-UT/GPX/ToDevice. A writable mount is required; see GPX.md.","GPX-Dateien in Downloads/openExpress-UT/GPX/ToDevice ablegen. Schreibbarer Speicher erforderlich; siehe GPX.md."))
                if(gp.folder_error) add(t("Downloads folder unavailable","Download-Ordner nicht verfügbar"))
                var outgoing=gp.files||[]
                if(!outgoing.length) add(t("No staged GPX files","Keine bereitgestellten GPX-Dateien"))
                for(i=0;i<outgoing.length;i++) {
                    var gf=outgoing[i], key=l.id+":"+l.bus+":"+l.addr+":"+gf.token
                    var confirm=gpxConfirm===key
                    add(gf.name,confirm?t("Tap again to confirm upload to Garmin","Erneut antippen, um Upload auf Garmin zu bestätigen"):Math.ceil(gf.size/1024)+" KiB · "+t("Tap to send","Zum Senden antippen"),gpReady?(confirm?"gpx_send":"gpx_select"):"",{token:gf.token,key:key,device:l.id})
                }
            }
            section(t("Bluetooth · experimental","Bluetooth · experimentell"))
            var gbDevices=(bluetooth.devices||[]).filter(function(x){return x.gps})
            var gbReady=gb.online && !active
            if(!gb.online) add(t("Bluetooth GPX helper offline","Bluetooth-GPX-Dienst offline"),t("Install the complete release ZIP.","Vollständiges Release-ZIP installieren."))
            else {
                if(gbReady) add(t("Discover and pair GPSMAP","GPSMAP suchen und koppeln"),t("Enable pairing mode on the handheld. Select the live Bluetooth identity when it appears.","Kopplungsmodus am Handgerät aktivieren. Erkannte Bluetooth-Identität auswählen."),"gpx_ble_discover","")
                if(gbReady) add(t("Discover and import recorded tracks","GPSMAP suchen und Tracks importieren"),t("Select one identity; wait for its live link or pair it, then import FIT activities as GPX in the same session.","Eine Identität wählen; auf Verbindung warten oder koppeln, dann FIT-Aktivitäten in derselben Sitzung als GPX importieren."),"gpx_ble_discover_tracks","")
                if(gb.mode==="discover" || gb.mode==="discover-tracks") {
                    var liveImport=gb.mode==="discover-tracks"
                    var scanning=gb.online && gb.code==="running" && gb.stage==="discovering-gpsmap"
                    if(scanning) add(gb.target_wait?t("Waiting for selected GPSMAP…","Warte auf ausgewählten GPSMAP…"):t("Searching for GPSMAP identities…","Suche nach GPSMAP-Identitäten…"),(gb.seconds_remaining!==undefined?gb.seconds_remaining+" s · ":"")+(gb.target_wait?(gb.target_name||"GPSMAP")+" · "+(gb.target_identity||"")+"\n"+t("Waiting for this exact identity to advertise or connect.","Warte auf Suchmeldung oder Verbindung genau dieser Identität."):(liveImport?t("Select one identity to import when connected. Unpaired identities require pairing confirmation.","Eine Identität für Import bei Verbindung auswählen. Ungekoppelte Identitäten erfordern Kopplungsbestätigung."):t("Tap Pair on the desired identity. Confirm any PIN in the system dialog.","Gewünschte Identität koppeln. PIN ggf. im Systemdialog bestätigen."))))
                    var discovered=gb.discovered||[]
                    for(var di=0;di<discovered.length;di++) {
                        var candidate=discovered[di], canPair=scanning && !gpxBleRequesting && !gb.target_wait && !candidate.blocked && ((liveImport && candidate.paired) || (candidate.fresh && !candidate.paired))
                        var identityLabel=candidate.name+(candidate.identity_suffix?" · "+candidate.identity_suffix:"")
                        var desc=(candidate.connected?t("Connected","Verbunden"):(candidate.paired?t("Paired","Gekoppelt"):t("Not paired","Nicht gekoppelt")))+" · "+(candidate.address_type||"")
                        if(scanning) desc+=" · "+(candidate.fresh?t("Recently seen","Kürzlich erkannt"):t("Waiting for a fresh discovery update","Warte auf aktuelle Suchmeldung"))
                        if(present(candidate.rssi)) desc+=" · "+candidate.rssi+" dBm"
                        if(candidate.gfdi) desc+=" · "+t("Garmin BLE service seen","Garmin-BLE-Dienst erkannt")
                        if(candidate.blocked) desc+=" · "+t("Blocked by system","Vom System blockiert")
                        add((canPair?(liveImport?(candidate.paired?t("Import from ","Import von "):t("Pair and import from ","Koppeln und Import von ")):t("Pair ","Koppeln: ")):"")+identityLabel,desc,canPair?"gpx_ble_pair":"",{job:gb.id,device:candidate.id},"","discovery-"+candidate.id)
                    }
                    if(scanning && !gpxBleRequesting) add(t("Finish discovery","Suche beenden"),"","gpx_ble_pair",{job:gb.id,device:"finish"})
                    if(scanning && gb.selection_error) add(gpxBleMessage(gb.selection_error))
                }
                if(!gbDevices.length && gb.mode!=="discover" && gb.mode!=="discover-tracks") add(t("No paired GPSMAP identities","Keine gekoppelten GPSMAP-Identitäten"),t("Discover and pair from openExpress first.","Zuerst in openExpress suchen und koppeln."))
            }
            for(i=0;i<gbDevices.length;i++) {
                var gps=gbDevices[i]
                add(gps.name+(gps.identity_suffix?" · "+gps.identity_suffix:""),(gps.connected?t("Connected","Verbunden"):t("Paired","Gekoppelt"))+" · "+(gps.ftp?t("FTP advertised","FTP gemeldet"):t("FTP not advertised","FTP nicht gemeldet"))+" · "+(gps.gfdi?t("Garmin BLE service seen","Garmin-BLE-Dienst erkannt"):t("Garmin BLE service unconfirmed","Garmin-BLE-Dienst unbestätigt")),"","","","gps-"+gps.id)
                if(gbReady) {
                    add(t("Import original GPX over Bluetooth","Original-GPX per Bluetooth importieren"),t("Only if the device exposes standard FTP file transfer.","Nur bei Standard-FTP-Dateiübertragung des Geräts."),"gpx_ble_files",gps.id)
                    add(t("Import recorded tracks as GPX","Aufgezeichnete Tracks als GPX importieren"),t("Starts Garmin sync and converts compatible recorded FIT activities to GPX; may answer a clock request. Not original GPX.","Startet Garmin-Sync und konvertiert kompatible FIT-Aktivitäten zu GPX; kann Uhrzeitanfragen beantworten. Keine Original-GPX."),"gpx_ble_tracks",gps.id)
                    add(t("Check Bluetooth capabilities","Bluetooth-Funktionen prüfen"),t("Inspect the advertised services; no files downloaded.","Gemeldete Dienste prüfen; keine Dateien herunterladen."),"gpx_ble_probe",gps.id)
                    add(t("Connect GPSMAP (keep connected)","GPSMAP verbinden (Verbindung halten)"),t("Scan for the GPSMAP and verify the link; leave it connected on success.","GPSMAP suchen und Verbindung prüfen; bei Erfolg verbunden lassen."),"gpx_ble_link",gps.id)
                    add(t("Start Garmin sync and inspect files","Garmin-Sync starten und Dateien prüfen"),t("Active companion setup and catalog only; answers a requested clock sync. No user files transferred.","Aktive Begleit-App-Einrichtung und Dateikatalog; beantwortet Uhrzeitanfrage. Keine Benutzerdateien übertragen."),"gpx_ble_active",gps.id)
                    add(t("Observe companion connection (60 s)","Begleit-App-Verbindung beobachten (60 s)"),t("Keep the Garmin session open; observe whether the pairing screen closes. No file downloads.","Garmin-Verbindung offen halten; prüfen, ob der Kopplungsbildschirm schließt. Kein Dateidownload."),"gpx_ble_observe",gps.id)
                    add(t("Inspect available Garmin files","Verfügbare Garmin-Dateien prüfen"),t("Read only the file catalog and report types and counts.","Nur Dateikatalog lesen und Typen sowie Anzahl anzeigen."),"gpx_ble_catalog",gps.id)
                    add(t("Test Multi-Link handshake (RX)","Multi-Link-Handshake testen (RX)"),t("Recommended first for GPSMAP. No files downloaded.","Für GPSMAP zuerst empfohlen. Kein Dateidownload."),"gpx_ble_handshake_rx",gps.id)
                    add(t("Test Multi-Link handshake (TX)","Multi-Link-Handshake testen (TX)"),t("Alternative registration channel. No files downloaded.","Alternativer Registrierungskanal. Kein Dateidownload."),"gpx_ble_handshake_tx",gps.id)
                    add(t("Test legacy GFDI handshake","Älteren GFDI-Handshake testen"),t("Test the separate legacy Garmin service. No files downloaded.","Separaten älteren Garmin-Dienst testen. Kein Dateidownload."),"gpx_ble_handshake_legacy",gps.id)
                }
            }
            if(gb.code) {
                if(gb.code==="error") add(gpxBleMessage(gb.error),t("USB GPX remains available.","USB-GPX bleibt verfügbar."))
                else if(gb.mode==="discover" || gb.mode==="discover-tracks") {
                    if(gb.stage==="pairing-gpsmap") add(t("Pairing GPSMAP…","GPSMAP wird gekoppelt…"),(gb.pair_name||"")+" · "+(gb.pair_identity||"")+"\n"+t("Confirm the matching passkey in the system Bluetooth prompt, if requested.","Passenden PIN ggf. im Bluetooth-Systemdialog bestätigen."))
                    else if(gb.mode==="discover-tracks" && (gb.stage==="live-import-complete" || (gb.stage!=="discovering-gpsmap" && gb.stage!=="pair-refresh" && gb.stage!=="discovery-complete" && gb.stage!=="pair-complete"))) {
                        add(gb.code==="done"?t("Bluetooth track import complete","Bluetooth-Trackimport beendet"):t("Preparing or importing GPSMAP tracks…","GPSMAP-Trackimport läuft…"),(gb.added||0)+" "+t("copied","kopiert")+" · "+(gb.skipped||0)+" "+t("known","bekannt")+" · "+(gb.failed||0)+" "+t("rejected","abgelehnt")+(gb.no_gps?" · "+gb.no_gps+" "+t("without GPS","ohne GPS"):"")+"\nDownloads/openExpress-UT/GPX/FromDevice")
                    }
                    else if(gb.stage==="pair-complete") add(t("Bluetooth pairing completed","Bluetooth-Kopplung abgeschlossen"),t("Scan again to pair another identity, or select a paired GPSMAP for sync.","Für weitere Identität erneut suchen oder gekoppelten GPSMAP für Sync auswählen."))
                    else if(gb.stage==="pair-refresh") add(t("Pair request completed; refresh identities","Kopplungsanfrage beendet; Identitäten aktualisieren"),t("BlueZ changed the device object. Check the paired list.","BlueZ hat das Geräteobjekt geändert. Gekoppelte Liste prüfen."))
                    else if(gb.code==="done") add(t("Discovery complete","Suche abgeschlossen"),t("Start another scan to pair an identity.","Zum Koppeln einer Identität neue Suche starten."))
                }
                else if(gb.mode==="link-connect") {
                    add(gb.code==="done"?t("GPSMAP Bluetooth link ready","GPSMAP-Bluetooth-Verbindung bereit"):t("Connecting GPSMAP…","GPSMAP wird verbunden…"),
                        gb.code==="done"?t("Connection left open. Start Garmin sync next.","Verbindung bleibt offen. Anschließend Garmin-Sync starten."):t("Checking BLE discovery, connection and services.","Prüfe BLE-Suche, Verbindung und Dienste."))
                }
                else if(gb.mode==="probe" && gb.code!=="done") add(t("Checking Bluetooth capabilities…","Bluetooth-Funktionen werden geprüft…"),t("No files downloaded.","Kein Dateidownload."))
                else if(gb.mode==="probe" && gb.code==="done") {
                    add(t("Bluetooth capabilities","Bluetooth-Funktionen"),(gb.ftp?t("FTP advertised","FTP gemeldet"):t("No FTP profile","Kein FTP-Profil"))+" · "+(gb.gfdi?t("Garmin BLE service seen","Garmin-BLE-Dienst erkannt"):t("No known Garmin BLE service","Kein bekannter Garmin-BLE-Dienst")))
                    var uuids=gb.uuids||[]
                    for(var ui=0;ui<uuids.length;ui++) add(uuids[ui])
                    var chars=gb.characteristics||[]
                    for(var ci=0;ci<chars.length;ci++) add(chars[ci].uuid,(chars[ci].flags||[]).join(" · ")+"\n"+chars[ci].service)
                } else if(gb.mode==="observe-companion") {
                    add(gb.code==="done"?t("Companion observation complete","Verbindungsbeobachtung abgeschlossen"):t("Observing companion connection…","Begleit-App-Verbindung wird beobachtet…"),
                        (gb.seconds_remaining!==undefined && gb.code!=="done"?gb.seconds_remaining+" s · ":"")+t("No files downloaded","Keine Dateien heruntergeladen"))
                } else if(gb.mode==="catalog" || gb.mode==="active-catalog") {
                    add(gb.code==="done"?t("Garmin file catalog inspected","Garmin-Dateikatalog geprüft"):t("Inspecting file catalog…","Dateikatalog wird geprüft…"),
                        gb.catalog_entries!==undefined?(gb.catalog_entries||0)+" "+t("entries","Einträge")+" · "+(gb.catalog_type_count||0)+" "+t("types","Typen"):t("No user files downloaded","Keine Benutzerdaten heruntergeladen"))
                } else if((gb.mode||"").indexOf("handshake-")===0) {
                    add(gb.code==="done"?t("Garmin handshake probe completed","Garmin-Handshake-Test abgeschlossen"):t("Testing Garmin handshake…","Garmin-Handshake wird geprüft…"),
                        t("No files downloaded","Keine Dateien heruntergeladen"))
                } else {
                    add(gb.code==="done"?t("Bluetooth import complete","Bluetooth-Import beendet"):gpxMessage(gb.code),
                        (gb.added||0)+" "+t("copied","kopiert")+" · "+(gb.skipped||0)+" "+t("known","bekannt")+" · "+(gb.failed||0)+" "+t("rejected","abgelehnt")+(gb.no_gps?" · "+gb.no_gps+" "+t("without GPS","ohne GPS"):"")+"\n"+t("Downloads/openExpress-UT/GPX/FromDevice","Downloads/openExpress-UT/GPX/FromDevice"))
                }
            }
            if(gb.stage) {
                var details=(gb.mode||"")+" · "+(gb.transport||"")+"\n"+gb.stage
                if(gb.target_identity) details+="\n"+t("Selected GPSMAP identity","Ausgewählte GPSMAP-Identität")+": "+gb.target_identity
                if(gb.pair_reply) details+="\n"+t("BlueZ Pair reply","BlueZ-Kopplungsantwort")+": "+gb.pair_reply
                if(gb.pair_reason) details+="\n"+t("Pair failure reason","Kopplungsfehlerursache")+": "+gb.pair_reason
                if(gb.pair_reason==="no-system-agent") details+="\n"+t("No system pairing agent. Exit terminal Bluetooth sessions and enable Bluetooth in system settings.","Kein System-Kopplungsagent. Bluetooth-Terminalsitzungen beenden und Bluetooth in den Systemeinstellungen aktivieren.")
                if(gb.paired!==undefined) details+="\n"+t("Paired","Gekoppelt")+": "+(gb.paired?t("Yes","Ja"):t("No","Nein"))
                if(gb.bonded!==undefined) details+="\n"+t("Bonded","Bindung gespeichert")+": "+(gb.bonded?t("Yes","Ja"):t("No","Nein"))
                if(gb.connect_reply) details+="\n"+t("BlueZ Connect reply","BlueZ-Verbindungsantwort")+": "+gb.connect_reply
                if(gb.connect_reason) details+="\n"+t("BlueZ failure reason","BlueZ-Fehlerursache")+": "+gb.connect_reason
                if(gb.scan_state) details+="\n"+t("LE discovery session","BLE-Suchlauf")+": "+gb.scan_state
                if(gb.scan_target_seen!==undefined) details+="\n"+t("Fresh GPSMAP discovery update","Aktuelle GPSMAP-Suchmeldung")+": "+(gb.scan_target_seen?t("Seen","Erkannt"):t("Not observed","Nicht beobachtet"))
                if(gb.scan_rssi!==undefined) details+=" · "+gb.scan_rssi+" dBm"
                if(gb.scan_error) details+="\n"+t("LE scan error","BLE-Suchfehler")+": "+gb.scan_error+(gb.scan_reason?" · "+gb.scan_reason:"")
                if(gb.scan_stop_error) details+="\n"+t("LE scan release error","BLE-Suche Beendigungsfehler")+": "+gb.scan_stop_error
                if(gb.link_connected!==undefined) details+="\n"+t("Bluetooth link at check","Bluetooth-Verbindung bei Prüfung")+": "+(gb.link_connected===null?t("Unknown","Unbekannt"):(gb.link_connected?t("Connected","Verbunden"):t("Disconnected","Getrennt")))
                if(gb.services_resolved!==undefined) details+="\n"+t("Services resolved","Dienste aufgelöst")+": "+(gb.services_resolved===null?t("Unknown","Unbekannt"):(gb.services_resolved?t("Yes","Ja"):t("No","Nein")))
                if(gb.connection_elapsed!==undefined) details+="\n"+t("Connection check elapsed","Verbindungsprüfung Dauer")+": "+gb.connection_elapsed+" s"
                if(gb.connection_property_error) details+="\n"+t("Property check error","Geräteabfragefehler")+": "+gb.connection_property_error
                if(gb.data_write_mode) details+="\n"+t("Data write mode","Daten-Schreibmodus")+": "+gb.data_write_mode
                if(gb.registration_write_mode) details+="\n"+t("Registration write mode","Registrierungs-Schreibmodus")+": "+gb.registration_write_mode
                if(gb.registration_status!==undefined) details+="\n"+t("Registration status","Registrierungsstatus")+": "+gb.registration_status
                if(gb.last_message!==undefined) details+="\n"+t("Last GFDI message","Letzte GFDI-Nachricht")+": "+gb.last_message+" ("+gb.last_message_size+" B)"
                if(gb.protocol_version!==undefined) details+="\n"+t("Protocol version","Protokollversion")+": "+gb.protocol_version
                if(gb.modern_protocol!==undefined) details+="\n"+t("Modern protocol","Modernes Protokoll")+": "+(gb.modern_protocol?t("Yes","Ja"):t("No","Nein"))
                if(gb.authentication_message!==undefined) details+="\n"+t("Authentication message","Authentifizierungsnachricht")+": "+gb.authentication_message
                if(gb.file_types_status!==undefined) details+="\n"+t("File types response","Dateityp-Antwort")+": "+gb.file_types_status
                if(gb.file_types_count!==undefined) details+=" · "+gb.file_types_count+" "+t("types","Typen")
                if(gb.file_types_decoded) details+="\n"+t("Explicit GPX types","Explizite GPX-Typen")+": "+((gb.gpx_types||[]).join(", ")||t("None reported","Keine gemeldet"))
                if(gb.response_to!==undefined) details+="\n"+t("Response to / status","Antwort auf / Status")+": "+gb.response_to+" / "+gb.response_status
                if(gb.seconds_remaining!==undefined && (gb.mode==="observe-companion" || gb.mode==="active-catalog")) details+="\n"+t("Remaining","Verbleibend")+": "+gb.seconds_remaining+" s"
                if(gb.sync_ready_status!==undefined) details+="\nSYNC_READY "+t("status","Status")+": "+(gb.sync_ready_status===-1?t("No response","Keine Antwort"):gb.sync_ready_status)
                if(gb.sync_request_received!==undefined) details+="\n"+t("Sync request received","Sync-Anfrage empfangen")+": "+(gb.sync_request_received?t("Yes","Ja"):t("No","Nein"))
                if(gb.gdi_request_status!==undefined) details+="\nGDI "+t("request status","Anfragestatus")+": "+(gb.gdi_request_status===-1?t("No response","Keine Antwort"):gb.gdi_request_status)
                if(gb.gdi_sync_status!==undefined) details+="\nGDI "+t("sync response","Sync-Antwort")+": "+gb.gdi_sync_status
                if(gb.directory_filter_status!==undefined) details+="\n"+t("Directory filter status","Verzeichnisfilter-Status")+": "+(gb.directory_filter_status===-1?t("No response","Keine Antwort"):gb.directory_filter_status)
                if(gb.time_request_answered) details+="\n"+t("Requested clock response sent","Angeforderte Uhrzeitantwort gesendet")
                if(gb.total!==undefined && (gb.mode==="tracks" || gb.mode==="discover-tracks")) details+="\n"+t("FIT activities in catalog","FIT-Aktivitäten im Katalog")+": "+gb.total
                if(gb.catalog_bytes!==undefined) details+="\n"+t("Catalog bytes","Katalogbytes")+": "+gb.catalog_bytes
                if(gb.dbus_error) details+="\n"+gb.dbus_error
                add(gb.mode==="discover"?t("GPSMAP pairing details","GPSMAP-Kopplungsdetails"):t("Garmin handshake details","Garmin-Handshake-Details"),details,"","","","gps-diagnostics")
                if(gb.notify_uuid) add(t("Notification characteristic","Benachrichtigungsmerkmal"),gb.notify_uuid)
                if(gb.write_uuid) add(t("Data-write characteristic","Daten-Schreibmerkmal"),gb.write_uuid)
                if(gb.received_message_ids && gb.received_message_ids.length) add(t("Received GFDI message IDs","Empfangene GFDI-Nachrichtentypen"),gb.received_message_ids.join(", "))
                if(gb.unsupported_message_ids && gb.unsupported_message_ids.length) add(t("Unsupported requests","Nicht unterstützte Anfragen"),gb.unsupported_message_ids.join(", "))
                var ftypes=gb.file_type_entries||[]
                for(var fi=0;fi<ftypes.length;fi++) {
                    var ft=ftypes[fi]
                    add(t("Advertised file type","Gemeldeter Dateityp")+" "+ft.type+"/"+ft.subtype,ft.label||"")
                }
                var ct=gb.catalog_types||[]
                for(var cti=0;cti<ct.length;cti++) {
                    var ce=ct[cti]
                    add(t("Catalog type","Katalogtyp")+" "+ce.type+"/"+ce.subtype,ce.count+" "+t("entries","Einträge")+" · "+ce.readable+" "+t("readable without file encryption","ohne Dateiverschlüsselung lesbar"))
                }
            }
        } else {
            section(t("PREFERENCES","EINSTELLUNGEN"))
            add(t("Language","Sprache"),de?"Deutsch":"English","de",!de)
            add(t("Appearance","Darstellung"),dark?t("Dark","Dunkel"):t("Light","Hell"),"dark",!dark)
            add(t("Units","Einheiten"),imperial?"mi · ft · °F":"km · m · °C","imperial",!imperial)
            section(t("STORAGE & DIAGNOSTICS","SPEICHER & DIAGNOSE"))
            add(info.free+" GiB "+t("free","frei"),"~/.local/share/openexpress.private/inbox/")
            add(message(l.code),t("USB diagnostics","USB-Diagnose"),"devices")
            diagnosticControls()
            add(t("Installation & privacy","Installation & Datenschutz"),t("Local data; optional companion features may use the network. Support and setup: github.com/pippaspliniusplus/psychic-octo-chainsaw", "Lokale Daten; optionale Begleitfunktionen können das Netzwerk nutzen. Hilfe und Einrichtung: github.com/pippaspliniusplus/psychic-octo-chainsaw"))
            add("openExpress   /   0.52.11",t("Offline · Preview · GPL-3.0-or-later","Offline · Vorschau · GPL-3.0-or-later"))
        }
        return list
    }
    function go(index) {
        gpxConfirm=""
        page=index
        selected=null
        fromCalendar=false
        healthDay=""; healthMode="daily"; dayRequest++; dayPending=false
        if(index===4 || index===5) refreshCurrentDay()
        feed.positionViewAtBeginning()
    }
    function uniqueText(r) {
        return r.unique_files+" "+t("unique verified FITs","eindeutige geprüfte FITs")+" · "+r.verified_references+" "+t("verified references","geprüfte Referenzen")+" · "+r.duplicate_references+" "+t("duplicates","Duplikate")+"\n"+((r.unique_activities_added||0)+(r.unique_activities_known||0))+" "+t("unique activities","eindeutige Aktivitäten")+" · "+((r.unique_snapshots_added||0)+(r.unique_snapshots_known||0))+" "+t("unique snapshots","eindeutige Snapshots")
    }
    function descriptorText(r) {
        return (r.file_types_count||0)+" "+t("advertised types","gemeldete Typen")+" · "+(r.file_types_bytes||0)+" B · "+(r.file_types_decoded?t("decoded","dekodiert"):t("layout unconfirmed","Struktur unbestätigt"))
    }
    function act(r) {
        var k=r.action
        if(k==="diagnostics_export") exportDiagnostics()
        else if(k==="diagnostic_expand") { var next=Object.assign({},diagnosticExpanded); next[r.value]=!next[r.value]; diagnosticExpanded=next }
        else if(k==="fit_archive") { archiveSearch=""; archiveSelected=null; archiveResult={}; archiveRaw=false; archiveRequest++; go(10) }
        else if(k==="fit_archive_open") { archiveSearch=""; openArchive(r.value) }
        else if(k==="fit_raw") archiveRaw=!archiveRaw
        else if(k==="gpx_ble_discover") sendGpxBle("discover", "")
        else if(k==="gpx_ble_discover_tracks") sendGpxBle("discover-tracks", "")
        else if(k==="gpx_ble_pair") selectGpxBle(r.value.job,r.value.device)
        else if(k==="gpx_ble_files") sendGpxBle("files",r.value)
        else if(k==="gpx_ble_tracks") sendGpxBle("tracks",r.value)
        else if(k==="gpx_ble_probe") sendGpxBle("probe",r.value)
        else if(k==="gpx_ble_link") sendGpxBle("link-connect",r.value)
        else if(k==="gpx_ble_active") sendGpxBle("active-catalog",r.value)
        else if(k==="gpx_ble_observe") sendGpxBle("observe-companion",r.value)
        else if(k==="gpx_ble_catalog") sendGpxBle("catalog",r.value)
        else if(k==="gpx_ble_handshake_rx") sendGpxBle("handshake-ml-rx",r.value)
        else if(k==="gpx_ble_handshake_tx") sendGpxBle("handshake-ml-tx",r.value)
        else if(k==="gpx_ble_handshake_legacy") sendGpxBle("handshake-legacy",r.value)
        else if(k==="gpx_select") gpxConfirm=r.value.key
        else if(k==="gpx_send") sendGpx("push",r.value.device,r.value.token)
        else if(k==="gpx_pull") sendGpx("pull",r.value,"")
        else if(k==="pdf_report") exportReport(r.value.mode,r.value.anchor)
        else if(k==="manual_open") openManual(r.value)
        else if(k==="manual_new") beginManual(r.value)
        else if(k==="manual_edit") beginManual(r.value.kind,r.value)
        else if(k==="devices") go(2)
        else if(k==="health") go(4)
        else if(k==="scale") openScale()
        else if(k==="bpm") openScale("bpm")
        else if(k==="scale_file") loadScale(r.value,30)
        else if(k==="scale_days" && scaleSelection) loadScale(scaleSelection,r.value)
        else if((k==="scale_include" || k==="bpm_include") && scaleSelection) {
            var chosen=r.value, target=page
            py.call(k==="bpm_include"?"mobile.bpm_include":"mobile.scale_include",[chosen.id,!chosen.included],function(ok) {
                if(!ok) errorText=t("File changed or unavailable","Datei geändert oder nicht verfügbar")
                else { errorText=""; if(page===target) openScale(target===8?"bpm":"scale"); else refresh() }
            })
        }
        else if(k==="scale_clear" || k==="bpm_clear") py.call(k==="bpm_clear"?"mobile.bpm_clear":"mobile.scale_clear",[],function(ok) {
            if(ok) { if(page===7 || page===8) openScale(page===8?"bpm":"scale"); else refresh() }
        })
        else if(k==="calendar") go(5)
        else if(k==="statistics") openStatistics(r.value)
        else if(k==="statistics_back") go(periodOrigin)
        else if(k==="snapshots") { go(4); healthMode="snapshots" }
        else if(k==="open_daily") { if(page===5) fromCalendar=true; loadDay(r.value) }
        else if(k==="all") {filterName=""; go(1)}
        else if(k==="back") go(1)
        else if(k==="scan") refresh()
        else if(k==="garmin_web") Qt.openUrlExternally("https://connect.garmin.com/modern/import-data")
        else if(k==="filter") filterName=sportFilters[(sportFilters.indexOf(filterName)+1)%sportFilters.length]
        else if(k==="open" || k==="open_health") {
            stats={loading:true}
            fromCalendar=page===5
            page=k==="open_health"?4:1
            if(k==="open_health") { healthMode="snapshots"; healthDay=""; dayRequest++ }
            selected=r.value
            feed.positionViewAtBeginning()
            var key=selected.id
            py.call("mobile.details",[key],function(result){if(selected && selected.id===key) stats=result})
        } else if(k) {
            py.call("mobile.change",[k,r.value],function(ok){
                errorText=ok?"":t("Device unavailable or sync already running","Gerät nicht verfügbar oder Sync läuft bereits")
                poll()
            })
        }
    }
    function refresh() {
        if(busy || !ready) return
        busy=true
        py.call("mobile.scan",[],function(result){dataSet=result;if(sportFilters.indexOf(filterName)<0) filterName="";busy=false;if(page===4 && healthMode==="daily" && healthDay) loadDay(healthDay,false);else if(page===6) loadPeriod(periodMode,periodAnchor,false)})
    }
    function poll() {
        if(!ready || polling || busy) return
        polling=true
        py.call("mobile.state",[],function(result){
            polling=false
            if(info.live.id!==result.live.id || info.live.bus!==result.live.bus || info.live.addr!==result.live.addr) gpxConfirm=""
            if(JSON.stringify(info)!==JSON.stringify(result)) info=result
            if(diagnosticFeedback.ok && result.diagnostics_export && result.diagnostics_export.id===diagnosticFeedback.id) diagnosticFeedback={}
            if(pdfFeedback.ok && result.report_export && result.report_export.id===pdfFeedback.id) pdfFeedback={}
            if(seenRevision!==String(result.revision) && (seenRevision==="" || (result.live.code!=="importing" && (!result.ble || result.ble.code!=="importing")))) {
                seenRevision=String(result.revision)
                refresh()
            }
        })
    }
    Timer { interval: (win.info.gpx_ble && (win.info.gpx_ble.mode==="discover" || win.info.gpx_ble.mode==="discover-tracks") && win.info.gpx_ble.code==="running")?1500:4000; running: Qt.application.state===Qt.ApplicationActive; repeat: true; onTriggered: { win.refreshCurrentDay(); win.poll() } }
    // Keep the time-based chart moving even if the watch sends no new files.
    Timer {
        interval: 60000; repeat: true
        running: win.ready && Qt.application.state===Qt.ApplicationActive && win.dailyHealthVisible() && win.healthDay===win.currentDay
        onTriggered: win.refreshVisibleHealth()
    }
    // After rotation settles, issue one more hide request in case the old
    // input surface survived the first one. A new search focus cancels it.
    Timer {
        id: searchKeyboardRetry
        interval: 350
        repeat: false
        onTriggered: win.finishSearchKeyboardDismissal()
    }
    // A non-text focus target ensures search does not retain keyboard focus.
    Item { id: searchFocusSink; width:0; height:0; activeFocusOnTab:false }
    // Mobile apps may be suspended across midnight, so catch up on resume.
    Connections {
        target: Qt.application
        function onStateChanged() {
            if(Qt.application.state===Qt.ApplicationActive) {
                win.finishSearchKeyboardDismissal()
                win.refreshCurrentDay()
                win.refreshVisibleHealth()
            } else if(Qt.application.state===Qt.ApplicationHidden ||
                      Qt.application.state===Qt.ApplicationSuspended) {
                win.dismissSearchKeyboard()
            }
        }
    }
    Python {
        id: py
        Component.onCompleted: {
            addImportPath(Qt.resolvedUrl("."))
            importModule("mobile",function(){win.ready=true;win.poll()})
        }
        onError: { if(win.diagnosticRequesting) {win.diagnosticRequesting=false;win.diagnosticFeedback={code:"error",error:"generate"}}; win.gpxRequesting=false; win.gpxBleRequesting=false; if(win.pdfRequesting) {win.pdfRequesting=false;win.pdfFeedback={code:"error",error:"generate"}}; win.errorText=traceback; win.busy=false; win.polling=false; win.dayPending=false; if(win.page===9) {win.manualBusy=false;win.manualError=win.manualErrorMessage("");if(!win.manualDraft) win.manualData={error:true}}; if(win.page===6) win.periodData={error:true}; if(win.page===7 || win.page===8) {win.scaleSources={};win.scaleResult={error:true}} }
    }
    Rectangle {
        anchors.fill: parent
        color: win.bg
        Column {
            anchors.fill: parent
            Item {
                width: parent.width; height: 74*u
                Text { x:18*u; anchors.verticalCenter:parent.verticalCenter; text:page===0?"openExpress":page===6?t("Statistics","Statistik"):page===7?t("Scale","Waage"):page===8?t("Blood pressure","Blutdruck"):page===9?t("Measurements","Messwerte"):page===10?t("FIT archive","FIT-Archiv"):tabs[page]; color:win.ink; font.pixelSize:25*u; font.bold:true }
                Text { anchors.right:parent.right; anchors.rightMargin:18*u; anchors.verticalCenter:parent.verticalCenter; text:busy?"•••":"0.52.11"; color:accent; font.pixelSize:13*u }
            }
            Item {
                id: searchBar
                width:parent.width
                visible:win.searchVisible
                height:visible?56*u:0
                Rectangle {
                    id: searchBox
                    x:15*u; width:parent.width-30*u; height:45*u
                    radius:10*u; color:win.panel
                    border.width:searchInput.activeFocus?2*u:1*u
                    border.color:searchInput.activeFocus?win.accent:win.muted
                    Item {
                        x:12*u; width:20*u; height:20*u
                        anchors.verticalCenter:parent.verticalCenter
                        Rectangle {
                            x:0; y:0; width:13*u; height:13*u; radius:width/2
                            color:"transparent"; border.width:1.6*u; border.color:win.muted
                        }
                        Rectangle {
                            x:11*u; y:11*u; width:8*u; height:1.8*u; radius:height/2
                            color:win.muted; rotation:45; transformOrigin:Item.Left
                        }
                    }
                    TextInput {
                        id:searchInput
                        x:39*u; width:Math.max(1,parent.width-87*u); height:parent.height
                        text:win.activeSearch
                        color:win.ink; font.pixelSize:16*u; clip:true
                        selectionColor:win.accent; selectedTextColor:win.bg
                        verticalAlignment:TextInput.AlignVCenter
                        selectByMouse:true; maximumLength:160
                        inputMethodHints:Qt.ImhNoPredictiveText
                        property string fieldLabel:win.page===3?win.t("Search settings","Einstellungen suchen"):win.page===10?win.t("Search FIT archive","FIT-Archiv durchsuchen"):win.t("Search devices and status","Geräte und Status suchen")
                        Accessible.name:fieldLabel
                        onTextEdited:win.setSearchQuery(text)
                        onActiveFocusChanged:win.searchFocusChanged(activeFocus)
                        onAccepted:win.dismissSearchKeyboard()
                        Keys.onEscapePressed:{ win.setSearchQuery(""); win.dismissSearchKeyboard() }
                        Text {
                            anchors.fill:parent
                            visible:!searchInput.text.length
                            text:searchInput.fieldLabel+"…"
                            color:win.muted; font.pixelSize:16*u
                            verticalAlignment:Text.AlignVCenter
                            elide:Text.ElideRight
                        }
                    }
                    Item {
                        id: searchClear
                        width:45*u; height:parent.height; anchors.right:parent.right
                        visible:searchInput.text.length>0
                        Accessible.role:Accessible.Button
                        Accessible.name:win.t("Clear search","Suche löschen")
                        Text { anchors.centerIn:parent; text:"×"; font.pixelSize:25*u; color:win.accent }
                        MouseArea { anchors.fill:parent; onClicked:win.setSearchQuery("") }
                    }
                }
            }
            ListView {
                id: feed
                width: parent.width
                visible: !(win.page===9 && win.manualDraft)
                height: visible ? Math.max(0,parent.height-140*u-searchBar.height) : 0
                clip:true
                spacing:9*u
                model: win.page===2 ? deviceRows : win.dailyHealthVisible() ? healthRows : win.contentRows
                onMovementEnded: {
                    if(win.page===2) win.syncDeviceRows()
                    else if(win.dailyHealthVisible()) win.syncHealthRows()
                }
                footer: Item {width:1;height:14*u}
                delegate: Rectangle {
                    id: card
                    property var entry: (win.page===2 || win.dailyHealthVisible()) ? JSON.parse((typeof rowJson!=="undefined" && rowJson)||"{}") : (typeof modelData!=="undefined" ? modelData : {})
                    property bool small: entry.kind==="section" || entry.kind==="group"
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
                            width:parent.width; text:entry.heading||""; visible:text.length>0; textFormat:Text.PlainText
                            color:small || entry.kind==="hero"?win.accent:win.ink
                            font.pixelSize:(entry.kind==="group"?19:small?13:entry.kind==="hero"?24:16)*u
                            font.bold:true; wrapMode:Text.WrapAnywhere
                        }
                        Text {
                            width:parent.width; text:entry.body||""; visible:text.length>0; textFormat:Text.PlainText
                            color:win.muted; font.pixelSize:15*u; wrapMode:Text.Wrap
                        }
                        Loader {
                            width:parent.width
                            active:entry.kind==="period_control"
                            visible:active
                            height:active && item?item.implicitHeight:0
                            sourceComponent:PeriodControl {
                                mode:win.periodMode
                                caption:win.periodCaption()
                                navReady:!!win.periodData.start
                                nextAvailable:!!win.periodData.next && win.periodData.next<=win.currentDay
                                german:win.de
                                scaleUnit:win.u
                                ink:win.ink
                                muted:win.muted
                                background:win.bg
                                accent:win.accent
                                onModeChosen:if(value!==win.periodMode) win.loadPeriod(value,win.periodAnchor)
                                onStep: { if(delta<0 && win.periodData.previous) win.loadPeriod(win.periodMode,win.periodData.previous); else if(delta>0 && win.periodData.next && win.periodData.next<=win.currentDay) win.loadPeriod(win.periodMode,win.periodData.next) }
                                onCurrentChosen:win.loadPeriod(win.periodMode,win.currentDay)
                            }
                        }
                        Loader {
                            width:parent.width
                            active:entry.kind==="bpm_chart"
                            visible:active
                            height:active?195*u:0
                            sourceComponent:BloodPressureChart {
                                metric:card.entry.value||({points:[]})
                                systolicColor:win.dark?"#e68587":"#a83b50"
                                diastolicColor:win.dark?"#63b9e8":"#17689d"
                                axisColor:win.muted
                                scaleUnit:win.u
                                german:win.de
                            }
                        }
                        Loader {
                            width:parent.width
                            active:entry.kind==="period_chart"
                            visible:active
                            height:active?(card.entry.value.mode==="training_status"?Math.min(270,120+14*(card.entry.value.categories||[]).length):card.entry.value.training_trend && card.entry.value.mode==="status_months"?270:card.entry.value.mode==="status_months"?230:170)*u:0
                            sourceComponent:PeriodChart {
                                metric:card.entry.value||({points:[]})
                                lineColor:win.dark?(metric.color||win.accent):win.accent
                                axisColor:win.muted
                                scaleUnit:win.u
                                german:win.de
                            }
                        }
                        Loader {
                            width:parent.width
                            active:entry.kind==="calendar"
                            visible:active
                            height:active && item?item.implicitHeight:0
                            sourceComponent:MonthCalendar {
                                selectedDay:win.calendarDay
                                todayDay:win.currentDay
                                dayIndex:win.dataSet.calendar_days||({})
                                german:win.de
                                scaleUnit:win.u
                                ink:win.ink
                                muted:win.muted
                                panel:win.panel
                                background:win.bg
                                accent:win.accent
                                activityColor:win.dark?"#e5aa66":"#a65d13"
                                wellnessColor:win.dark?"#51cbb1":"#087d68"
                                snapshotColor:win.dark?"#ab96e8":"#7652ac"
                                scaleColor:win.dark?"#63b9e8":"#17689d"
                                bpmColor:win.dark?"#e68587":"#a83b50"
                                onDateChosen:win.calendarDay=day
                            }
                        }
                        Loader {
                            width:parent.width
                            active:entry.kind==="chart"
                            visible:active
                            height:active?148*u:0
                            sourceComponent:HealthChart {
                                metric:card.entry.value||({points:[]})
                                lineColor:win.dark?(metric.color||win.accent):win.accent
                                axisColor:win.muted
                                scaleUnit:win.u
                                beatLabel:win.t("beat","Schlag")
                                secondsLabel:"s"
                            }
                        }
                        Loader {
                            width:parent.width
                            active:entry.kind==="sleep"
                            visible:active
                            height:active?180*u:0
                            sourceComponent:SleepChart {
                                metric:card.entry.value
                                axisColor:win.muted
                                scaleUnit:win.u
                                german:win.de
                            }
                        }
                        Rectangle {
                            width:parent.width
                            height:entry.kind==="progress"?7*u:0
                            visible:entry.kind==="progress"
                            radius:height/2
                            color:win.bg
                            Rectangle {
                                height:parent.height
                                width:parent.width*(entry.kind==="progress" && entry.value.total>0?Math.min(1,entry.value.count/entry.value.total):0)
                                radius:height/2
                                color:win.accent
                            }
                        }
                    }
                    Text { visible:!!entry.action; text:"›"; color:accent; font.pixelSize:24*u; anchors.right:parent.right; anchors.rightMargin:14*u; anchors.verticalCenter:parent.verticalCenter }
                    MouseArea { id:tap; anchors.fill:parent; enabled:!!card.entry.action && win.ready; onClicked:{
                        win.dismissSearchKeyboard()
                        win.act(card.entry)
                    } }
                }
            }
            Loader {
                active:win.page===9 && !!win.manualDraft
                visible:active
                width:parent.width
                height:active?parent.height-140*u:0
                sourceComponent:ManualEntry {
                    initial:win.manualDraft||({})
                    german:win.de; scaleUnit:win.u
                    ink:win.ink; muted:win.muted; accent:win.accent; background:win.bg; panel:win.panel
                    busy:win.manualBusy; errorText:win.manualError
                    onSubmitted:win.saveManual(fields)
                    onCancelled:win.cancelManual()
                    onDeleteRequested:win.deleteManual()
                }
            }
            Rectangle {
                width:parent.width; height:66*u; color:win.panel
                Row {
                    anchors.fill:parent
                    Repeater {
                        model:win.tabs
                        delegate: Item {
                            width:parent.width/win.tabs.length; height:parent.height
                            Rectangle { anchors.horizontalCenter:parent.horizontalCenter; width:parent.width*0.62; height:3*u; color:win.accent; visible:index===page }
                            Text { anchors.centerIn:parent; width:parent.width-4*u; horizontalAlignment:Text.AlignHCenter; text:modelData; color:index===page?win.accent:win.muted; font.pixelSize:13*u; minimumPixelSize:9*u; fontSizeMode:Text.HorizontalFit; elide:Text.ElideRight; font.bold:index===page }
                            MouseArea {anchors.fill:parent; enabled:!(win.page===9 && win.manualDraft); onClicked:win.go(index)}
                        }
                    }
                }
            }
        }
    }
}
