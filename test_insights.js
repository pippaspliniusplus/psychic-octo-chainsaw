// SPDX-License-Identifier: GPL-3.0-or-later
// Exercise actual QML JavaScript navigation and canvas drawing, without Qt runtime.
const assert=require("assert"),fs=require("fs");
const raw=fs.readFileSync("app/Main.qml","utf8");
const logic=raw.slice(raw.indexOf("    function t("),raw.indexOf("    Timer {"));
const data={
    mode:"week",start:"2026-03-23",end:"2026-03-29",previous:"2026-03-16",next:"2026-03-30",day_count:7,
    activity:{count:2,active_days:1,metres:{total:2000,known:1,count:2},seconds:{total:3600,known:2,count:2},up:{total:50,known:2,count:2},
        charts:[{key:"distance",en:"Distance per day",de:"Distanz pro Tag",unit:"km",color:"#63b9e8",mode:"bar",points:[[0,2],[1,0]],
            xmax:6,ticks:[[0,"23.03."],[6,"29.03."]],partial:[[0,1,2]],measured:{total:2,known:1,count:2}}],
        sports:[{en:"Walking",de:"Gehen",count:2,seconds:3600,timed:2}]},
    health:{days:2,charts:[
        {key:"stress",en:"Stress",de:"Stress",unit:"0–100",color:"#e5aa66",mode:"line",points:[[0,0],[2,50]],
            ranges:[[0,0,20],[2,30,70]],range:[0,100],xmax:6,ticks:[[0,"23.03."],[6,"29.03."]],measured:{days:2,mean:25,minimum:0,maximum:50}},
        {key:"hrv_status",en:"HRV status",de:"HFV-Status",unit:"",color:"#ab96e8",mode:"status",points:[[0,0],[2,4]],categories:[
            {value:0,en:"No status",de:"Kein Status"},{value:1,en:"Poor",de:"Schlecht"},{value:2,en:"Low",de:"Niedrig"},
            {value:3,en:"Unbalanced",de:"Unausgeglichen"},{value:4,en:"Balanced",de:"Ausgeglichen"}],measured:{days:2,counts:[1,0,0,0,1]},
            xmax:6,ticks:[[0,"23.03."],[6,"29.03."]]}
    ]}
};
const calls=[];
const today="2026-03-29";
const state={page:5,calendarDay:"2026-03-27",currentDay:today,fromCalendar:false,selected:null,stats:{},dayStats:{},dayRequest:0,dayPending:false,
    healthDay:"",healthMode:"daily",periodMode:"week",periodAnchor:today,periodOrigin:0,periodRequest:0,periodData:{},
    de:false,imperial:false,dark:true,errorText:"",
    dataSet:{rows:[],snapshots:[],calendar_days:{},wellness_days:[],week:[0,0,0],issues:[],notes:[]},
    info:{},diagnosticExpanded:{},diagnosticRequesting:false,diagnosticFeedback:{},archiveSearch:"",archiveSelected:null,archiveResult:{},archiveRaw:false,archiveRequest:0,gpxBleRequesting:false,pdfRequesting:false,pdfFeedback:{},live:{},bluetooth:{},filterName:"",sportFilters:[""],tabs:["Home","Activities","Devices","Settings","Health","Calendar"],
    feed:{positionViewAtBeginning(){}},Qt:{formatDate(){return today},formatDateTime(){return today}},
    py:{call(name,args,cb){calls.push([name,args,cb])}}};
const app=new Function("state","with(state){"+logic+"\nreturn {buildRows,filterSearchRows,searchText,setSearchQuery,reconcileDeviceRows,syncDeviceRows,syncHealthRows,act,go,loadPeriod,periodMetric,periodCaption,saveManual,deleteManual,cancelManual};}")(state);
app.act(app.buildRows().find(x=>x.action==="statistics"));
assert.strictEqual(state.page,6);assert.strictEqual(state.periodOrigin,5);
assert.deepStrictEqual(calls[0].slice(0,2),["mobile.period_stats",["week","2026-03-27"]]);
calls[0][2](data);
const rows=app.buildRows();
assert(rows.some(x=>x.kind==="period_control"));
assert.strictEqual(rows.filter(x=>x.kind==="period_chart").length,3);
assert(rows.find(x=>x.value && x.value.key==="distance").body.includes("1/2 activities with value"));
assert(rows.find(x=>x.value && x.value.key==="hrv_status").body.includes("Balanced: 1"));
state.imperial=true;
assert.strictEqual(app.periodMetric(data.activity.charts[0]).unit,"mi");
assert(Math.abs(app.periodMetric(data.activity.charts[0]).points[0][1]-1.242742)<1e-8);
assert.strictEqual(data.activity.charts[0].points[0][1],2);
app.loadPeriod("month","2026-03-27");
app.loadPeriod("month","2026-02-01");
calls[1][2](data); // stale reply
assert(state.periodData.loading);
calls[2][2](Object.assign({},data,{mode:"month",start:"2026-02-01",end:"2026-02-28"}));
assert.strictEqual(state.periodData.start,"2026-02-01");
app.act(app.buildRows()[0]);assert.strictEqual(state.page,5);assert.strictEqual(state.calendarDay,"2026-03-27");
console.log("Statistics routing, stale response protection, units and return navigation passed");

const chart=fs.readFileSync("app/PeriodChart.qml","utf8");
const paint=chart.slice(chart.indexOf("onPaint: {")+10,chart.lastIndexOf("    }\n}"));
const label=v=>String(v);
const operations=[];
const ctx=new Proxy({},{
    get(o,k){if(k in o)return o[k];return (...args)=>{
        for(const a of args)if(typeof a==="number")assert(Number.isFinite(a),k+": nonfinite");
        if(k==="fillRect")assert(args[2]>=0 && args[3]>=0,"negative bar dimensions");
        operations.push([k,args]);
    }},
    set(o,k,v){o[k]=v;return true}
});
function draw(m,width=280,height=170){
    operations.length=0;
    new Function("metric","width","height","scaleUnit","getContext","label","lineColor","axisColor","german",paint)
        (m,width,height,1,()=>ctx,label,"#aaa","#888",false);
    return operations.slice();
}
assert(draw(data.activity.charts[0]).some(x=>x[0]==="fillRect"));
const line=draw(data.health.charts[0]);
assert(line.some(x=>x[0]==="arc"));
// Every lineTo in this missing-day example is axis or vertical whisker, never a diagonal connection.
let cursor=null;
for(const [name,args] of line){
    if(name==="moveTo")cursor=args;
    if(name==="lineTo" && cursor){assert(cursor[0]===args[0] || cursor[1]===args[1],"line across unrecorded day");cursor=args}
}
assert(draw(data.health.charts[1]).filter(x=>x[0]==="arc").length===2);
assert(draw({mode:"bar",points:Array.from({length:31},(_,i)=>[i,i%3]),xmax:30,ticks:[[0,"01.01."],[30,"31.01."]],unit:"count"}).filter(x=>x[0]==="fillRect").length===31);
assert(draw({mode:"line",points:[],xmax:6}).every(x=>x[0]==="clearRect"));
console.log("Period bar, line/range, categorical, monthly and empty Canvas drawing checks passed");

// The full-year view uses exactly 12 month bins with missing months unfilled.
const months=Array.from({length:12},(_,i)=>[i,String(i+1).padStart(2,"0")]);
const annual=Object.assign({},data,{
    mode:"year",start:"2026-01-01",end:"2026-12-31",previous:"2025-01-01",next:"2027-01-01",day_count:365,
    health:{days:3,charts:[Object.assign({},data.health.charts[0],{granularity:"month",points:[[0,0],[2,50]],ranges:[[0,0,20],[2,30,70]],ticks:months,xmax:11}),
        Object.assign({},data.health.charts[1],{mode:"status_months",granularity:"month",unit:"days",points:[[0,2],[2,1]],
            stacks:[[0,[1,0,0,0,1]],[2,[0,0,0,1,0]]],measured:{days:3,counts:[1,0,0,1,1]},ticks:months,xmax:11})]}
});
assert(fs.readFileSync("app/PeriodControl.qml","utf8").includes('key:"year"'));
app.loadPeriod("year","2026-03-29");
assert.deepStrictEqual(calls[calls.length-1].slice(0,2),["mobile.period_stats",["year","2026-03-29"]]);
calls[calls.length-1][2](annual);
assert.strictEqual(app.periodCaption(),"2026");
assert(app.buildRows().some(x=>x.body && x.body.includes("Annual averages weight each recorded day equally")));
assert(app.buildRows().find(x=>x.value && x.value.mode==="status_months").body.includes("Balanced: 1"));
const monthlyLine=draw(annual.health.charts[0],280,170);
assert(monthlyLine.filter(x=>x[0]==="arc").length===2);
const statusStack=draw(annual.health.charts[1],280,230);
assert(statusStack.filter(x=>x[0]==="fillRect").length===8); // three category segments + five legend swatches
assert(statusStack.some(x=>x[0]==="fillText" && x[1][0]==="Balanced"));
draw(annual.health.charts[1],170,230);
app.loadPeriod("year",annual.previous);
assert.deepStrictEqual(calls[calls.length-1].slice(0,2),["mobile.period_stats",["year","2025-01-01"]]);
console.log("Annual navigation, 12-month trends, gaps and HRV status stacks passed");

// Activity tracking is rendered as totals rather than sampled means.
const countMetric={key:"steps",en:"Steps · daily total",de:"Schritte · Tagessumme",unit:"steps",color:"#51cbb1",
    mode:"bar",health_total:true,points:[[0,100],[2,0]],xmax:6,measured:{days:2,total:100,mean:50,partial_days:1},partial:[[0,0,1]]};
const creditMetric={key:"intensity_minutes",en:"Intensity minutes · daily total",de:"Intensitätsminuten · Tagessumme",unit:"min",
    color:"#ab96e8",mode:"bar",health_total:true,points:[[0,8]],xmax:6,measured:{days:1,total:8,mean:8,moderate:2,vigorous:3}};
state.periodData=Object.assign({},data,{health:{days:2,charts:[countMetric,creditMetric]}});
let tracking=app.buildRows();
assert(tracking.find(x=>x.value && x.value.key==="steps").body.includes("Recorded total 100 steps"));
assert(tracking.find(x=>x.value && x.value.key==="steps").body.includes("2/7 recorded days"));
assert(tracking.find(x=>x.value && x.value.key==="steps").body.includes("Daily mean 50 steps"));
assert(tracking.find(x=>x.value && x.value.key==="intensity_minutes").body.includes("Vigorous 3 min × 2"));
assert(tracking.some(x=>x.heading==="Total calories burned" && x.body.includes("No supported readings")));
assert(draw(countMetric).filter(x=>x[0]==="fillRect").length===2);
state.periodData=Object.assign({},annual,{health:{days:3,charts:[Object.assign({},countMetric,{granularity:"month",points:[[0,100],[2,800]],
    measured:{days:3,total:900,mean:300,partial_days:1},ticks:months,xmax:11,partial:[[0,1,31],[2,1,31]]})]}});
assert(app.buildRows().find(x=>x.value && x.value.key==="steps").body.includes("Recorded total 900 steps"));
state.page=4;state.healthMode="daily";state.healthDay="2026-03-29";state.dayStats={totals:[
    {key:"steps",en:"Steps",de:"Schritte",unit:"steps",counter:true,partial:false,measured:{recorded:0},points:[[10,0]]},
    {key:"intensity_minutes",en:"Intensity minutes",de:"Intensitätsminuten",unit:"min",counter:true,partial:false,
     measured:{recorded:8},moderate:2,vigorous:3,points:[[10,8]]}
]};
tracking=app.buildRows();
assert(tracking.find(x=>x.value && x.value.key==="steps").body.includes("Recorded total 0 steps"));
assert(tracking.find(x=>x.value && x.value.key==="intensity_minutes").body.includes("Vigorous 3 min × 2"));
assert(tracking.some(x=>x.heading==="Total calories burned" && x.body.includes("Not recorded")));
state.de=true;
assert(app.buildRows().find(x=>x.value && x.value.key==="steps").body.includes("Erfasste Summe 0 Schritte"));
console.log("Daily, period and annual tracking charts, zero/missing data and localized totals passed");

// Walking distance and floor estimates use the same graph pipeline, but
// label the estimate honestly and respect imperial display units.
const walking={key:"walking_distance",en:"Distance walked · daily total",de:"Gehstrecke · Tagessumme",
    unit:"km",color:"#63b9e8",health_total:true,mode:"bar",points:[[0,2.25],[2,0]],xmax:6,
    measured:{days:2,total:2.25,mean:1.125,partial_days:0}};
const floors={key:"floors_climbed",en:"Floors climbed (est.) · daily total",de:"Etagen (geschätzt) · Tagessumme",
    unit:"floors",color:"#9ac6a0",health_total:true,estimated:true,mode:"bar",points:[[0,3],[2,0]],xmax:6,
    measured:{days:2,total:3,mean:1.5,ascent_m:11.5,partial_days:0}};
