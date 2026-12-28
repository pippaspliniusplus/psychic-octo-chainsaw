import QtQuick 2.12

// Render recorded categorical intervals, or durations if no timing is known.
Canvas {
    property var metric: ({segments:[],durations:{},stages:[],ticks:[]})
    property color axisColor: "#aec6ce"
    property real scaleUnit: 1
    property bool german: false
    onMetricChanged: requestPaint()
    onAxisColorChanged: requestPaint()
    onScaleUnitChanged: requestPaint()
    onGermanChanged: requestPaint()
    onWidthChanged: requestPaint()
    onHeightChanged: requestPaint()
    onPaint: {
        var ctx=getContext("2d")
        ctx.clearRect(0,0,width,height)
        if(!metric || width<120*scaleUnit) return
        var left=80*scaleUnit, right=10*scaleUnit, top=10*scaleUnit, bottom=29*scaleUnit
        var w=width-left-right, h=height-top-bottom
        if(w<=0 || h<=0) return
        var order=[1,4,2,3,0], stages=metric.stages||[], seg=metric.segments||[]
        var durations=metric.durations||{}, byStage={}, i
        for(i=0;i<stages.length;i++) byStage[stages[i].value]=stages[i]
        var total=0
        for(i=0;i<order.length;i++) total+=Math.max(0,durations[String(order[i])]||0)
        var row=h/order.length
        ctx.font=Math.round(10*scaleUnit)+"px sans-serif"
        ctx.textBaseline="middle"
        for(i=0;i<order.length;i++) {
            var id=order[i], stage=byStage[id]
            if(!stage) continue
            var y=top+i*row+row/2
            ctx.fillStyle=axisColor; ctx.textAlign="right"
            ctx.fillText(german?stage.de:stage.en,left-5*scaleUnit,y,left-7*scaleUnit)
            ctx.globalAlpha=0.25; ctx.fillRect(left,y-0.5,w,1); ctx.globalAlpha=1
            ctx.fillStyle=stage.color
            if(seg.length) {
                for(var j=0;j<seg.length;j++) {
                    var s=seg[j]
                    if(s[2]===id && s[1]>s[0]) {
                        var a=Math.max(0,Math.min(w,w*s[0]/Math.max(1,metric.xmax)))
                        var b=Math.max(0,Math.min(w,w*s[1]/Math.max(1,metric.xmax)))
                        ctx.fillRect(left+a,y-row*0.32,Math.max(0,b-a),row*0.64)
                    }
                }
            } else if(total>0 && durations[String(id)]>0) {
                ctx.fillRect(left,y-row*0.32,w*durations[String(id)]/total,row*0.64)
            }
        }
        ctx.fillStyle=axisColor; ctx.textBaseline="top"
        if(seg.length) {
            var ticks=metric.ticks||[]
            for(i=0;i<ticks.length;i++) {
                ctx.textAlign=i===0?"left":i===ticks.length-1?"right":"center"
                ctx.fillText(ticks[i][1],left+w*ticks[i][0]/Math.max(1,metric.xmax),top+h+6*scaleUnit)
            }
        } else {
            ctx.textAlign="left"
            ctx.fillText(german?"Aufgezeichnete Dauer · keine Zeitachse":"Recorded durations · no timeline",left,top+h+6*scaleUnit,w)
        }
    }
}
