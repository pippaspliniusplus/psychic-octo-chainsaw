import QtQuick 2.12

Flickable {
    id: form
    property var initial: ({})
    property bool german: false
    property real scaleUnit: 1
    property color ink: "#f1f8f8"
    property color muted: "#aec6ce"
    property color accent: "#76e5c4"
    property color background: "#0c1c25"
    property color panel: "#172e39"
    property bool busy: false
    property string errorText: ""
    property bool confirmDelete: false
    signal submitted(var fields)
    signal cancelled()
    signal deleteRequested()
    function t(en,de) { return german?de:en }
    property var specs: [
        {key:"date", label:t("Recording date · YYYY-MM-DD","Messdatum · JJJJ-MM-TT"),max:10},
        {key:"time", label:t("Recording time · HH:MM[:SS]","Messzeit · HH:MM[:SS]"),max:8}
    ].concat(initial.kind==="scale"?
        [{key:"weight",label:t("Weight (kg)","Gewicht (kg)"),max:8,decimal:true}]:
        initial.kind==="bpm"?
        [{key:"systolic",label:t("Systolic (mmHg)","Systolisch (mmHg)"),max:5,digits:true},
         {key:"diastolic",label:t("Diastolic (mmHg)","Diastolisch (mmHg)"),max:5,digits:true},
         {key:"pulse",label:t("Pulse (bpm) · optional","Puls (bpm) · optional"),max:3,digits:true}]:
        [{key:"pulse",label:t("Pulse (bpm)","Puls (bpm)"),max:3,digits:true}])
    function initialText(key) {
        var v=key==="date"||key==="time"?initial[key]:(initial.values||{})[key]
        return v===undefined||v===null?"":String(v)
    }
    function collect() {
        var values={}
        for(var i=0;i<specs.length;i++) values[specs[i].key]=inputs.itemAt(i).inputText
        return values
    }
    contentWidth:width
    contentHeight:layout.implicitHeight+32*scaleUnit
    clip:true
    boundsBehavior:Flickable.StopAtBounds
    Column {
        id:layout
        x:16*scaleUnit; y:8*scaleUnit
        width:form.width-32*scaleUnit
        spacing:13*scaleUnit
        Text {
            width:parent.width; wrapMode:Text.Wrap
            text:(form.initial.id?form.t("Edit ","Bearbeiten: "):form.t("Enter ","Erfassen: "))+
                (form.initial.kind==="scale"?form.t("weight","Gewicht"):form.initial.kind==="bpm"?form.t("blood pressure","Blutdruck"):form.t("pulse","Puls"))
            color:form.accent; font.bold:true; font.pixelSize:24*scaleUnit
        }
        Text {
            width:parent.width; wrapMode:Text.Wrap
            text:form.t("Use the date and time you actually took the measurement. Stored only on this phone.","Datum und Uhrzeit der tatsächlichen Messung verwenden. Speicherung nur auf diesem Gerät.")
            color:form.muted; font.pixelSize:15*scaleUnit
        }
        Repeater {
            id:inputs
            model:form.specs
            delegate:Column {
                id:field
                width:layout.width
                spacing:5*scaleUnit
                property alias inputText:input.text
                Text { width:parent.width; text:modelData.label; wrapMode:Text.Wrap; color:form.ink; font.pixelSize:15*scaleUnit }
                Rectangle {
                    width:parent.width; height:46*scaleUnit; radius:8*scaleUnit
                    border.width:input.activeFocus?2:1; border.color:input.activeFocus?form.accent:form.muted
                    color:form.panel
                    TextInput {
                        id:input
                        anchors.fill:parent; anchors.margins:10*scaleUnit
                        text:form.initialText(modelData.key)
                        color:form.ink; font.pixelSize:19*scaleUnit
                        verticalAlignment:TextInput.AlignVCenter
                        maximumLength:modelData.max
                        inputMethodHints:modelData.digits?Qt.ImhDigitsOnly:modelData.decimal?Qt.ImhFormattedNumbersOnly:Qt.ImhNoPredictiveText
                        selectByMouse:true; clip:true; enabled:!form.busy
                        Accessible.name:modelData.label
                        onActiveFocusChanged:if(activeFocus) form.contentY=Math.max(0,Math.min(field.y-8*scaleUnit,form.contentHeight-form.height))
                        Keys.onReturnPressed: { if(index<inputs.count-1) inputs.itemAt(index+1).focusField(); else focus=false }
                    }
                }
                function focusField() { input.forceActiveFocus() }
            }
        }
        Text {
            width:parent.width; visible:!!form.errorText
            text:form.errorText; textFormat:Text.PlainText
            wrapMode:Text.Wrap; color:form.ink; font.bold:true; font.pixelSize:15*scaleUnit
        }
        Rectangle {
            width:parent.width; height:48*scaleUnit; radius:10*scaleUnit
            color:form.accent; opacity:form.busy?0.5:1
            Text { anchors.centerIn:parent; text:form.busy?form.t("Saving…","Speichere…"):form.t("Save measurement","Messwert speichern"); color:form.background; font.bold:true; font.pixelSize:17*scaleUnit }
            MouseArea { anchors.fill:parent; enabled:!form.busy; onClicked:{ Qt.inputMethod.hide(); form.confirmDelete=false; form.submitted(form.collect()) } }
        }
        Rectangle {
            width:parent.width; height:44*scaleUnit; radius:10*scaleUnit; color:form.panel
            Text { anchors.centerIn:parent; text:form.t("Cancel","Abbrechen"); color:form.ink; font.pixelSize:16*scaleUnit }
            MouseArea { anchors.fill:parent; enabled:!form.busy; onClicked:{ Qt.inputMethod.hide(); form.cancelled() } }
        }
        Rectangle {
            width:parent.width; height:visible?44*scaleUnit:0; visible:!!form.initial.id
            radius:10*scaleUnit; color:form.panel
            Text { anchors.centerIn:parent; text:form.confirmDelete?form.t("Confirm deletion","Löschen bestätigen"):form.t("Delete measurement","Messwert löschen"); color:form.ink; font.pixelSize:16*scaleUnit }
            MouseArea { anchors.fill:parent; enabled:!form.busy; onClicked:{ if(form.confirmDelete){ Qt.inputMethod.hide();form.deleteRequested() } else form.confirmDelete=true } }
        }
    }
}