state.de=false;state.imperial=false;state.page=6;
state.periodData=Object.assign({},data,{health:{days:2,charts:[walking,floors]}});
let movementRows=app.buildRows();
assert(movementRows.find(x=>x.value && x.value.key==="walking_distance").body.includes("Recorded total 2.25 km"));
assert(movementRows.find(x=>x.value && x.value.key==="walking_distance").body.includes("Walking only"));
assert(movementRows.find(x=>x.value && x.value.key==="floors_climbed").body.includes("Estimated total 3 floors"));
assert(movementRows.find(x=>x.value && x.value.key==="floors_climbed").body.includes("not watch floor count"));
assert(movementRows.find(x=>x.value && x.value.key==="floors_climbed").body.includes("Recorded ascent 11.500 m"));
assert(draw(walking).filter(x=>x[0]==="fillRect").length===2);
assert(draw(floors).filter(x=>x[0]==="fillRect").length===2);
state.imperial=true;
movementRows=app.buildRows();
assert(movementRows.find(x=>x.value && x.value.key==="walking_distance").body.includes("Recorded total 1.40 mi"));
assert(Math.abs(movementRows.find(x=>x.value && x.value.key==="walking_distance").value.points[0][1]-2.25*.621371)<1e-10);
assert.strictEqual(walking.points[0][1],2.25);
assert(movementRows.find(x=>x.value && x.value.key==="floors_climbed").body.includes("Estimated total 3 floors"));
state.periodData=Object.assign({},annual,{health:{days:3,charts:[Object.assign({},floors,{granularity:"month",
    points:[[0,3],[2,6]],measured:{days:3,total:9,mean:3,ascent_m:30},ticks:months,xmax:11,
    partial:[[0,2,31],[2,1,31]]})]}});
assert(app.buildRows().find(x=>x.value && x.value.key==="floors_climbed").body.includes("Estimated total 9 floors"));
state.page=4;state.healthMode="daily";state.healthDay="2026-03-29";state.dayStats={totals:[
    Object.assign({},walking,{en:"Distance walked",de:"Gehstrecke",counter:true,range:[0,2.5],measured:{recorded:2.25}}),
    Object.assign({},floors,{en:"Floors climbed (est.)",de:"Etagen (geschätzt)",counter:true,measured:{recorded:3,ascent_m:11.5}})
]};
movementRows=app.buildRows();
const dWalk=movementRows.find(x=>x.value && x.value.key==="walking_distance");
assert.strictEqual(dWalk.value.unit,"mi");
assert(Math.abs(dWalk.value.range[1]-2.5*.621371)<1e-10);
assert(dWalk.body.includes("Recorded total 1.40 mi"));
assert(movementRows.find(x=>x.value && x.value.key==="floors_climbed").body.includes("Estimated total 3 floors"));
state.de=true;state.imperial=false;
assert(app.buildRows().find(x=>x.value && x.value.key==="floors_climbed").body.includes("Geschätzte Summe 3 Etagen"));
assert(app.buildRows().find(x=>x.value && x.value.key==="walking_distance").body.includes("Erfasste Summe 2.25 km"));
state.dayStats={totals:[]};
assert(app.buildRows().some(x=>x.heading==="Gehstrecke" && x.body.includes("Nicht in unterstützten Dateien")));
assert(app.buildRows().some(x=>x.heading==="Etagen (geschätzt)" && x.body.includes("Nicht in unterstützten Dateien")));
console.log("Movement charts, floor estimate labels, unit conversion, annual totals and unavailable readings passed");

// The calorie section is a distinct, consistent breakdown with three graphs.
// A matched subset is explicitly different from independently collected totals.
const totalKcal={key:"calories",en:"Total calories burned · daily total",de:"Verbrannte Kalorien gesamt · Tagessumme",
    unit:"kcal",color:"#e5aa66",health_total:true,mode:"bar",points:[[0,1800],[2,800]],xmax:6,
    measured:{days:2,total:2600,mean:1300,direct_days:2,derived_days:0,snapshot_days:0}};
const activeKcal={key:"active_calories",en:"Active calories · daily total",de:"Aktive Kalorien · Tagessumme",
    unit:"kcal",color:"#ed9d77",health_total:true,mode:"bar",points:[[0,400],[2,100]],xmax:6,
    measured:{days:2,total:500,mean:250,direct_days:2,derived_days:0,snapshot_days:0}};
const restingKcal={key:"resting_calories",en:"Resting calories · daily total",de:"Ruhekalorien · Tagessumme",
    unit:"kcal",color:"#72bce8",health_total:true,mode:"bar",points:[[0,1400]],xmax:6,
    measured:{days:1,total:1400,mean:1400,derived_days:1,direct_days:0,snapshot_days:0,matched_days:1,
        paired_total:1800,paired_active:400,paired_resting:1400},partial:[[0,0,1]]};
state.de=false;state.imperial=false;state.page=6;
state.periodData=Object.assign({},data,{health:{days:2,charts:[totalKcal,activeKcal,restingKcal]}});
let calorieRows=app.buildRows();
let kcalKeys=calorieRows.filter(x=>x.kind==="period_chart"&&x.value.unit==="kcal").map(x=>x.value.key);
assert.deepStrictEqual(kcalKeys,["calories","active_calories","resting_calories"]);
assert(calorieRows.some(x=>x.kind==="section"&&x.heading==="CALORIES BURNED"));
let kcal=calorieRows.find(x=>x.value&&x.value.key==="resting_calories");
assert(kcal.body.includes("Calculated total 1400 kcal"));
assert(kcal.body.includes("Recorded: 0 days · Calculated: 1 day"));
assert(kcal.body.includes("Matched total − active (1 day): 1800 − 400 = 1400 kcal"));
assert(kcal.body.includes("Lighter bars: partial totals"));
assert(draw(restingKcal).filter(x=>x[0]==="fillRect").length===1);
state.periodData=Object.assign({},annual,{health:{days:3,charts:[Object.assign({},restingKcal,{granularity:"month",
    points:[[0,1400],[2,2300]],measured:{days:3,total:3700,mean:3700/3,direct_days:2,derived_days:1,matched_days:1,
        paired_total:1800,paired_active:400,paired_resting:1400},ticks:months,xmax:11,partial:[[0,1,31],[2,2,31]]})]}});
kcal=app.buildRows().find(x=>x.value&&x.value.key==="resting_calories");
assert(kcal.body.includes("Recorded + calculated total 3700 kcal"));
assert(kcal.body.includes("Recorded: 2 days · Calculated: 1 day"));
assert(kcal.body.includes("1800 − 400 = 1400 kcal"));
state.page=4;state.healthMode="daily";state.healthDay="2026-03-29";state.dayStats={totals:[
    Object.assign({},totalKcal,{counter:true,measured:{recorded:1800}}),
    Object.assign({},activeKcal,{counter:true,measured:{recorded:400}}),
    Object.assign({},restingKcal,{counter:true,derived:true,partial:true,calorie_source:"monitor",
        measured:{recorded:1400,paired_total:1800,paired_active:400,paired_resting:1400}})
]};
calorieRows=app.buildRows();
assert.deepStrictEqual(calorieRows.filter(x=>x.kind==="chart"&&x.value.unit==="kcal").map(x=>x.value.key),
    ["calories","active_calories","resting_calories"]);
kcal=calorieRows.find(x=>x.value&&x.value.key==="resting_calories");
assert(kcal.body.includes("Calculated subtotal 1400 kcal"));
assert(kcal.body.includes("1800 − 400 = 1400 kcal"));
assert(kcal.body.includes("Only compatible recordings"));
state.dayStats={totals:[Object.assign({},restingKcal,{counter:true,derived:false,partial:false,
    calorie_source:"snapshot",measured:{recorded:0}})]};
kcal=app.buildRows().find(x=>x.value&&x.value.key==="resting_calories");
assert(kcal.body.includes("Recorded total 0 kcal"));
assert(kcal.body.includes("Local TrueUp snapshot"));
assert(app.buildRows().some(x=>x.heading==="Active calories"&&x.body.includes("Not recorded")));
state.de=true;
assert(app.buildRows().find(x=>x.value&&x.value.key==="resting_calories").body.includes("Erfasste Summe 0 kcal"));
state.dayStats={totals:[]};
assert(app.buildRows().some(x=>x.heading==="Ruhekalorien"&&x.body.includes("passende Gesamt- und Aktivkalorien")));
console.log("Calorie grouping, compatible subtotals, recorded/calculated labels, annual coverage and missing/resting zero passed");

// Fitness estimates are sparse, dated by actual measurement, and not cumulative.
const vo2={key:"vo2_max",en:"VO₂ max",de:"VO₂max",unit:"mL/kg/min",color:"#51cbb1",
    fitness_trend:true,mode:"line",points:[[0,42],[2,44]],xmax:6,measured:{days:2,latest:44,latest_day:"2026-03-25",change:2}};
const age={key:"fitness_age",en:"Fitness age",de:"Fitnessalter",unit:"years",color:"#ab96e8",
    fitness_trend:true,mode:"line",points:[[0,37],[2,35]],xmax:6,measured:{days:2,latest:35,latest_day:"2026-03-25",change:-2}};
state.de=false;state.page=6;
state.periodData=Object.assign({},data,{health:{days:2,charts:[vo2,age]}});
let fitnessRows=app.buildRows(),fitnessCharts=fitnessRows.filter(x=>x.kind==="period_chart"&&x.value.fitness_trend);
assert.deepStrictEqual(fitnessCharts.map(x=>x.value.key),["vo2_max","fitness_age"]);
assert(fitnessCharts[0].body.includes("Latest recorded 44 mL/kg/min · 2026-03-25"));
assert(fitnessCharts[1].body.includes("Change -2 years"));
assert(draw(vo2).filter(x=>x[0]==="arc").length===2);
state.periodData=Object.assign({},annual,{health:{days:2,charts:[Object.assign({},vo2,{points:[[0,42],[2,44]],xmax:11,
    ticks:months,granularity:"month"})]}});
assert(app.buildRows().find(x=>x.value&&x.value.key==="vo2_max").body.includes("2/365 recorded days"));
state.page=4;state.healthMode="daily";state.healthDay="2026-03-29";
state.dayStats={fitness:[Object.assign({},vo2,{points:[[25,44]],xmax:29}),
                       Object.assign({},age,{points:[],xmax:29})]};
fitnessRows=app.buildRows();
assert(fitnessRows.find(x=>x.value&&x.value.key==="vo2_max").body.includes("Earlier reading"));
assert(fitnessRows.find(x=>x.value&&x.value.key==="vo2_max").body.includes("Last 30 days"));
assert.strictEqual(fitnessRows.find(x=>x.value&&x.value.key==="fitness_age").kind,"");
assert(fitnessRows.find(x=>x.value&&x.value.key==="fitness_age").body.includes("No updates in the last 30 days"));
state.de=true;
assert(app.buildRows().find(x=>x.value&&x.value.key==="fitness_age").body.includes("35 Jahre · 25.03.2026"));
state.dayStats={fitness:[]};
assert(app.buildRows().some(x=>x.heading==="Fitnessalter"&&x.body.includes("Kein unterstützter Messwert")));
console.log("Fitness sections, dated values, sparse trend points, annual coverage and unavailable metrics passed");

// Both monitoring metrics are explicitly displayed, never duplicated or
// fabricated when missing. Count and raw sample range differ from daily means.
const respiratory={key:"respiration",en:"Respiration rate · daily mean",de:"Atemfrequenz · Tagesmittel",unit:"breaths/min",
    color:"#67cdbd",mode:"line",points:[[0,13],[2,17]],ranges:[[0,12,14],[2,16,18]],xmax:6,
    measured:{days:2,mean:15,minimum:13,maximum:17,sample_count:8,sample_minimum:12,sample_maximum:18}};
const oxygen={key:"spo2",en:"Blood oxygen saturation (SpO₂) · daily mean",de:"Sauerstoffsättigung (SpO₂) · Tagesmittel",unit:"%",
    color:"#63b9e8",mode:"line",points:[[0,96],[2,99]],ranges:[[0,94,98],[2,98,100]],xmax:6,
    measured:{days:2,mean:97.5,minimum:96,maximum:99,sample_count:6,sample_minimum:94,sample_maximum:100}};
state.de=false;state.page=6;state.periodData=Object.assign({},data,{health:{days:2,charts:[respiratory,oxygen]}});
let breathingRows=app.buildRows(), breathingCharts=breathingRows.filter(x=>x.kind==="period_chart"&&["respiration","spo2"].includes(x.value.key));
assert(breathingRows.some(x=>x.kind==="section"&&x.heading==="RESPIRATION & BLOOD OXYGEN"));
assert.deepStrictEqual(breathingCharts.map(x=>x.value.key),["respiration","spo2"]);
assert(breathingCharts[0].body.includes("2/7 recorded days · Mean 15 breaths/min"));
assert(breathingCharts[1].body.includes("Range of daily means 96–99 %"));
assert(breathingCharts[1].body.includes("6 samples · Sample range 94–100 %"));
assert(draw(oxygen).filter(x=>x[0]==="arc").length===2);
state.periodData=Object.assign({},data,{mode:"month",day_count:31,health:{days:2,charts:[respiratory]}});
breathingRows=app.buildRows();
assert(breathingRows.find(x=>x.value&&x.value.key==="respiration").body.includes("2/31 recorded days"));
assert(breathingRows.some(x=>x.heading==="Blood oxygen saturation (SpO₂)"&&x.body.includes("No supported readings")));
state.periodData=Object.assign({},annual,{health:{days:2,charts:[
    Object.assign({},oxygen,{granularity:"month",xmax:11,ticks:months,points:[[0,96],[2,99]]})]}});
