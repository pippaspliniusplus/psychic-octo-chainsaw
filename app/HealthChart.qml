import QtQuick 2.12

// A local plot of actual FIT measurement samples. No reference ranges or diagnosis.
Canvas {
    id: plot
    property var metric: ({points:[],xmax:0,xunit:"seconds"})
    property color lineColor: "#51cbb1"
    property color axisColor: "#aec6ce"
    property real scaleUnit: 1
    property string beatLabel: "beat"
    property string secondsLabel: "s"
    onMetricChanged: requestPaint()
    onLineColorChanged: requestPaint()
    onAxisColorChanged: requestPaint()
    onWidthChanged: requestPaint()
    onHeightChanged: requestPaint()
    onScaleUnitChanged: requestPaint()
    onBeatLabelChanged: requestPaint()
    onSecondsLabelChanged: requestPaint()
    function label(v) {
        if(metric.key==="walking_distance" && v>0 && v<0.1) return v.toFixed(3)
        return Math.abs(v)>=100 || Math.round(v)===v ? String(Math.round(v)) : v.toFixed(1)
    }
    onPaint: {
        var ctx=getContext("2d")
        ctx.clearRect(0,0,width,height)
        var points=metric.points||[]
        if(!points.length || width<95*scaleUnit) return
        var left=46*scaleUnit, right=12*scaleUnit, top=13*scaleUnit, bottom=27*scaleUnit
        var pw=width-left-right, ph=height-top-bottom
        if(pw<=0 || ph<=0) return
        var lo=points[0][1], hi=lo, i
        for(i=1;i<points.length;i++) {
            lo=Math.min(lo,points[i][1]); hi=Math.max(hi,points[i][1])
        }
        var span=hi-lo, padding=Math.max(span*0.12,hi*0.015,0.5)
        lo=Math.max(0,lo-padding); hi+=padding
        if(metric.unit==="%" || metric.unit==="0–100") hi=Math.min(100,hi)
        if(metric.range && metric.range.length===2) { lo=metric.range[0]; hi=metric.range[1] }
        if(hi<=lo) hi=lo+1
        var minx=metric.xunit==="beat"?1:0
        var maxx=Math.max(minx+1,metric.xmax||0,points[points.length-1][0])
        function x(v) { return left+pw*(v-minx)/(maxx-minx) }
        function y(v) { return top+ph*(hi-v)/(hi-lo) }
        ctx.font=Math.round(11*scaleUnit)+"px sans-serif"
        ctx.lineWidth=Math.max(0.7,0.8*scaleUnit)
        ctx.textAlign="right"; ctx.textBaseline="middle"
        ctx.fillStyle=axisColor
        for(i=0;i<3;i++) {
            var v=hi-(hi-lo)*i/2, yy=y(v)
            ctx.globalAlpha=0.30; ctx.strokeStyle=axisColor
            ctx.beginPath(); ctx.moveTo(left,yy); ctx.lineTo(width-right,yy); ctx.stroke()
            ctx.globalAlpha=1; ctx.fillText(label(v),left-5*scaleUnit,yy)
        }
        ctx.textBaseline="top"
        if(metric.ticks && metric.ticks.length) {
            for(i=0;i<metric.ticks.length;i++) {
                ctx.textAlign=i===0?"left":i===metric.ticks.length-1?"right":"center"
                ctx.fillText(metric.ticks[i][1],x(metric.ticks[i][0]),top+ph+7*scaleUnit)
            }
        } else {
            ctx.textAlign="left"
            ctx.fillText(String(minx),left,top+ph+7*scaleUnit)
            ctx.textAlign="right"
            ctx.fillText(label(maxx)+" "+(metric.xunit==="beat"?beatLabel:secondsLabel),width-right,top+ph+7*scaleUnit)
        }
        ctx.strokeStyle=lineColor; ctx.fillStyle=lineColor; ctx.lineWidth=2*scaleUnit
        var gap=metric.gap || (metric.xunit==="beat"?1:15)
        ctx.beginPath()
        for(i=0;i<points.length;i++) {
            var point=points[i], xx=x(point[0]), py=y(point[1])
            if(i===0 || point[0]-points[i-1][0]>gap) ctx.moveTo(xx,py)
            else ctx.lineTo(xx,py)
        }
        if(!metric.discrete) ctx.stroke()
        // Each point remains visible, including a single or sparsely sampled reading.
        var radius=points.length>180?1.1*scaleUnit:2.1*scaleUnit
        for(i=0;i<points.length;i++) {
            ctx.beginPath();ctx.arc(x(points[i][0]),y(points[i][1]),radius,0,Math.PI*2);ctx.fill()
        }
    }
}
