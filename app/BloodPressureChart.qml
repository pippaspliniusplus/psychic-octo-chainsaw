import QtQuick 2.12

// Systolic and diastolic always share one measured mmHg axis. Discrete pairs
// for intraday measurements; equal-day monthly means for annual statistics.
Canvas {
    id: plot
    property var metric: ({points:[],ticks:[],xmax:1,mode:"day"})
    property color systolicColor: "#e68587"
    property color diastolicColor: "#63b9e8"
    property color axisColor: "#aec6ce"
    property real scaleUnit: 1
    property bool german: false
    onMetricChanged: requestPaint()
    onSystolicColorChanged: requestPaint()
    onDiastolicColorChanged: requestPaint()
    onAxisColorChanged: requestPaint()
    onScaleUnitChanged: requestPaint()
    onGermanChanged: requestPaint()
    onWidthChanged: requestPaint()
    onHeightChanged: requestPaint()
    function label(value) { return String(Math.round(value*10)/10) }
    onPaint: {
        var ctx=getContext("2d")
        ctx.clearRect(0,0,width,height)
        var points=metric.points||[], ticks=metric.ticks||[]
        if(!points.length || width<120*scaleUnit) return
        var left=46*scaleUnit,right=12*scaleUnit,top=13*scaleUnit,bottom=48*scaleUnit
        var w=width-left-right,h=height-top-bottom
        if(w<=0 || h<=0) return
        var clock=metric.mode==="clock",month=metric.mode==="month"
        var n=Math.max(1,(metric.xmax||0)+1),slot=w/n
        function x(v) { return clock?left+w*v/Math.max(1,metric.xmax):left+slot*(v+0.5) }
        var lo=points[0][2],hi=points[0][1],i
        for(i=0;i<points.length;i++){
            lo=Math.min(lo,points[i][2],points[i][1])
            hi=Math.max(hi,points[i][1],points[i][2])
        }
        var pad=Math.max(2,(hi-lo)*0.12)
        lo=Math.max(0,lo-pad);hi=hi+pad
        if(hi<=lo)hi=lo+1
        function y(v){return top+h*(hi-v)/(hi-lo)}
        ctx.font=Math.round(11*scaleUnit)+"px sans-serif"
        ctx.textBaseline="middle";ctx.textAlign="right"
        ctx.lineWidth=Math.max(0.7,0.8*scaleUnit)
        for(i=0;i<3;i++){
            var val=hi-(hi-lo)*i/2,yy=y(val)
            ctx.globalAlpha=0.25;ctx.strokeStyle=axisColor
            ctx.beginPath();ctx.moveTo(left,yy);ctx.lineTo(width-right,yy);ctx.stroke()
            ctx.globalAlpha=1;ctx.fillStyle=axisColor
            ctx.fillText(label(val),left-5*scaleUnit,yy,left-7*scaleUnit)
        }
        ctx.fillStyle=axisColor;ctx.textBaseline="top"
        for(i=0;i<ticks.length;i++){
            if(month){
                if(slot<16*scaleUnit && i%2!==0 && i!==ticks.length-1)continue
                ctx.textAlign="center";ctx.fillText(ticks[i][1],x(ticks[i][0]),top+h+7*scaleUnit,Math.max(8*scaleUnit,slot-1))
            } else {
                ctx.textAlign=i===0?"left":i===ticks.length-1?"right":"center"
                var tx=i===0?left:i===ticks.length-1?width-right:x(ticks[i][0])
                ctx.fillText(ticks[i][1],tx,top+h+7*scaleUnit)
            }
        }
        var colors=[systolicColor,diastolicColor]
        for(var s=0;s<2;s++){
            ctx.strokeStyle=colors[s];ctx.fillStyle=colors[s];ctx.lineWidth=1.6*scaleUnit
            if(!clock){
                ctx.beginPath()
                for(i=0;i<points.length;i++){
                    var px=x(points[i][0]),py=y(points[i][s+1])
                    if(i===0 || points[i][0]-points[i-1][0]>1)ctx.moveTo(px,py)
                    else ctx.lineTo(px,py)
                }
                ctx.stroke()
            }
            var radius=points.length>180?1.1*scaleUnit:2.5*scaleUnit
            for(i=0;i<points.length;i++){
                var px2=x(points[i][0]),py2=y(points[i][s+1])
                if(s===0){ctx.beginPath();ctx.arc(px2,py2,radius,0,Math.PI*2);ctx.fill()}
                else ctx.fillRect(px2-radius,py2-radius,2*radius,2*radius)
            }
        }
        var legendY=height-13*scaleUnit
        ctx.fillStyle=systolicColor;ctx.beginPath();ctx.arc(left+4*scaleUnit,legendY,3*scaleUnit,0,Math.PI*2);ctx.fill()
        ctx.fillStyle=axisColor;ctx.textAlign="left";ctx.textBaseline="middle"
        ctx.fillText(german?"Systolisch":"Systolic",left+12*scaleUnit,legendY)
        var other=left+w/2
        ctx.fillStyle=diastolicColor;ctx.fillRect(other,legendY-3*scaleUnit,6*scaleUnit,6*scaleUnit)
        ctx.fillStyle=axisColor;ctx.fillText(german?"Diastolisch":"Diastolic",other+11*scaleUnit,legendY)
    }
}