breathingRows=app.buildRows();
assert(breathingRows.find(x=>x.value&&x.value.key==="spo2").body.includes("2/365 recorded days"));
assert(draw(state.periodData.health.charts[0]).filter(x=>x[0]==="arc").length===2);
state.page=4;state.healthMode="daily";state.healthDay="2026-03-29";
const dailyRespiration=Object.assign({},respiratory,{en:"Respiration rate",xmax:86400,xunit:"clock",gap:300,
    points:[[28800,12],[28860,14],[36000,15]],measured:{sample_average:13.7,minimum:12,maximum:15,latest:15,
    sample_count:3,latest_stamp:1774774800}});
const dailyOxygen=Object.assign({},oxygen,{en:"Blood oxygen saturation (SpO₂)",xmax:86400,xunit:"clock",gap:900,
    points:[[28800,98]],measured:{sample_average:98,minimum:98,maximum:98,latest:98,sample_count:1,latest_stamp:1774771200}});
state.dayStats={metrics:[dailyRespiration,dailyOxygen]};
breathingRows=app.buildRows();
breathingCharts=breathingRows.filter(x=>x.kind==="chart"&&["respiration","spo2"].includes(x.value.key));
assert.deepStrictEqual(breathingCharts.map(x=>x.value.key),["respiration","spo2"]);
assert(breathingCharts[0].body.includes("Sample mean 13.7 breaths/min · Range 12–15 breaths/min"));
assert(breathingCharts[0].body.includes("Latest 15 breaths/min"));
assert(breathingCharts[0].body.includes("3 samples"));
const healthCanvas=fs.readFileSync("app/HealthChart.qml","utf8");
const healthPaint=healthCanvas.slice(healthCanvas.indexOf("onPaint: {")+10,healthCanvas.lastIndexOf("    }\n}"));
function drawHealth(m){
    operations.length=0;
    new Function("metric","width","height","scaleUnit","getContext","label","lineColor","axisColor","beatLabel","secondsLabel",healthPaint)
        (m,280,170,1,()=>ctx,label,"#aaa","#888","beat","s");
    return operations.slice();
}
assert(drawHealth(dailyRespiration).filter(x=>x[0]==="arc").length===3);
assert(drawHealth(dailyOxygen).filter(x=>x[0]==="arc").length===1);
let diagonal=0;cursor=null;
for(const [name,args] of drawHealth(dailyRespiration)){
    if(name==="moveTo")cursor=args;
    if(name==="lineTo"&&cursor){if(cursor[0]!==args[0]&&cursor[1]!==args[1])diagonal++;cursor=args;}
}
assert.strictEqual(diagonal,1); // only adjacent readings, not the long gap
state.de=true;
assert(app.buildRows().find(x=>x.value&&x.value.key==="respiration").body.includes("Atemzüge/min"));
assert(app.buildRows().some(x=>x.heading==="ATMUNG & BLUTSAUERSTOFF"));
state.dayStats={metrics:[]};
assert(app.buildRows().some(x=>x.heading==="Sauerstoffsättigung (SpO₂)"&&x.body.includes("Pulsoximeter-Aufzeichnung")));
assert(app.buildRows().some(x=>x.heading==="Atemfrequenz"&&x.body.includes("nicht in unterstützten Dateien")));
console.log("Respiration and SpO2 daily/weekly/monthly/yearly sections, actual sample range, missing data and Canvas gaps passed");

// Training estimates are latest observations, not accumulated scores; status
// is a colored categorical strip (and annual distribution of recorded days).
const trainCats=[
    {value:2,en:"Unproductive*",de:"Unproduktiv*",color:"#be94df"},
    {value:5,en:"Recovery",de:"Erholung",color:"#51cbb1"},
    {value:7,en:"Productive",de:"Produktiv",color:"#99ce85"}
];
const trainStatus={key:"training_status",en:"Training status · last recorded per day",de:"Trainingszustand · letzter Tageswert",
    unit:"",mode:"training_status",color:"#ab96e8",training_trend:true,points:[[0,5],[2,7],[6,2]],
    xmax:6,categories:trainCats,ticks:[[0,"23.03."],[6,"29.03."]],
    measured:{days:3,counts:[1,1,1],latest:2,latest_code:2,latest_en:"Unproductive*",latest_de:"Unproduktiv*",latest_day:"2026-03-29",provisional:true,provisional_days:1}};
const trainLoad={key:"acute_load",en:"Acute training load · last recorded per day",de:"Akute Trainingsbelastung · letzter Tageswert",unit:"load",
    training_trend:true,mode:"line",points:[[0,300],[2,420]],xmax:6,measured:{days:2,latest:420,latest_day:"2026-03-25",minimum:300,maximum:420}};
const trainRecovery={key:"recovery_time",en:"Recovery time · last recorded per day",de:"Erholungszeit · letzter Tageswert",unit:"h",
    training_trend:true,mode:"line",points:[[0,2.5],[2,0]],xmax:6,measured:{days:2,latest:0,latest_day:"2026-03-25",minimum:0,maximum:2.5}};
state.page=6;state.de=false;
state.periodData=Object.assign({},data,{health:{days:3,charts:[trainRecovery,trainLoad,trainStatus]}});
let trainingRows=app.buildRows(),trainingCharts=trainingRows.filter(x=>x.kind==="period_chart"&&x.value.training_trend);
assert.deepStrictEqual(trainingCharts.map(x=>x.value.key),["training_status","acute_load","recovery_time"]);
assert(trainingRows.some(x=>x.kind==="section"&&x.heading==="TRAINING & RECOVERY"));
assert(trainingCharts[0].body.includes("Unproductive* (code 2)"));
assert(trainingCharts[0].body.includes("unverified FIT code mapping"));
assert(trainingCharts[0].body.includes("Productive: 1"));
assert(trainingCharts[1].body.includes("Latest recorded 420"));
assert(trainingCharts[1].body.includes("Range of recorded daily values 300–420"));
assert(trainingCharts[2].body.includes("0 h 00 min"));
assert(trainingCharts[2].body.includes("not a live countdown"));
const stripOps=draw(trainStatus,280,210);
assert.strictEqual(stripOps.filter(x=>x[0]==="fillRect").length,6); // three date cells + legend swatches
assert.strictEqual(stripOps.filter(x=>x[0]==="arc").length,0);
assert(stripOps.some(x=>x[0]==="fillText"&&x[1][0]==="Unproductive*"));
draw(trainStatus,170,210);
state.periodData=Object.assign({},data,{mode:"month",day_count:31,health:{days:3,charts:[trainStatus,trainLoad,trainRecovery]}});
assert(app.buildRows().find(x=>x.value&&x.value.key==="training_status").body.includes("3/31 recorded days"));
const annualTrainStatus=Object.assign({},trainStatus,{mode:"status_months",granularity:"month",unit:"days",xmax:11,
    ticks:months,points:[[0,2],[2,1]],stacks:[[0,[0,1,1]],[2,[1,0,0]]]});
state.periodData=Object.assign({},annual,{health:{days:3,charts:[annualTrainStatus,Object.assign({},trainLoad,{xmax:11,ticks:months,granularity:"month"})]}});
assert(app.buildRows().find(x=>x.value&&x.value.key==="training_status").body.includes("3/365 recorded days"));
assert.strictEqual(draw(annualTrainStatus,280,270).filter(x=>x[0]==="fillRect").length,6);
assert(draw(annualTrainStatus,170,270).some(x=>x[0]==="fillText"&&x[1][0]==="Productive"));
state.page=4;state.healthMode="daily";state.healthDay="2026-03-29";
state.dayStats={training:[
    Object.assign({},trainStatus,{xmax:29,points:[[25,5],[27,7],[29,2]]}),
    Object.assign({},trainLoad,{xmax:29,points:[[25,420]]}),
    Object.assign({},trainRecovery,{xmax:29,points:[[25,0]],intraday:{key:"recovery_time",en:"Recovery time · recorded updates",de:"Erholungszeit · erfasste Aktualisierungen",unit:"h",points:[[100,2],[200,0]],xmax:86400,gap:1}})
]};
trainingRows=app.buildRows();
assert(trainingRows.find(x=>x.value&&x.value.key==="acute_load").body.includes("Earlier recording · not a current reading"));
assert(trainingRows.find(x=>x.value&&x.value.key==="training_status").kind==="period_chart");
assert(trainingRows.find(x=>x.heading==="Recovery time · recorded updates").kind==="chart");
state.de=true;
assert(app.buildRows().find(x=>x.value&&x.value.key==="training_status").body.includes("Unproduktiv* (Code 2)"));
state.dayStats={training:[]};
assert(app.buildRows().some(x=>x.heading==="Trainingszustand"&&x.body.includes("Kein unterstützter Messwert")));
assert(app.buildRows().some(x=>x.heading==="Trainingsbelastung"&&x.body.includes("Kein unterstützter Messwert")));
assert(app.buildRows().some(x=>x.heading==="Erholungszeit"&&x.body.includes("Kein unterstützter Messwert")));
console.log("Training status strips/stacks, recorded load and recovery, localized labels, unavailable values and annual coverage passed");

// Readiness is a recorded 1–100 score, separate from status and load.
// Yearly points are monthly means of latest actual daily scores.
const readinessMetric={key:"training_readiness",en:"Training readiness · last recorded per day",
    de:"Trainingsbereitschaft · letzter Tageswert",unit:"score",color:"#91c9a0",training_trend:true,
    mode:"line",points:[[0,55],[2,90]],xmax:6,range:[0,100],
    measured:{days:2,mean:72.5,latest:90,latest_day:"2026-03-25",band_en:"High",band_de:"Hoch",minimum:55,maximum:90}};
state.page=6;state.de=false;
state.periodData=Object.assign({},data,{health:{days:2,charts:[readinessMetric,trainStatus,trainRecovery]}});
let readinessRows=app.buildRows(),ready=readinessRows.find(x=>x.value&&x.value.key==="training_readiness");
assert(ready.kind==="period_chart"&&ready.heading.includes("Training readiness"));
assert(ready.body.includes("Latest recorded 90/100 · High · 2026-03-25"));
assert(ready.body.includes("2/7 recorded days"));
assert(ready.body.includes("Mean of latest daily scores 72.5/100"));
assert(ready.body.includes("Range of latest daily scores 55–90/100"));
assert(readinessRows.find(x=>x.value&&x.value.key==="training_status").body.includes("code 2"));
assert.strictEqual(readinessRows.filter(x=>x.value&&x.value.key==="training_readiness").length,1);
assert(draw(readinessMetric).filter(x=>x[0]==="arc").length===2);
state.periodData=Object.assign({},data,{mode:"month",day_count:31,health:{days:2,charts:[readinessMetric]}});
ready=app.buildRows().find(x=>x.value&&x.value.key==="training_readiness");
assert(ready.body.includes("2/31 recorded days"));
const annualReady=Object.assign({},readinessMetric,{en:"Training readiness · monthly mean",granularity:"month",
    points:[[0,65],[2,90]],ranges:[[0,50,80],[2,90,90]],xmax:11,ticks:months,
    measured:{days:3,mean:73.3,latest:90,latest_day:"2026-03-25",band_en:"High",band_de:"Hoch",minimum:50,maximum:90}});
state.periodData=Object.assign({},annual,{health:{days:3,charts:[annualReady]}});
ready=app.buildRows().find(x=>x.value&&x.value.key==="training_readiness");
assert(ready.body.includes("3/365 recorded days"));
assert(ready.body.includes("Monthly means · whiskers show range of daily scores"));
assert(draw(annualReady).filter(x=>x[0]==="arc").length===2);
state.page=4;state.healthMode="daily";state.healthDay="2026-03-29";
const readyDaily=Object.assign({},readinessMetric,{en:"Training readiness",de:"Trainingsbereitschaft",
    xunit:"days",xmax:29,gap:1,points:[[3,55],[29,90]],measured:{latest:90,latest_day:"2026-03-29",
        latest_stamp:1774774800,band_en:"High",band_de:"Hoch",updates_today:2,today_minimum:40,today_maximum:90},
    intraday:{key:"training_readiness",en:"Training readiness · recorded updates",de:"Trainingsbereitschaft · erfasste Aktualisierungen",
        unit:"score",range:[0,100],points:[[3600,40],[7200,90]],xunit:"clock",xmax:86400,gap:1}});
state.dayStats={training:[readyDaily]};
readinessRows=app.buildRows();
ready=readinessRows.find(x=>x.value&&x.value.key==="training_readiness"&&x.value.training_trend);
assert(ready.kind==="chart"&&ready.body.includes("2 recorded updates on this day"));
assert(ready.body.includes("Range 40–90/100"));
assert(readinessRows.find(x=>x.heading==="Training readiness · recorded updates").kind==="chart");
assert(drawHealth(readyDaily).filter(x=>x[0]==="arc").length===2);
assert(drawHealth(readyDaily.intraday).filter(x=>x[0]==="arc").length===2);
state.dayStats={training:[Object.assign({},readyDaily,{points:[],intraday:null,
    measured:{latest:70,latest_day:"2026-01-03",band_en:"Moderate",band_de:"Mäßig",updates_today:0}})]};
