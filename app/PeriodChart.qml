import QtQuick 2.12

// Daily or monthly bars/means, measured whiskers, and categorical HRV.
// No interpolation across unrecorded days; future days and unavailable data are blank.
Canvas {
    id: plot
    property var metric: ({points:[],ticks:[],xmax:6,mode:"line"})
    property color lineColor: "#51cbb1"
    property color axisColor: "#aec6ce"
    property real scaleUnit: 1
    property bool german: false
    onMetricChanged:requestPaint()
    onLineColorChanged:requestPaint()
    onAxisColorChanged:requestPaint()
    onScaleUnitChanged:requestPaint()
    onGermanChanged:requestPaint()
    onWidthChanged:requestPaint()
    onHeightChanged:requestPaint()
    function label(v) {
        if(metric.key==="walking_distance" && v>0 && v<0.1) return v.toFixed(3)
        if(Math.abs(v)>=100 || Math.round(v)===v) return String(Math.round(v))
        return v.toFixed(v<1?2:1)
    }
    onPaint: {
        var ctx=getContext("2d")
        ctx.clearRect(0,0,width,height)
        if(!metric || width<120*scaleUnit) return
        var points=metric.points||[], ranges=metric.ranges||[], ticks=metric.ticks||[]
        if(!points.length) return
        var categorical=metric.mode==="status", strip=metric.mode==="training_status", stacks=metric.mode==="status_months", bars=metric.mode==="bar" || stacks
        var monthAxis=metric.granularity==="month"
        var left=(strip?12:categorical?85:46)*scaleUnit,right=12*scaleUnit,top=13*scaleUnit
        var w=width-left-right
        var legend=metric.categories||[],legendRows=1,used=0
        function legendWidth(category) {
            var name=german?category.de:category.en
            return Math.max(38*scaleUnit,name.length*6.2*scaleUnit+19*scaleUnit)
        }
        if(stacks || strip) for(var l=0;l<legend.length;l++){
            var chunk=legendWidth(legend[l])
            if(used+chunk>w && used>0){legendRows++;used=0}
            used+=chunk
        }
        var bottom=(stacks || strip?37+14*legendRows:29)*scaleUnit
        var h=height-top-bottom
        if(w<=0 || h<=0) return
        var n=Math.max(1,(metric.xmax||0)+1), slot=w/n
        function x(v) { return left+slot*(v+0.5) }
        var lo=points[0][1],hi=lo,i
        for(i=0;i<points.length;i++){lo=Math.min(lo,points[i][1]);hi=Math.max(hi,points[i][1])}
        for(i=0;i<ranges.length;i++){lo=Math.min(lo,ranges[i][1]);hi=Math.max(hi,ranges[i][2])}
        if(strip){lo=0;hi=1}
        else if(categorical){lo=0;hi=4}
        else if(bars){lo=0;hi=stacks?31:metric.unit==="count"?Math.max(1,Math.ceil(hi)):Math.max(metric.key==="walking_distance"?0.001:0.1,hi*1.1)}
        else {
            var pad=Math.max((hi-lo)*0.12,hi*0.015,0.3)
            lo=Math.max(0,lo-pad);hi+=pad
            if(metric.unit==="%")hi=Math.min(100,hi)
        }
        if(metric.range && metric.range.length===2){lo=metric.range[0];hi=metric.range[1]}
        if(hi<=lo)hi=lo+1
        function y(v){return top+h*(hi-v)/(hi-lo)}
        ctx.font=Math.round((categorical?10:11)*scaleUnit)+"px sans-serif"
        ctx.lineWidth=Math.max(0.7,0.8*scaleUnit)
        ctx.textBaseline="middle";ctx.textAlign="right"
        var labels=strip?[]:categorical?(metric.categories||[]):bars && (metric.unit==="count" || stacks)?(hi<=1?[{value:hi},{value:lo}]:[{value:hi},{value:Math.floor(hi/2)},{value:lo}]):[{value:hi},{value:(hi+lo)/2},{value:lo}]
        for(i=0;i<labels.length;i++) {
            var v=labels[i].value,yy=y(v)
            ctx.globalAlpha=0.25;ctx.strokeStyle=axisColor
            ctx.beginPath();ctx.moveTo(left,yy);ctx.lineTo(width-right,yy);ctx.stroke()
            ctx.globalAlpha=1;ctx.fillStyle=axisColor
            ctx.fillText(categorical?(german?labels[i].de:labels[i].en):label(v),left-5*scaleUnit,yy,left-7*scaleUnit)
        }
        ctx.fillStyle=axisColor;ctx.textBaseline="top"
        for(i=0;i<ticks.length;i++){
            // Monthly labels are centered on their actual month. Reduce the
            // tick density on narrow displays without changing the data bins.
            if(monthAxis) {
                if(slot<16*scaleUnit && i%2!==0 && i!==ticks.length-1) continue
                if(slot<14*scaleUnit && i===ticks.length-2) continue
                ctx.textAlign="center"
                ctx.fillText(ticks[i][1],x(ticks[i][0]),top+h+7*scaleUnit,Math.max(8*scaleUnit,slot-1))
            } else {
                ctx.textAlign=i===0?"left":i===ticks.length-1?"right":"center"
                var tx=i===0?left:i===ticks.length-1?width-right:x(ticks[i][0])
                ctx.fillText(ticks[i][1],tx,top+h+7*scaleUnit)
            }
        }
        ctx.strokeStyle=lineColor;ctx.fillStyle=lineColor
        if(stacks || strip) {
            // Fixed category colors, not numeric status averages or thresholds.
            var colors=["#82939c","#e07982","#e5aa66","#ab96e8","#51cbb1"]
            var categoryColors={}
            for(i=0;i<legend.length;i++) {
                if(legend[i].color) colors[i]=legend[i].color
                categoryColors[legend[i].value]=colors[i]||lineColor
            }
            var bw=Math.min(22*scaleUnit,slot*0.68), data=metric.stacks||[]
            if(strip) {
                // A flat strip of categorical updates: no numeric y-axis
                // and no suggestion of ranking or interpolation.
                var tile=Math.max(1,slot*0.82), th=Math.min(28*scaleUnit,h*0.65)
                for(i=0;i<points.length;i++){
                    ctx.fillStyle=categoryColors[points[i][1]]||lineColor
                    ctx.fillRect(x(points[i][0])-tile/2,y(0.5)-th/2,tile,th)
                }
            }
            for(i=0;i<data.length;i++){
                var item=data[i],counts=item[1],sum=0
                for(var j=0;j<counts.length;j++){
                    var value=counts[j]
                    if(value>0){
                        ctx.fillStyle=colors[j]||lineColor
                        ctx.fillRect(x(item[0])-bw/2,y(sum+value),bw,y(sum)-y(sum+value))
                        sum+=value
                    }
                }
            }
            // Wrap the legend at the available phone width, below month labels.
            var categories=metric.categories||[], lx=left,ly=top+h+28*scaleUnit
            ctx.font=Math.round(10*scaleUnit)+"px sans-serif"
            ctx.textAlign="left";ctx.textBaseline="middle"
            for(i=0;i<categories.length;i++){
                var name=german?categories[i].de:categories[i].en
                // Conservative estimate prevents overlapping labels even if
                // the available font metrics differ on Lomiri.
                var tw=legendWidth(categories[i])
                if(lx+tw>width-right && lx>left){lx=left;ly+=14*scaleUnit}
                ctx.fillStyle=colors[i]||lineColor
                ctx.fillRect(lx,ly-3*scaleUnit,7*scaleUnit,7*scaleUnit)
                ctx.fillStyle=axisColor
                ctx.fillText(name,lx+11*scaleUnit,ly,Math.max(1,width-right-lx-12*scaleUnit))
                lx+=tw
            }
        } else if(bars){
            var partial={}
            for(i=0;i<(metric.partial||[]).length;i++)partial[metric.partial[i][0]]=true
            var bw=Math.min(22*scaleUnit,slot*0.66)
            for(i=0;i<points.length;i++){
                var p=points[i],hh=y(0)-y(p[1]);ctx.globalAlpha=partial[p[0]]?0.42:0.92
                ctx.fillRect(x(p[0])-bw/2,y(0)-Math.max(1*scaleUnit,hh),bw,Math.max(1*scaleUnit,hh))
            }
            ctx.globalAlpha=1
        } else if(categorical){
            // Status codes are categories, not a medical numeric scale.
            for(i=0;i<points.length;i++){
                ctx.beginPath();ctx.arc(x(points[i][0]),y(points[i][1]),Math.min(3.6*scaleUnit,slot*0.4),0,Math.PI*2);ctx.fill()
            }
        } else {
            ctx.globalAlpha=0.42;ctx.lineWidth=1.5*scaleUnit
            for(i=0;i<ranges.length;i++){
                var r=ranges[i],xx=x(r[0])
                ctx.beginPath();ctx.moveTo(xx,y(r[1]));ctx.lineTo(xx,y(r[2]));ctx.stroke()
            }
            ctx.globalAlpha=1;ctx.lineWidth=2*scaleUnit
            ctx.beginPath()
            for(i=0;i<points.length;i++){
                var p=points[i],xx=x(p[0]),yy=y(p[1])
                if(i===0 || p[0]-points[i-1][0]>1)ctx.moveTo(xx,yy);else ctx.lineTo(xx,yy)
            }
            ctx.stroke()
            for(i=0;i<points.length;i++){
                ctx.beginPath();ctx.arc(x(points[i][0]),y(points[i][1]),Math.min(2.6*scaleUnit,slot*0.4),0,Math.PI*2);ctx.fill()
            }
        }
    }
}