ready=app.buildRows().find(x=>x.value&&x.value.key==="training_readiness");
assert.strictEqual(ready.kind,"");
assert(ready.body.includes("Earlier recording · not a current reading"));
assert(ready.body.includes("No updates in the last 30 days"));
state.de=true;state.dayStats={training:[readyDaily]};
assert(app.buildRows().find(x=>x.value&&x.value.key==="training_readiness").body.includes("90/100 · Hoch"));
state.dayStats={training:[]};
assert(app.buildRows().some(x=>x.heading==="Trainingsbereitschaft"&&x.body.includes("Kein unterstützter Messwert")));
state.page=6;state.de=false;state.periodData=Object.assign({},data,{health:{days:2,charts:[trainLoad]}});
assert(app.buildRows().some(x=>x.heading==="Training readiness"&&x.body.includes("No supported readings")));
console.log("Readiness daily history, intraday graph, score bands, missing data, monthly means and annual coverage passed");

// The scale screen explicitly distinguishes import from Wi-Fi sync.
// Source selection is file-local; a stale response cannot replace a new trend.
Object.assign(state,{page:7,scaleSources:{},scaleSelection:null,scaleResult:{},scaleRequest:0,scaleDays:30,de:false,busy:false,ready:false});
let scaleRows=app.buildRows();
assert(scaleRows.some(x=>x.heading==="Direct Wi-Fi sync unavailable"));
assert(!scaleRows.some(x=>x.action==="sync"));
app.act(scaleRows.find(x=>x.action==="scale"));
let source={file:"Weight.csv",profile:"csv",count:2,latest:"2026-03-29T08:30"};
let call=calls[calls.length-1];
assert.strictEqual(call[0],"mobile.scale_sources");
call[2]({sources:[source],issues:[]});
app.act(app.buildRows().find(x=>x.action==="scale_file"));
call=calls[calls.length-1];
assert.deepStrictEqual(call.slice(0,2),["mobile.scale_detail",["Weight.csv","csv",30]]);
const chartData={start:"2026-03-23",end:"2026-03-29",count:2,metrics:[
    {key:"weight",en:"Weight",de:"Gewicht",unit:"kg",points:[[0,80],[6,79.8]],measured:{latest:79.8,date:"2026-03-29T08:30",count:2}}
]};
app.act(app.buildRows().find(x=>x.action==="scale_days" && x.value===7));
call[2](chartData);
assert(state.scaleResult.loading);
calls[calls.length-1][2](chartData);
scaleRows=app.buildRows();
assert(scaleRows.find(x=>x.kind==="chart").body.includes("79.8 kg"));
assert(scaleRows.find(x=>x.kind==="chart").body.includes("2026-03-29 08:30"));
state.de=true;
assert(app.buildRows().some(x=>x.heading==="Gewicht (kg)"));
console.log("Scale import routing, Wi-Fi limitation, dated chart, profile selection and stale replies passed");

// Included scale history is rendered inside Health and Statistics, not as activity totals.
Object.assign(state,{page:4,healthDay:"2026-03-29",healthMode:"daily",selected:null,fromCalendar:false,de:false,
    dayStats:{metrics:[],totals:[],sleep:[],resting:{},hrv_status:{},scale:{included:1,count:2,metrics:[
        {key:"weight",en:"Weight",de:"Gewicht",unit:"kg",points:[[25200,80],[30600,79.8]],xmax:86400,discrete:true,
         measured:{latest:79.8,date:"2026-03-29T08:30",count:2,minimum:79.8,maximum:80}}]}}});
let healthScaleRows=app.buildRows();
assert(healthScaleRows.some(x=>x.heading==="BODY MEASUREMENTS"));
assert(healthScaleRows.find(x=>x.kind==="chart" && x.value.key==="weight").body.includes("79.8 kg"));
assert(!healthScaleRows.some(x=>x.heading==="No supported readings for this day"));
state.dayStats.scale={included:1,count:0,metrics:[]};
assert(app.buildRows().some(x=>x.heading==="No scale readings for this day"));
state.dayStats.scale={included:0,available:2,count:0,metrics:[]};
assert(app.buildRows().some(x=>x.heading==="Choose your scale reports" && x.action==="scale"));
const sv={key:"weight",en:"Weight",de:"Gewicht",unit:"kg",mode:"line",points:[[0,80],[2,79.8]],
    xmax:6,ticks:[[0,"23.03."],[6,"29.03."]],measured:{days:2,latest:79.8,latest_stamp:"2026-03-25T07:30",mean:79.9,change:-0.2,minimum:79.8,maximum:80}};
state.page=6;state.periodData=Object.assign({},data,{scale:{included:1,count:2,days:2,charts:[sv]}});
let scalePeriod=app.buildRows().find(x=>x.kind==="period_chart" && x.value.key==="weight");
assert(scalePeriod.body.includes("2/7 recorded days"));
assert(scalePeriod.body.includes("Change -0.2 kg"));
assert(draw(sv).filter(x=>x[0]==="arc").length===2);
let annualWeight=Object.assign({},sv,{granularity:"month",points:[[0,80],[2,79.8]],ranges:[[0,79,81],[2,79.8,79.8]],xmax:11,ticks:months});
state.periodData=Object.assign({},annual,{scale:{included:1,count:2,days:2,charts:[annualWeight]}});
assert(app.buildRows().some(x=>x.body.includes("Monthly means of latest daily values")));
assert(draw(annualWeight).filter(x=>x[0]==="arc").length===2);
state.de=true;
assert(app.buildRows().find(x=>x.kind==="period_chart" && x.value.key==="weight").heading==="Gewicht (kg)");
// Selection action explicitly includes the report ID, rather than a filename or profile number.
Object.assign(state,{page:7,scaleSelection:{file:"Weight.csv",profile:"csv",id:"digest:csv",included:false},scaleResult:chartData});
const includeRow=app.buildRows().find(x=>x.action==="scale_include");
assert(includeRow);
app.act(includeRow);
assert.deepStrictEqual(calls[calls.length-1].slice(0,2),["mobile.scale_include",["digest:csv",true]]);
console.log("Integrated daily and annual scale charts, missing readings, coverage, localized text and explicit source inclusion passed");

// Actual blood pressure UI and Canvas dual-series drawing regressions.
Object.assign(state,{page:4,healthDay:"2026-03-29",healthMode:"daily",selected:null,fromCalendar:false,de:false,
    dayStats:{metrics:[],totals:[],sleep:[],resting:{},hrv_status:{},bpm:{included:1,count:2,
        pressure:{points:[[25200,120,80],[30600,124,82]],mode:"clock",xmax:86400,ticks:[[0,"00:00"],[86400,"24:00"]],
            measured:{count:2,latest_systolic:124,latest_diastolic:82,latest_stamp:"2026-03-29T08:30",mean_systolic:122,mean_diastolic:81,min_systolic:120,max_systolic:124,min_diastolic:80,max_diastolic:82}},
        pulse:{key:"bpm_pulse",en:"Monitor pulse",de:"Puls (Blutdruckmessgerät)",unit:"bpm",points:[[25200,65]],xmax:86400,
            measured:{latest:65,date:"2026-03-29T07:00",count:1,minimum:65,maximum:65}},
        records:[{date:"2026-03-29T08:30:00",systolic:124,diastolic:82},{date:"2026-03-29T07:00:00",systolic:120,diastolic:80,pulse:65}]
    }}});
let bpRows=app.buildRows();
assert(bpRows.some(x=>x.heading==="BLOOD PRESSURE"));
const bpDaily=bpRows.find(x=>x.kind==="bpm_chart");
assert(bpDaily.body.includes("124/82 mmHg"));
assert(bpDaily.body.includes("122/81 mmHg"));
assert(bpRows.find(x=>x.kind==="chart" && x.value.key==="bpm_pulse").body.includes("65 bpm"));
assert(!bpRows.some(x=>x.heading==="No supported readings for this day"));
const bpmQml=fs.readFileSync("app/BloodPressureChart.qml","utf8");
const bpmPaint=bpmQml.slice(bpmQml.indexOf("onPaint: {")+10,bpmQml.lastIndexOf("    }\n}"));
function drawBpm(m){
    operations.length=0;
    new Function("metric","width","height","scaleUnit","getContext","label","systolicColor","diastolicColor","axisColor","german",bpmPaint)
        (m,280,195,1,()=>ctx,label,"#e68587","#63b9e8","#aaa",false);
    return operations.slice();
}
const bpDraw=drawBpm(bpDaily.value);
assert(bpDraw.filter(op=>op[0]==="arc").length===3); // 2 systolic readings plus legend
assert(bpDraw.filter(op=>op[0]==="fillRect").length===3); // 2 diastolic points plus legend
assert(drawBpm({points:[]}).every(op=>op[0]==="clearRect"));
const periodPressure=Object.assign({},bpDaily.value,{points:[[0,122,81],[2,118,78]],mode:"day",xmax:6,ticks:[[0,"23.03."],[6,"29.03."]]});
periodPressure.measured=Object.assign({},bpDaily.value.measured,{days:2});
state.page=6;state.periodData=Object.assign({},data,{bpm:{included:1,count:3,days:2,pressure:periodPressure}});
bpRows=app.buildRows();
assert(bpRows.find(x=>x.kind==="bpm_chart").body.includes("2/7 recorded days"));
assert(bpRows.some(x=>x.body.includes("Daily means of recorded pressure pairs")));
let cursorBP=null;
for(const [name,args] of drawBpm(periodPressure)){
    if(name==="moveTo")cursorBP=args;
    if(name==="lineTo" && cursorBP)assert(cursorBP[0]===args[0] || cursorBP[1]===args[1],"unexpected BP interpolation across missing day");
}
const annualPressure=Object.assign({},periodPressure,{mode:"month",points:[[0,122,81],[11,118,78]],xmax:11,ticks:months});
state.periodData=Object.assign({},annual,{bpm:{included:1,count:3,days:2,pressure:annualPressure}});
assert(app.buildRows().some(x=>x.body.includes("Monthly means of recorded daily means")));
assert(drawBpm(annualPressure).filter(x=>x[0]==="arc").length===3);
state.de=true;
assert(app.buildRows().some(x=>x.heading==="Systolisch / diastolisch (mmHg)"));
Object.assign(state,{page:8,scaleSources:{},scaleSelection:null,scaleResult:{},scaleRequest:0,scaleDays:30,de:false,busy:false,ready:false});
let bpmPage=app.buildRows();
assert(bpmPage.some(x=>x.heading==="Garmin Index BPM"));
app.act(bpmPage.find(x=>x.action==="bpm"));
let cb=calls[calls.length-1];
assert.strictEqual(cb[0],"mobile.bpm_sources");
let bpSource={file:"Blood Pressure.csv",profile:"csv",id:"digest:csv",included:false,count:2,latest:"2026-03-29T08:30"};
cb[2]({sources:[bpSource],issues:[]});
app.act(app.buildRows().find(x=>x.action==="scale_file"));
assert.deepStrictEqual(calls[calls.length-1].slice(0,2),["mobile.bpm_detail",["Blood Pressure.csv","csv",30]]);
app.act(app.buildRows().find(x=>x.action==="bpm_include"));
assert.deepStrictEqual(calls[calls.length-1].slice(0,2),["mobile.bpm_include",["digest:csv",true]]);
console.log("Blood pressure paired daily/annual plots, mean labels, missing gaps, pulse and report routing passed");

// Manual entries have a stable editor outside the row model; reports with
// no imported source must nevertheless display manual measurements.
Object.assign(state,{page:4,healthDay:"2026-03-29",healthMode:"daily",selected:null,fromCalendar:false,de:false,
    manualDay:"",manualData:{},manualDraft:null,manualBusy:false,manualError:"",manualRequest:0,
    dayStats:{metrics:[],totals:[],sleep:[],resting:{},hrv_status:{},
      scale:{included:0,manual:1,count:1,metrics:[{key:"weight",en:"Weight",de:"Gewicht",unit:"kg",points:[[25200,80]],measured:{latest:80,count:1,date:"2026-03-29T07:00"}}]},
      bpm:{included:0,manual:1,count:2,pressure:bpDaily.value},
      manual_pulse:{manual:1,count:1,chart:{key:"manual_pulse",en:"Standalone manual pulse",de:"Separat erfasster Puls",unit:"bpm",points:[[25200,70]],measured:{latest:70,latest_stamp:"2026-03-29T07:00:00",count:1,mean:70,minimum:70,maximum:70}}}}});
state.Qt.formatTime=()=>"09:15";
let manualRows=app.buildRows();
assert(manualRows.some(r=>r.kind==="chart"&&r.value.key==="weight"));
assert(manualRows.some(r=>r.kind==="chart"&&r.value.key==="manual_pulse"));
assert(manualRows.some(r=>r.kind==="bpm_chart"));
assert(!manualRows.some(r=>r.heading==="No scale report imported" || r.heading==="No blood pressure report imported"));
app.act(manualRows.find(r=>r.action==="manual_open"));
assert.strictEqual(state.page,9);
assert.deepStrictEqual(calls[calls.length-1].slice(0,2),["mobile.manual_entries",["2026-03-29"]]);
calls[calls.length-1][2]({entries:[],days:[]});
app.act(app.buildRows().find(r=>r.action==="manual_new"&&r.value==="pulse"));
assert.deepStrictEqual(state.manualDraft,{kind:"pulse",date:"2026-03-29",time:"09:15",values:{}});
app.saveManual({date:"2026-03-27",time:"08:00",pulse:"bad"});
assert.strictEqual(state.manualBusy,true);
assert.deepStrictEqual(calls[calls.length-1].slice(0,2),["mobile.manual_save",["pulse","2026-03-27","08:00",{date:"2026-03-27",time:"08:00",pulse:"bad"},null,null]]);
calls[calls.length-1][2]({ok:false,error:"invalid-pulse"});
assert(state.manualDraft&&state.manualError.includes("254"));
app.saveManual({date:"2026-03-27",time:"08:00",pulse:"71"});
const entry={id:"e".repeat(32),kind:"pulse",date:"2026-03-27",time:"08:00:00",values:{pulse:71},version:0};
calls[calls.length-1][2]({ok:true,entry});
assert.strictEqual(state.manualDay,"2026-03-27");
assert.strictEqual(state.manualDraft,null);
calls[calls.length-1][2]({entries:[entry],days:[{day:"2026-03-27",count:1}]});
app.act(app.buildRows().find(r=>r.action==="manual_edit"));
assert.strictEqual(state.manualDraft.id,entry.id);
app.deleteManual();
assert.deepStrictEqual(calls[calls.length-1].slice(0,2),["mobile.manual_delete",[entry.id,0]]);
calls[calls.length-1][2]({ok:true,day:"2026-03-27"});
assert.strictEqual(state.manualDraft,null);
state.page=6;state.periodData=Object.assign({},annual,{scale:{manual:1,count:1,days:2,charts:[annualWeight]},
    bpm:{manual:1,count:2,days:2,pressure:annualPressure},
    manual_pulse:{manual:1,count:1,chart:{key:"manual_pulse",en:"Standalone manual pulse",de:"Separat erfasster Puls",unit:"bpm",mode:"line",points:[[2,71]],xmax:11,ticks:months,measured:{latest:71,latest_stamp:"2026-03-27T08:00:00",days:1,mean:71,minimum:71,maximum:71}}}});
assert(app.buildRows().some(r=>r.kind==="period_chart"&&r.value.key==="manual_pulse"));
assert(app.buildRows().some(r=>r.kind==="period_chart"&&r.value.key==="weight"));
assert(app.buildRows().some(r=>r.kind==="bpm_chart"));
assert(raw.includes("sourceComponent:ManualEntry"));
assert(raw.includes("enabled:!(win.page===9 && win.manualDraft)"));
console.log("Manual save/edit/delete routing, input errors, recording date and manual-only daily/yearly graph rows passed");

// Export is routed to the independent report worker, never through watch sync.
Object.assign(state,{page:4,healthDay:"2026-03-29",healthMode:"daily",selected:null,fromCalendar:false,de:false,
    dayStats:{date:"2026-03-29",metrics:[],totals:[],sleep:[],resting:{},hrv_status:{}},
    info:{report_export:{online:true}},pdfRequesting:false,pdfFeedback:{},ready:false});
let pdfRow=app.buildRows().find(x=>x.action==="pdf_report");
assert(pdfRow);
app.act(pdfRow);
assert.deepStrictEqual(calls[calls.length-1].slice(0,2),["mobile.request_report",["day","2026-03-29",false]]);
assert(state.pdfRequesting);
calls[calls.length-1][2]({ok:true,id:"job",code:"queued"});
assert(!state.pdfRequesting);
assert(app.buildRows().some(x=>x.heading==="Creating health PDF…"));
assert(!app.buildRows().some(x=>x.action==="pdf_report"));
state.pdfFeedback={};state.info.report_export={online:true,code:"done",file:"openExpress-UT/HealthReports/report.pdf"};
assert(app.buildRows().some(x=>x.heading==="PDF saved"&&x.body.includes("~/Downloads/")));
for(const mode of ["week","month","year"]){
    Object.assign(state,{page:6,periodMode:mode,periodAnchor:"2026-03-29",periodData:Object.assign({},data,{mode}),pdfFeedback:{},de:true});
    const action=app.buildRows().find(x=>x.action==="pdf_report");
    app.act(action);
    assert.deepStrictEqual(calls[calls.length-1].slice(0,2),["mobile.request_report",[mode,"2026-03-29",true]]);
    calls[calls.length-1][2]({ok:false,error:"offline"});
    assert(app.buildRows().some(x=>x.body.includes("Berichtsdienst offline")));
}
console.log("Daily/week/month/year PDF export routing, progress, saved path and errors passed");

// GPSMAP: explicit two-tap upload, pull, busy/read-only feedback and German.
state.page=2;state.de=false;state.gpxConfirm="";state.gpxRequesting=false;state.ready=false;
state.live={id:"device",bus:1,addr:4,transport:"mass",code:"ready"};
state.info={gpx:{online:true,files:[{name:"trail.gpx",size:500,token:"token"}]},trusted:[],last:{}};
state.bluetooth={devices:[],code:"no-watch"};
let gpxRows=app.buildRows();
assert(gpxRows.some(x=>x.action==="gpx_pull"));
let send=gpxRows.find(x=>x.action==="gpx_select");
assert(send);
let previousCalls=calls.length;
app.act(send);
assert.strictEqual(calls.length,previousCalls);
send=app.buildRows().find(x=>x.action==="gpx_send");
assert(send && send.body.includes("confirm"));
app.act(send);
assert.deepStrictEqual(calls.at(-1).slice(0,2),["mobile.request_gpx",["push","device","token"]]);
calls.at(-1)[2]({ok:true});
assert.strictEqual(state.gpxConfirm,"");
assert.strictEqual(state.gpxRequesting,false);
app.act(app.buildRows().find(x=>x.action==="gpx_pull"));
assert.deepStrictEqual(calls.at(-1).slice(0,2),["mobile.request_gpx",["pull","device",""]]);
calls.at(-1)[2]({ok:false,error:"read-only"});
assert(state.errorText.includes("read-only"));
state.info.gpx.code="running";gpxRows=app.buildRows();
assert(!gpxRows.some(x=>["gpx_pull","gpx_select","gpx_send","sync"].includes(x.action)));
state.info.gpx.code="done";state.de=true;
assert(app.buildRows().some(x=>x.heading==="GPX-Dateien von Garmin kopieren"));
state.live.transport="mtp";
assert(!app.buildRows().some(x=>x.action==="gpx_pull"||x.action==="gpx_select"));
console.log("GPSMAP GPX UI, explicit upload confirmation, pull, busy state and localization passed");


// Bluetooth GPX: three explicitly different operations, no auto-transfer.
state.live={code:"waiting"};state.page=2;state.de=false;
state.bluetooth={code:"ready",devices:[{gps:true,name:"GPSMAP 66i",id:"gps",ftp:false,gfdi:true}]};
state.info={gpx:{online:true},gpx_ble:{online:true},trusted:[],last:{}};
let bleGpxRows=app.buildRows();
for(const [action,mode] of [["gpx_ble_files","files"],["gpx_ble_tracks","tracks"],["gpx_ble_probe","probe"],["gpx_ble_handshake_rx","handshake-ml-rx"],["gpx_ble_handshake_tx","handshake-ml-tx"],["gpx_ble_handshake_legacy","handshake-legacy"],["gpx_ble_observe","observe-companion"],["gpx_ble_catalog","catalog"],["gpx_ble_active","active-catalog"],["gpx_ble_link","link-connect"]]) {
    const row=bleGpxRows.find(x=>x.action===action);assert(row);
    app.act(row);
    assert.deepStrictEqual(calls.at(-1).slice(0,2),["mobile.request_gpx_ble",[mode,"gps"]]);
    assert(state.gpxBleRequesting);
    calls.at(-1)[2]({ok:true});
}
state.info.gpx_ble={online:true,code:"error",error:"no-ftp"};
assert(app.buildRows().some(x=>x.heading.includes("No standard Bluetooth file transfer")));
state.info.gpx_ble={online:true,code:"running",mode:"tracks",added:2};
assert(!app.buildRows().some(x=>["gpx_ble_files","gpx_ble_tracks","gpx_ble_probe","ble_sync"].includes(x.action)));
state.info.gpx_ble={online:true,code:"done",mode:"probe",ftp:false,gfdi:true,uuids:["test-uuid"]};
assert(app.buildRows().some(x=>x.heading==="test-uuid"));
state.de=true;assert(app.buildRows().some(x=>x.heading==="Bluetooth-Funktionen prüfen"));
console.log("Bluetooth GPX mode selection, errors, service diagnostics, busy exclusion and German passed");

state.de=false;
state.info.gpx_ble={online:true,code:"error",mode:"handshake-ml-rx",stage:"application-authentication",error:"authentication",last_message:5101,last_message_size:5,authentication_message:5101,registration_status:0,data_write_mode:"command",registration_write_mode:"request"};
assert(app.buildRows().some(x=>x.heading==="Garmin handshake details" && x.body.includes("5101") && x.body.includes("application-authentication") && x.body.includes("Data write mode: command") && x.body.includes("Registration write mode: request")));
console.log("GPSMAP handshake diagnostics, detailed errors, and all three mode actions passed");

state.info.gpx_ble={online:true,code:"running",mode:"observe-companion",stage:"observing-companion",seconds_remaining:45,received_message_ids:[5000,5024,5050],unsupported_message_ids:[5052]};
assert(app.buildRows().some(x=>x.heading.includes("Observing companion")&&x.body.includes("45 s")));
assert(app.buildRows().some(x=>x.heading==="Unsupported requests"&&x.body==="5052"));
assert(!app.buildRows().some(x=>["gpx_ble_observe","gpx_ble_catalog","gpx_ble_tracks"].includes(x.action)));
state.info.gpx_ble={online:true,code:"done",mode:"catalog",stage:"catalog-complete",catalog_entries:3,catalog_type_count:2,file_type_entries:[{type:128,subtype:4,label:"Activity"}],catalog_types:[{type:128,subtype:4,count:2,readable:1}]};
assert(app.buildRows().some(x=>x.heading==="Advertised file type 128/4"&&x.body==="Activity"));
assert(app.buildRows().some(x=>x.heading==="Catalog type 128/4"&&x.body.includes("2 entries")));
console.log("GPSMAP observation timer, request IDs, file-type labels and directory-only UI passed");

state.info.gpx_ble={online:true,code:"done",mode:"active-catalog",stage:"active-catalog-complete",sync_ready_status:0,sync_request_received:true,gdi_request_status:0,gdi_sync_status:1,directory_filter_status:0,catalog_entries:2,catalog_bytes:48,time_request_answered:true};
assert(app.buildRows().some(x=>x.heading==="Garmin handshake details"&&x.body.includes("SYNC_READY status: 0")&&x.body.includes("GDI sync response: 1")&&x.body.includes("Catalog bytes: 48")));
console.log("GPSMAP active sync and response status UI passed");

state.info.gpx_ble={online:true,code:"done",mode:"link-connect",stage:"link-ready",connect_reply:"org.freedesktop.DBus.Error.NoReply",link_connected:true,services_resolved:true,connection_elapsed:28};
assert(app.buildRows().some(x=>x.heading==="GPSMAP Bluetooth link ready"));
assert(app.buildRows().some(x=>x.heading==="Garmin handshake details"&&x.body.includes("NoReply")&&x.body.includes("Bluetooth link at check: Connected")&&x.body.includes("28 s")));
console.log("GPSMAP asynchronous link status and keep-connected action UI passed");

state.info.gpx_ble={online:true,code:"error",mode:"link-connect",stage:"link-connect-failed",error:"bluetooth-error",connect_reason:"le-connection-abort-by-local",scan_state:"released",scan_target_seen:true,scan_rssi:-58};
assert(app.buildRows().some(x=>x.heading==="Garmin handshake details"&&x.body.includes("BlueZ failure reason: le-connection-abort-by-local")&&x.body.includes("Fresh GPSMAP discovery update: Seen · -58 dBm")&&x.body.includes("LE discovery session: released")));
console.log("GPSMAP LE scan diagnostics and failure reason UI passed");


// A fresh unpaired identity is selectable in a live discovery without an
// existing paired device. The previously bonded identity cannot be re-paired.
state.info.gpx_ble={online:true};state.bluetooth={code:"no-watch",devices:[]};
let discover=app.buildRows().find(x=>x.action==="gpx_ble_discover");assert(discover);
app.act(discover);assert.deepStrictEqual(calls.at(-1).slice(0,2),["mobile.request_gpx_ble",["discover",""]]);calls.at(-1)[2]({ok:true});
state.info.gpx_ble={online:true,code:"running",mode:"discover",id:"scanjob",stage:"discovering-gpsmap",seconds_remaining:60,discovered:[{name:"GPSMAP 66i",id:"old",identity_suffix:"03:04:05",paired:true,fresh:true,address_type:"random"},{name:"GPSMAP 66i",id:"new",identity_suffix:"03:04:06",paired:false,fresh:true,address_type:"random",rssi:-60},{name:"GPSMAP 66i",id:"stale",identity_suffix:"03:04:07",paired:false,fresh:false}]};
let discoverRows=app.buildRows();
assert(discoverRows.some(x=>x.heading==="GPSMAP 66i · 03:04:05"&&x.action===""));
assert(discoverRows.some(x=>x.heading==="GPSMAP 66i · 03:04:07"&&x.action===""));
let pairRow=discoverRows.find(x=>x.action==="gpx_ble_pair"&&x.value.device==="new");assert(pairRow&&pairRow.heading==="Pair GPSMAP 66i · 03:04:06");
app.act(pairRow);assert.deepStrictEqual(calls.at(-1).slice(0,2),["mobile.select_gpx_ble",["scanjob","new"]]);calls.at(-1)[2]({ok:true});
state.info.gpx_ble.stage="pairing-gpsmap";state.info.gpx_ble.pair_identity="03:04:06";assert(!app.buildRows().some(x=>x.action==="gpx_ble_pair"));assert(app.buildRows().some(x=>x.heading==="Pairing GPSMAP…"));
state.info.gpx_ble={online:true,code:"done",mode:"discover",stage:"pair-complete",paired:true,bonded:true};
state.bluetooth={code:"ready",devices:[{gps:true,name:"GPSMAP 66i",id:"old",identity_suffix:"03:04:05"},{gps:true,name:"GPSMAP 66i",id:"new",identity_suffix:"03:04:06"}]};
let pairedRows=app.buildRows();assert(pairedRows.some(x=>x.heading==="GPSMAP 66i · 03:04:05"));assert(pairedRows.some(x=>x.heading==="GPSMAP 66i · 03:04:06"));
assert.deepStrictEqual(pairedRows.filter(x=>x.action==="gpx_ble_active").map(x=>x.value),["old","new"]);
state.de=true;assert(app.buildRows().some(x=>x.heading==="GPSMAP suchen und koppeln"));
console.log("GPSMAP live discovery, explicit pairing, two identities and German UI passed");


state.de=false;state.info.gpx_ble={online:true};state.bluetooth={code:"ready",devices:[]};
let liveImport=app.buildRows().find(x=>x.action==="gpx_ble_discover_tracks");assert(liveImport);
app.act(liveImport);assert.deepStrictEqual(calls.at(-1).slice(0,2),["mobile.request_gpx_ble",["discover-tracks",""]]);calls.at(-1)[2]({ok:true});
state.info.gpx_ble={online:true,code:"running",mode:"discover-tracks",id:"scanjob",stage:"discovering-gpsmap",seconds_remaining:70,discovered:[{name:"GPSMAP 66i",id:"old",identity_suffix:"03:04:05",paired:true,fresh:false},{name:"GPSMAP 66i",id:"new",identity_suffix:"03:04:06",paired:false,fresh:true}]};
let importRows=app.buildRows();assert(importRows.some(x=>x.heading==="Pair and import from GPSMAP 66i · 03:04:06"&&x.action==="gpx_ble_pair"));
let importRow=importRows.find(x=>x.heading==="Import from GPSMAP 66i · 03:04:05");assert(importRow&&importRow.action==="gpx_ble_pair");
app.act(importRow);assert.deepStrictEqual(calls.at(-1).slice(0,2),["mobile.select_gpx_ble",["scanjob","old"]]);calls.at(-1)[2]({ok:true});
state.info.gpx_ble.target_wait=true;state.info.gpx_ble.target_identity="03:04:05";assert(app.buildRows().some(x=>x.heading==="Waiting for selected GPSMAP…"));assert(app.buildRows().filter(x=>x.action==="gpx_ble_pair").every(x=>x.value.device==="finish"));
state.info.gpx_ble={online:true,code:"done",mode:"discover-tracks",stage:"live-import-complete",added:1,total:1,target_identity:"03:04:05",catalog_bytes:32};
assert(app.buildRows().some(x=>x.heading==="Bluetooth track import complete"&&x.body.includes("1 copied")));
assert(app.buildRows().some(x=>x.body.includes("Selected GPSMAP identity: 03:04:05")&&x.body.includes("FIT activities in catalog: 1")));
console.log("GPSMAP live discovery-to-track-import route, exact identity and progress UI passed");

// Group order and transport-specific actions with multiple paired devices.
state.page=2;state.de=false;state.gpxBleRequesting=false;
state.live={id:"usb-watch",model:"Instinct 2S Solar",transport:"mass",code:"ready",stable:true,helper_build:"0.52.11"};
state.bluetooth={code:"ready",devices:[{id:"gps1",name:"GPSMAP 66i",gps:true,identity_suffix:"03:04:05"},{id:"gps2",name:"GPSMAP 66i",gps:true,identity_suffix:"03:04:06"},{id:"watch",name:"Instinct 2S Solar",group:"watch"},{id:"bpm",name:"Index BPM",group:"bpm"},{id:"scale",name:"Index S2",group:"scale"}]};
state.info={gpx:{online:true},gpx_ble:{online:true},trusted:[],last:{}};
let grouped=app.buildRows();
assert.deepStrictEqual(grouped.filter(x=>x.kind==="group").map(x=>x.heading),["WATCHES","BLOOD PRESSURE DEVICES","SCALES","HANDHELD GPS · GPX"]);
// v0.47: distinct dispatch/observation counters, retained after disconnect.
state.bluetooth.companion={state:"disabled",commands_received:3,next_dispatched:2,next_changed:1,next_unchanged:1,previous_dispatched:1,previous_restarted:1};
assert(app.buildRows().some(x=>x.heading==="Music command results"&&x.body.includes("Next: 2 sent")&&x.body.includes("1 restarted")));
delete state.bluetooth.companion;
// Independent call opt-in, controls and structural live state.
state.bluetooth.companion_config={device:"watch",music:true,calls:false};
let callRow=app.buildRows().find(x=>x.action==="ble_calls_enable");
assert(callRow&&callRow.value==="watch");
app.act(callRow);assert.deepStrictEqual(calls.at(-1).slice(0,2),["mobile.change",["ble_calls_enable","watch"]]);
state.bluetooth.companion_config.calls=true;
state.bluetooth.companion={state:"connected",call_backend_available:true,call_subscribed:true,call_accept_dispatched:1,call_reject_dispatched:2};
let callRows=app.buildRows();
assert(callRows.some(x=>x.heading==="Incoming calls · experimental"&&x.body.includes("Watch subscribed")&&x.body.includes("1 / 2")));
assert(callRows.some(x=>x.action==="ble_calls_disable"));
assert(callRows.some(x=>x.action==="ble_music_disable"));
state.bluetooth.companion.call_signal_listening=true;
state.bluetooth.companion.call_reject_observed=2;
state.bluetooth.companion.call_latency={detect_to_update:{last_ms:124},detect_to_attributes_ack:{last_ms:450}};
let updatedCalls=app.buildRows();
assert(updatedCalls.some(x=>x.heading==="Call delivery timing"&&x.body.includes("124 ms")&&x.body.includes("450 ms")));
assert(updatedCalls.some(x=>x.heading==="Call outcomes"&&x.body.includes("0 / 2")));
// v0.51.1: independent SMS fallback, calendar categories and foreground alert feedback.
state.bluetooth.companion_config.notifications=true;
const fallbackRow=app.buildRows().find(x=>x.action==="ble_sms_fallback");
assert(fallbackRow&&fallbackRow.value===true);
app.act(fallbackRow);assert.deepStrictEqual(calls.at(-1).slice(0,2),["mobile.change",["ble_sms_fallback",true]]);
state.bluetooth.companion_config.sms_fallback=true;
Object.assign(state.bluetooth.companion,{notification_sms_listener_state:"listening",notification_sms_signals:1,notification_sms_fallback_added:1,notification_calendar_count:2,notification_foreground_updates:3});
assert(app.buildRows().some(x=>x.heading==="SMS fallback status"&&x.body.includes("listening")&&x.body.includes("1 / 0 / 1")));
assert(app.buildRows().some(x=>x.heading==="Calendar reminders and alerts"&&x.body.includes(": 2")&&x.body.includes(": 3")));
delete state.bluetooth.companion_config.sms_fallback;delete state.bluetooth.companion_config.notifications;
console.log("SMS fallback toggle, calendar and foreground diagnostics UI passed");
// v0.49: separate opt-in and weather data source/transfer feedback.
let weatherRow=app.buildRows().find(x=>x.action==="ble_weather_enable");
assert(weatherRow&&weatherRow.value==="watch");
app.act(weatherRow);assert.deepStrictEqual(calls.at(-1).slice(0,2),["mobile.change",["ble_weather_enable","watch"]]);
state.bluetooth.companion_config.weather=true;
state.bluetooth.companion.weather_source_available=true;
state.bluetooth.companion.weather_transfer_state="acknowledged";
state.bluetooth.companion.weather_transfers_completed=1;
let weatherRows=app.buildRows();
assert(weatherRows.some(x=>x.heading==="Weather sync · experimental"&&x.body.includes("Current-location forecast available")&&x.body.includes("Transfer acknowledged")));
assert(weatherRows.some(x=>x.heading==="Weather authentication"&&x.body.includes("No credential request observed")));
state.bluetooth.companion.weather_auth_state="credentials-requested";
state.bluetooth.companion.weather_requests_received=2;
state.bluetooth.companion.weather_request_transfers=1;
assert(app.buildRows().some(x=>x.heading==="Weather authentication"&&x.body.includes("no credentials supplied")&&x.body.includes("2 weather requests")));
state.bluetooth.companion.weather_activation_state="acknowledged";
state.bluetooth.companion.weather_activation_reply="ack";
state.bluetooth.companion.weather_sync_ready_state="acknowledged";
state.bluetooth.companion.weather_activation_sent=1;
state.bluetooth.companion.weather_activation_acks=1;
state.bluetooth.companion.weather_peer_capabilities_known=true;
state.bluetooth.companion.weather_peer_legacy=true;
state.bluetooth.companion.weather_peer_raw_http=true;
assert(app.buildRows().some(x=>x.heading==="Weather activation"&&x.body.includes("Weather enable acknowledged")&&x.body.includes("1 / 1")));
assert(app.buildRows().some(x=>x.heading==="Watch weather capabilities"&&x.body.includes("FIT")&&x.body.includes("Raw HTTP")));
const resumeRow=weatherRows.find(x=>x.action==="ble_music_resume");
assert(resumeRow&&resumeRow.value===true&&resumeRow.heading==="Resume music after calls");
app.act(resumeRow);assert.deepStrictEqual(calls.at(-1).slice(0,2),["mobile.change",["ble_music_resume",true]]);
const smsResumeRow=weatherRows.find(x=>x.action==="ble_music_resume_sms");
assert(smsResumeRow&&smsResumeRow.value===true&&smsResumeRow.heading==="Resume music after standalone SMS");
app.act(smsResumeRow);assert.deepStrictEqual(calls.at(-1).slice(0,2),["mobile.change",["ble_music_resume_sms",true]]);
state.bluetooth.companion_config.music_resume_sms=true;
state.bluetooth.companion.sms_signal_state="listening";state.bluetooth.companion.sms_signals_received=2;
assert(app.buildRows().some(x=>x.heading==="SMS interruption detection"&&x.body.includes("listening")&&x.body.includes("2")));
state.bluetooth.companion.music_resume_delayed_state="sms-correlated";
state.bluetooth.companion.music_resume_delayed_sms_ms=7732;
state.bluetooth.companion.music_resume_delayed_sms_correlated=1;
assert(app.buildRows().some(x=>x.heading==="Delayed SMS recovery"&&x.body.includes("sms-correlated")&&x.body.includes("7.7 s")));
delete state.bluetooth.companion.music_resume_delayed_state;

delete state.bluetooth.companion_config.music_resume_sms;
state.bluetooth.companion_config.music_resume=true;
state.bluetooth.companion.music_resume_attempted=1;state.bluetooth.companion.music_resume_observed=1;state.bluetooth.companion.music_resume_stable=1;state.bluetooth.companion.music_resume_stability_ms=5100;
assert(app.buildRows().some(x=>x.heading==="Music resumption"&&x.body.includes("1 / 1 / 1")&&x.body.includes("5.1 s")));
assert(app.buildRows().some(x=>x.heading==="Companion services"&&x.body.includes("Music: On")));
delete state.bluetooth.companion_config.music_resume;
const weatherTestRow=weatherRows.find(x=>x.action==="ble_weather_test");
assert(weatherTestRow && weatherTestRow.heading==="Test weather synchronization");
app.act(weatherTestRow);assert.deepStrictEqual(calls.at(-1).slice(0,2),["mobile.change",["ble_weather_test","watch"]]);
state.bluetooth.weather_test={requested_utc_ms:Date.now(),result:"running",phase:"location",location:"sent",fit:"pending"};
assert(!app.buildRows().some(x=>x.action==="ble_weather_test"));
state.bluetooth.weather_test={requested_utc_ms:Date.now(),result:"acknowledged",phase:"finished",location:"acknowledged",fit:"acknowledged",weather_definition_acks:1,weather_data_acks:2};
assert(app.buildRows().some(x=>x.heading==="Last weather synchronization test"&&x.body.includes("display not verified")&&x.body.includes("1 / 2")));
assert(app.buildRows().some(x=>x.action==="ble_weather_test"));
delete state.bluetooth.weather_test;
assert(weatherRows.some(x=>x.action==="ble_weather_disable"));
assert(weatherRows.some(x=>x.action==="ble_calls_disable"));
assert(weatherRows.some(x=>x.action==="ble_music_disable"));
delete state.bluetooth.companion_config;delete state.bluetooth.companion;
let generic=grouped.filter(x=>x.action==="ble_sync");
assert.deepStrictEqual(generic.map(x=>x.value),["watch","bpm"]);
assert(!grouped.some(x=>x.action==="gpx_pull")); // the connected mass-storage device is a watch
assert(grouped.some(x=>x.action==="sync"&&x.value==="usb-watch"));
assert(grouped.some(x=>x.heading==="USB helper version"&&x.body==="0.52.11"));
state.info.usb_attempt={group:"watch",mode:"verify",code:"failed",requested:1798580346,started:1798580350,finished:1798580355,error:"worker-exit",phase:"listing",exit_code:1};
let failedUsb=app.buildRows();
assert(failedUsb.some(x=>x.heading==="Latest USB attempt · USB import process stopped unexpectedly"));
assert(failedUsb.some(x=>x.heading==="Last completed import unchanged"&&x.body.includes("Exit code: 1")));
state.info.usb_attempt={group:"watch",mode:"verify",code:"queued",requested:1798580346};
state.info.usb_pending=true;
assert(app.buildRows().some(x=>x.heading==="Waiting for USB scan"));
assert(!app.buildRows().some(x=>x.action==="verify"));
state.info.usb_attempt={};state.info.usb_pending=false;
delete state.live.helper_build;
assert(app.buildRows().some(x=>x.heading==="Update USB helper"));
assert(!app.buildRows().some(x=>x.action==="verify"));
state.live.helper_build="0.52.11";

let recovery=grouped.find(x=>x.action==="ble_recovery");assert(recovery&&recovery.value==="watch");
app.act(recovery);assert.deepStrictEqual(calls.at(-1).slice(0,2),["mobile.change",["ble_recovery","watch"]]);
assert(grouped.some(x=>x.action==="gpx_ble_tracks"&&x.value==="gps1"));
assert(grouped.some(x=>x.action==="gpx_ble_tracks"&&x.value==="gps2"));
for(const name of ["WATCHES","BLOOD PRESSURE DEVICES","SCALES","HANDHELD GPS · GPX"]){
    const rows=grouped.filter(x=>x.key.startsWith(name+"|"));
    assert(rows.some(x=>x.heading==="USB"));
    assert(rows.some(x=>x.heading.startsWith("Bluetooth")));
}
state.bluetooth.pending=true; assert(!app.buildRows().some(x=>["ble_sync","ble_recovery","gpx_ble_tracks"].includes(x.action)));
state.bluetooth.pending=false; state.de=true;
assert.deepStrictEqual(app.buildRows().filter(x=>x.kind==="group").map(x=>x.heading),["UHREN","BLUTDRUCKMESSGERÄTE","WAAGEN","HAND-GPS · GPX"]);
state.de=false;
// Model reconciliation preserves the actual diagnostic row object while
// progress/status changes and actions above it are removed and reinserted.
let edits=[]; const listModel={items:[],get count(){return this.items.length},
    get(i){return this.items[i]}, remove(i){edits.push("remove");this.items.splice(i,1)},
    insert(i,r){edits.push("insert");this.items.splice(i,0,r)},
    move(from,to,n){edits.push("move");this.items.splice(to,0,...this.items.splice(from,n))},
    setProperty(i,k,v){edits.push("update");this.items[i][k]=v}};
state.info.gpx_ble={online:true,code:"running",mode:"active-catalog",stage:"reading",connection_elapsed:10};
let before=app.buildRows();app.reconcileDeviceRows(listModel,before);
let diagnostic=listModel.items.find(x=>x.rowKey.includes("gps-diagnostics"));
assert(diagnostic);
edits=[];state.info.gpx_ble.connection_elapsed=14;app.reconcileDeviceRows(listModel,app.buildRows());
assert.deepStrictEqual(edits,["update"]);assert(listModel.items.includes(diagnostic));
assert(JSON.parse(diagnostic.rowJson).body.includes("14 s"));
state.info.gpx_ble.code="done";app.reconcileDeviceRows(listModel,app.buildRows());assert(listModel.items.includes(diagnostic));
assert.deepStrictEqual(listModel.items.map(x=>x.rowKey),app.buildRows().map(x=>x.key));
edits=[];app.reconcileDeviceRows(listModel,app.buildRows());assert.equal(edits.length,0);
console.log("Devices group order, transport separation, GPS isolation, stable diagnostic row and unchanged poll checks passed");
// Test the actual viewport-restoration function against a simulated ListView.
// Native layout/gesture validation is still required on the phone.
state.info.gpx_ble={online:true,code:"running",mode:"active-catalog",stage:"reading",connection_elapsed:18};
state.contentRows=app.buildRows();state.deviceRows=listModel;state.u=1;state.ListView={Beginning:0};
app.reconcileDeviceRows(listModel,state.contentRows);
const anchorKey=listModel.items.find(x=>x.rowKey.includes("gps-diagnostics")).rowKey;
const anchorIndex=()=>listModel.items.findIndex(x=>x.rowKey===anchorKey);
state.feed={width:400,height:120,originY:0,moving:false,contentY:anchorIndex()*40+12,
    get contentHeight(){return listModel.count*40+120},
    itemAt(x,y){const i=Math.floor(y/40);return this.itemAtIndex(i)},
    itemAtIndex(i){const row=listModel.items[i];return row?{entry:JSON.parse(row.rowJson),y:i*40}:null},
    forceLayout(){},positionViewAtIndex(i){this.contentY=i*40}};
state.info.gpx_ble.code="done";state.contentRows=app.buildRows();
state.feed.moving=true;edits=[];app.syncDeviceRows();assert.equal(edits.length,0);
state.feed.moving=false;app.syncDeviceRows();
assert.equal(state.feed.contentY,anchorIndex()*40+12);
const savedY=state.feed.contentY;edits=[];app.syncDeviceRows();
assert.equal(savedY,state.feed.contentY);assert.equal(edits.length,0);
console.log("GPS diagnostics viewport offset, movement deferral and heartbeat-only update checks passed");

state.info.ble_last={finished:1,group:"watch",catalog_read:true,total:4,activity_files:1,wellness_files:2,snapshot_files:1,added:3,skipped:0,failed:1,directory_filter_status:0,snapshots_added:0,catalog_types:[{subtype:49,available:2,selected:2,added:2,known:0,failed:0},{subtype:70,available:1,selected:1,added:0,known:0,failed:1},{subtype:99,available:1,selected:0,added:0,known:0,failed:0}]};
assert(!app.buildRows().find(x=>x.heading==="Watch file catalog").body.includes("FIT type 99"));
app.act(app.buildRows().find(x=>x.heading==="Watch file catalog"));
let healthRows=app.buildRows();
assert(healthRows.some(x=>x.heading==="Available FIT files"&&x.body.includes("2 daily health files")&&x.body.includes("1 separate Health Snapshot files")));
assert(healthRows.some(x=>x.heading==="Full catalog request"&&x.body==="Accepted"));
assert(healthRows.some(x=>x.heading==="Watch file catalog"&&x.body.includes("Health Snapshot · 1 available / 0 new / 0 known / 1 rejected")&&x.body.includes("FIT type 99 · 1 available · not selected")));
assert(healthRows.some(x=>x.heading==="Sync health data (active session)"&&x.action==="ble_recovery"));
console.log("Watch health catalog counts, rejected snapshots and active recovery action passed");
Object.assign(state.info.ble_last,{solar_available:50,solar_remaining:18,solar_added:32,solar_known:0,solar_complete:false});
assert(app.buildRows().some(x=>x.heading==="Solar history sync"&&x.body.includes("32/50")&&x.body.includes("18 references still unresolved")));
Object.assign(state.info.ble_last,{solar_remaining:0,solar_added:18,solar_known:32,solar_complete:true});
assert(app.buildRows().some(x=>x.heading==="Solar history sync"&&x.body.includes("50/50")&&x.body.includes("All listed solar references verified")));
console.log("Incomplete and complete solar reference coverage UI passed");

state.info.ble_last={finished:1,group:"watch",helper_build:"0.34.0",catalog_read:true,total:0,added:0,skipped:0,failed:0,error:"no-files",catalog_types:[],catalog_attempts:[{session:"standard",filter:null,status:null,bytes:0,entries:0,fit:0,supported:0},{session:"standard",filter:3,status:0,bytes:16,entries:0,fit:0,supported:0},{session:"standard",filter:0,status:-1,bytes:32,entries:1,fit:0,supported:0,types:[{type:12,subtype:7,count:1}]}]};
app.act(app.buildRows().find(x=>x.heading==="Watch directory attempts"));
let emptyRows=app.buildRows();
let watchAttempts=emptyRows.find(x=>x.heading==="Watch directory attempts");
assert(watchAttempts&&watchAttempts.body.includes("Helper 0.34.0")&&watchAttempts.body.includes("Standard / Original: 0 B")&&watchAttempts.body.includes("Pending [OK]: 16 B")&&watchAttempts.body.includes("12/7×1"));
assert(emptyRows.indexOf(watchAttempts)<emptyRows.findIndex(x=>x.action==="ble_sync"));
assert(emptyRows.some(x=>x.heading==="Watch file catalog"&&x.body.includes("No FIT entries")));
console.log("Watch zero-byte, reserved-only, unsupported type and filter result diagnostics passed");

state.bluetooth.devices.find(x=>x.id==="watch").active_default=true;
state.info.ble_last={finished:1,group:"watch",helper_build:"0.35.0",catalog_read:true,total:14,added:10,skipped:4,failed:0,snapshots_added:1,snapshots_known:0,wellness_added:9,wellness_known:4,catalog_types:[{subtype:49,available:1,selected:1,added:1,known:0,failed:0}],catalog_attempts:[{session:"active",filter:3,status:0,bytes:304,entries:19,fit:18,supported:14}]};
let confirmed=app.buildRows(), sync=confirmed.find(x=>x.action==="ble_sync"&&x.value==="watch"), standard=confirmed.find(x=>x.action==="ble_standard");
assert(sync&&sync.body.includes("Active Garmin session"));
assert(standard&&standard.value==="watch"&&standard.heading==="Sync using standard session");
assert(!confirmed.some(x=>x.action==="ble_recovery"&&x.value==="watch"));
assert(confirmed.findIndex(x=>x.heading==="Last Bluetooth import")<confirmed.indexOf(sync));
assert(confirmed.some(x=>x.heading==="Imported content"&&x.body.includes("1 new snapshots")&&x.body.includes("1 new sleep files")));
app.act(standard);assert.deepStrictEqual(calls.at(-1).slice(0,2),["mobile.change",["ble_standard","watch"]]);
state.bluetooth.pending=true;assert(!app.buildRows().some(x=>x.action==="ble_standard"));
state.bluetooth.pending=false;
// PyOtherSide may omit a null-valued filter property.
state.info.ble_last.catalog_attempts=[{session:"standard",bytes:32,entries:0,fit:0,supported:0}];
assert(app.buildRows().some(x=>x.heading==="Watch directory attempts"&&x.body.includes("Standard / Original: 32 B")));
console.log("Instinct active default, standard compatibility action, import summary placement and null filter label passed");

// Dual catalog results distinguish type-4 references from real activity files.
state.info.ble_last={finished:1,group:"watch",helper_build:"0.36.0",dual_catalog:true,catalog_read:true,total:4,added:1,skipped:3,failed:0,activities_added:0,activities_known:2,snapshots_added:0,snapshots_known:1,wellness_added:1,wellness_known:0,activity_files:3,wellness_files:1,snapshot_files:0,catalog_attempts:[{session:"active",filter:3,status:0,bytes:64,entries:4,fit:4,supported:4,activity_entries:3,activities_added:0,activities_known:2},{session:"standard",purpose:"activity-check",bytes:32,entries:0,fit:0,supported:0,activity_entries:0,activities_added:0,activities_known:0}],catalog_types:[{subtype:4,available:3,selected:3,added:0,known:3,failed:0}]};
let dualRows=app.buildRows();
assert(dualRows.some(x=>x.action==="ble_sync"&&x.body.includes("standard activity check")));
assert(dualRows.some(x=>x.heading==="Imported content"&&x.body.includes("2 known activities")&&x.body.includes("1 known snapshots")));
assert(dualRows.some(x=>x.heading==="Watch directory attempts"&&x.body.includes("Standard / Original: 32 B")&&x.body.includes("3 activity candidates")&&x.body.includes("2 known activities")));
assert(dualRows.some(x=>x.heading==="No new activity imported"&&x.body.includes("0 standard catalog candidates")));
state.info.ble_last.activities_added=1;
assert(!app.buildRows().some(x=>x.heading==="No new activity imported"));
console.log("Dual activity catalogs and actual activity/snapshot result diagnostics passed");

// Physical 0.36.0 result: only health and snapshot FITs, empty Activities.
state.info.ble_last={finished:1,group:"watch",health_only:true,dual_catalog:true,catalog_read:true,total:43,added:2,skipped:39,failed:2,activities_added:0,activities_known:0,snapshots_added:0,snapshots_known:3,wellness_added:2,wellness_known:36,catalog_attempts:[]};
state.page=1;state.selected=null;state.dataSet.rows=[];state.filterName="";
let emptyActivities=app.buildRows();
assert(emptyActivities.some(x=>x.heading==="No recorded activities imported"&&x.body.includes("Verify all Bluetooth files")&&x.action==="devices"));
state.page=2;state.bluetooth.code="health-only";state.bluetooth.model="Instinct 2S Solar";state.bluetooth.group="watch";
state.info.ble_probe_last={finished:1,status:"catalog",catalog_items:3,activity_candidates:2,unknown_items:1,more_pages:true,catalog_status:0};
let probeRows=app.buildRows();
assert(probeRows.some(x=>x.body.includes("Health sync complete")&&x.body.includes("no recorded activities")));
assert(probeRows.some(x=>x.heading==="Newer Bluetooth catalog check"&&x.body.includes("2 activity candidates")&&x.body.includes("more pages available")&&x.body.includes("no activity files downloaded")));
const probeButton=probeRows.find(x=>x.action==="ble_fileaccess_probe"&&x.value==="watch");
assert(probeButton);app.act(probeButton);
assert.deepStrictEqual(calls.at(-1).slice(0,2),["mobile.change",["ble_fileaccess_probe","watch"]]);
state.info.ble_probe_last={finished:1,status:"fileaccess-not-advertised"};
assert(app.buildRows().some(x=>x.heading==="Newer Bluetooth catalog check"&&x.body.includes("did not advertise")));
console.log("Empty activity explanation, health-only status, modern catalog result and probe request passed");
// Recovery metadata is shown without requiring raw FIT contents.
state.info.last={finished:1,group:"watch",recovery_scan:true,added:1,skipped:2,failed:1,activities_added:1,activities_known:2,snapshots_added:0,snapshots_known:0,wellness_added:0,wellness_known:0,catalog_folder_count:1,file_catalog:[{folder:"mass/sda/Garmin/Activity/Archive",total:4,activity_added:1,activity_known:2,failed:1}],issues:[{file:"example-metrics-a.fit",folder:"Garmin/Metrics",code:"unsupported",fit_type:44,fit_bytes:120,fit_integrity:"valid",fit_messages:[0,987],fit_message_count:2}]};
state.info.ble_last={finished:1,group:"watch",recovery_scan:true,catalog_read:true,added:1,skipped:0,failed:1,total:2,inspected_extra:1,activities_added:1,activities_known:0,snapshots_added:0,snapshots_known:0,wellness_added:0,wellness_known:0,catalog_types:[],activity_candidates:[{file:"FIT #3",catalog_type:58,fit_type:4,fit_bytes:100,fit_integrity:"valid",fit_messages:[0,18],kind:"activity",known:false}],issues:[{file:"FIT #2",code:"unsupported",catalog_type:44,fit_type:44,fit_bytes:120,fit_integrity:"valid",fit_messages:[0,998],fit_message_count:2}]};
for(const heading of ["Full USB recovery scan","File detail examples","Activity candidate details"])app.act(app.buildRows().find(x=>x.heading===heading));
const recoveryRows=app.buildRows();
assert(recoveryRows.some(x=>x.heading==="Full USB recovery scan"&&x.body.includes("Garmin/Activity/Archive")&&x.body.includes("3 activities")));
assert(recoveryRows.some(x=>x.heading==="Imported content"&&x.body.includes("2 known activities")));
assert(recoveryRows.some(x=>x.heading==="File detail examples"&&x.body.includes("example-metrics-a.fit")&&x.body.includes("Message IDs: 0, 987")));
assert(recoveryRows.some(x=>x.heading==="Additional FIT investigation"&&x.body.includes("58, 72, 74")));
assert(recoveryRows.some(x=>x.heading==="Activity candidate details"&&x.body.includes("Catalog type 58")&&x.body.includes("FIT type 4")));
console.log("USB recovery catalog and detailed Bluetooth/USB FIT diagnosis checks passed");
// Supplementary files are private and raw stored values require an explicit tap.
state.feed.positionViewAtBeginning=()=>{};
state.dataSet.archive_count=1;
state.dataSet.archive=[{id:"sample",file_type:44,category:"metrics",bytes:447,messages:[{id:241,count:1}]}];
state.info.diagnostics_export={online:true};
const diag=app.buildRows().find(x=>x.action==="diagnostics_export");
assert(diag.body.includes("no FIT values or filenames"));
app.act(diag);
assert.deepStrictEqual(calls.at(-1).slice(0,2),["mobile.request_diagnostics",[]]);
state.diagnosticRequesting=false;
state.diagnosticFeedback={code:"done",file:"openExpress-UT/Diagnostics/test.json"};
assert(app.buildRows().some(x=>x.heading==="Diagnostics saved"&&x.body.includes("test.json")));
app.act(app.buildRows().find(x=>x.action==="fit_archive"));
assert.equal(state.page,10);
app.act(app.buildRows().find(x=>x.action==="fit_archive_open"));
assert.deepStrictEqual(calls.at(-1).slice(0,2),["mobile.archive_detail",["sample"]]);
calls.at(-1)[2]({file_type:44,category:"metrics",bytes:447,messages:[{id:241,count:1}],raw:[{message:241,fields:[[0,42]]}]});
assert(!app.buildRows().some(x=>x.heading==="Message 241"));
app.act(app.buildRows().find(x=>x.action==="fit_raw"));
assert(app.buildRows().some(x=>x.heading==="Message 241"&&x.body.includes("#0: 42")));
app.act(app.buildRows().find(x=>x.action==="devices"));
assert.equal(state.page,2);
console.log("Private supplemental FIT navigation, explicit raw preview, metadata-only diagnostic export routing passed");

// The rolling Health chart keeps the same model row and viewport anchor
// as its time labels advance. A user flick defers model reconciliation.
state.page=4;state.selected=null;state.healthMode="daily";state.healthDay=today;state.currentDay=today;
state.dayStats={date:today,metrics:[],totals:[],solar_six_hours:{
    key:"solar_intensity",en:"Solar intensity",de:"Solarintensität",unit:"%",color:"#e5aa66",
    points:[[0,0],[1,0]],measured:{sample_count:2,mean:0,minimum:0,maximum:0,latest:0},xmax:21600,ticks:[[0,"08:00"],[21600,"14:00"]]
}};
state.healthRows=listModel;
state.contentRows=app.buildRows();
app.reconcileDeviceRows(listModel,state.contentRows);
const solarRow=listModel.items.find(x=>JSON.parse(x.rowJson).heading==="Solar intensity · last 6 hours (%)");
assert(solarRow);
const solarIndex=()=>listModel.items.indexOf(solarRow);
state.feed.contentY=solarIndex()*40+12;
state.dayStats.solar_six_hours.ticks=[[0,"08:01"],[21600,"14:01"]];
state.contentRows=app.buildRows();
state.feed.moving=true; edits=[];app.syncHealthRows();assert.strictEqual(edits.length,0);
state.feed.moving=false;app.syncHealthRows();
assert(listModel.items.includes(solarRow));
assert.strictEqual(state.feed.contentY,solarIndex()*40+12);
assert(JSON.parse(solarRow.rowJson).value.ticks[1][1]==="14:01");
assert.deepStrictEqual(listModel.items.map(x=>x.rowKey),state.contentRows.map(x=>x.key));
console.log("Health chart stable-row refresh and viewport anchor regression passed");

// Search the actual Settings cards in the same display order, preserve actions.
state.page=3;state.selected=null;state.healthDay="";state.de=false;
let settings=app.buildRows();
let filtered=app.filterSearchRows(settings,"  DARK  ");
assert.deepStrictEqual(filtered.map(x=>x.heading),["PREFERENCES","Appearance"]);
assert.strictEqual(filtered[1].action,"dark");
assert.strictEqual(filtered[1].value,!state.dark);
assert.deepStrictEqual(app.filterSearchRows(settings,"   "),settings);
assert(app.filterSearchRows(settings,"impossible-keyword-xyz")[0].heading==="No matching results");
state.de=true;
settings=app.buildRows();
assert(app.filterSearchRows(settings,"EINSTELLUNGEN").some(x=>x.heading==="Sprache"));
assert.strictEqual(app.filterSearchRows(settings,"nichtvorhanden")[0].heading,"Keine passenden Ergebnisse");
assert.strictEqual(app.searchText("Geräte · Straße"),"gerate · strasse");
state.de=false;

// Search live device settings and status rather than just headings.
state.page=2;
state.live={id:"usb-watch",model:"Instinct 2S Solar",transport:"mass",code:"ready",stable:true,helper_build:"0.52.11"};
state.info.usb_pending=false;
state.info.last={finished:1,group:"watch",recovery_scan:true,added:1,skipped:2,failed:1,catalog_folder_count:2,file_catalog:[
    {folder:"Garmin/Activity/Archive",total:4,activity_added:1,activity_known:2,failed:1},
    {folder:"Garmin/Monitor",total:8,activity_added:0,activity_known:0,failed:0}
]};
state.diagnosticExpanded={};
const deviceSearchRows=app.buildRows();
const catalog=deviceSearchRows.find(x=>x.heading==="Full USB recovery scan");
assert(catalog && catalog.searchDetails && !catalog.body.includes("Garmin/Activity/Archive"));
filtered=app.filterSearchRows(deviceSearchRows,"WATCHES usb Activity/Archive");
const catalogMatch=filtered.find(x=>x.key===catalog.key);
assert(catalogMatch && catalogMatch.body.includes("Garmin/Activity/Archive"));
assert(!catalogMatch.body.includes("Garmin/Monitor"));
assert.strictEqual(catalogMatch.action,"diagnostic_expand");
assert.strictEqual(catalogMatch.value,catalog.value);
assert(!catalogMatch.searchDetails);
assert(filtered.some(x=>x.heading==="WATCHES"));
assert(filtered.some(x=>x.heading==="LAST COMPLETED IMPORT"));
assert(!filtered.some(x=>x.heading==="SCALES"));
app.act(catalogMatch);
filtered=app.filterSearchRows(app.buildRows(),"WATCHES usb Activity/Archive");
assert(filtered.find(x=>x.key===catalog.key).body.includes("Garmin/Monitor"));
const syncResult=app.filterSearchRows(app.buildRows(),"WATCHES sync now").find(x=>x.action==="sync");
assert(syncResult && syncResult.value==="usb-watch");
app.act(syncResult);
assert.deepStrictEqual(calls.at(-1).slice(0,2),["mobile.change",["sync","usb-watch"]]);
assert(app.filterSearchRows(app.buildRows(),"USB").some(x=>x.heading==="Garmin USB" || x.heading==="Instinct 2S Solar"));
const blank=app.filterSearchRows(deviceSearchRows,"");
assert.deepStrictEqual(blank.map(x=>x.key),deviceSearchRows.map(x=>x.key));
assert(!blank.some(x=>x.searchDetails));
// Keep current filter when live status changes; no match is a safe, inert row.
state.live={code:"offline"};
filtered=app.filterSearchRows(app.buildRows(),"sync now");
assert(!filtered.some(x=>x.action==="sync"));
let missing=app.filterSearchRows(app.buildRows(),"no-such-card-123");
assert.strictEqual(missing.length,1);assert.strictEqual(missing[0].action,"");
assert.strictEqual(missing[0].key,"search-no-results");

// Independent search fields, clear action and no query outside supported tabs.
Object.assign(state,{deviceSearch:"",settingsSearch:"",archiveSearch:""});
Object.defineProperty(state,"searchVisible",{get(){return [2,3,10].includes(this.page)}});
Object.defineProperty(state,"activeSearch",{get(){return this.page===2?this.deviceSearch:this.page===3?this.settingsSearch:this.page===10?this.archiveSearch:""}});
const deferred=[];
state.Qt.callLater=fn=>deferred.push(fn);
state.feed.cancelFlick=()=>{};
state.feed.positionViewAtBeginning=()=>{};
state.page=2;app.setSearchQuery("solar");assert.strictEqual(state.deviceSearch,"solar");
state.page=3;app.setSearchQuery("language");assert.strictEqual(state.settingsSearch,"language");
state.page=10;app.setSearchQuery("FIT");assert.strictEqual(state.archiveSearch,"FIT");
state.page=2;assert.strictEqual(state.activeSearch,"solar");app.setSearchQuery("");assert.strictEqual(state.deviceSearch,"");
state.page=4;app.setSearchQuery("ignored");assert.strictEqual(state.activeSearch,"");assert.strictEqual(state.settingsSearch,"language");
// Raw FIT fields cannot be discovered by searching until explicitly enabled.
state.page=10;state.archiveSelected={id:"sample",file_type:44,category:"metrics",bytes:447};
state.archiveResult={file_type:44,category:"metrics",bytes:447,messages:[{id:241,count:1}],raw:[{message:241,fields:[[0,42]]}]};
state.archiveRaw=false;
assert(app.filterSearchRows(app.buildRows(),"#0: 42").every(x=>x.heading==="No matching results"));
state.archiveRaw=true;
assert(app.filterSearchRows(app.buildRows(),"#0: 42").some(x=>x.heading==="Message 241"));
// The actual search bar is a fixed sibling of the list, not a list header.
assert(raw.indexOf("id: searchBar")<raw.indexOf("id: feed"));
assert(raw.includes("parent.height-140*u-searchBar.height"));
assert(raw.includes("onTextEdited:win.setSearchQuery(text)"));
console.log("Fixed search: settings, live status, category context, collapsed diagnostics, valid actions, clear, German and raw privacy passed");
