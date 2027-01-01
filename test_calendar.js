// SPDX-License-Identifier: GPL-3.0-or-later
// Run the actual QML date math and Main.qml calendar routing without native Qt.
const assert=require("assert");
const fs=require("fs");
const raw=fs.readFileSync("app/MonthCalendar.qml","utf8");
const logic=raw.slice(raw.indexOf("    function dateKey("),raw.indexOf("    Column {"));
const c=new Function(logic+"\nreturn {dateKey,monthCells,shiftMonth,monthTitle};")();
const leap=c.monthCells("2024-02");
assert.strictEqual(leap.length,42);
assert.strictEqual(leap[0].day,"2024-01-29"); // Monday start
assert.strictEqual(leap.filter(x=>x.inMonth).length,29);
assert.strictEqual(leap.find(x=>x.day==="2024-02-29").number,29);
assert.strictEqual(c.monthCells("2026-02").filter(x=>x.inMonth).length,28);
assert.strictEqual(c.monthCells("2026-03").length,42);
assert.strictEqual(c.monthCells("2026-03").filter(x=>x.inMonth).length,31);
assert.strictEqual(c.shiftMonth("2024-01-31",1),"2024-02-29");
assert.strictEqual(c.shiftMonth("2026-01-31",1),"2026-02-28");
assert.strictEqual(c.shiftMonth("2026-12-31",1),"2027-01-31");
assert.strictEqual(c.shiftMonth("2026-01-15",-1),"2025-12-15");
assert.strictEqual(c.shiftMonth("2026-03-29",1),"2026-04-29");
assert.strictEqual(c.monthTitle("2026-03",true),"März 2026");
assert.strictEqual(c.monthTitle("2026-03",false),"March 2026");
assert.deepStrictEqual(c.monthCells(""),[]);
console.log("Calendar month math passed (leap years, DST-independent dates and year rollover)");

const main=fs.readFileSync("app/Main.qml","utf8");
const functions=main.slice(main.indexOf("    function t("),main.indexOf("    Timer {"));
const day="2026-01-02", other="2026-01-03";
let clockDay=day;
const act=(id,day)=>({id,day,stamp:1767315600,title:id,name_en:"Walking",name_de:"Gehen",metres:1000,seconds:60,up:0});
const a=act("A",day), b=act("B",other);
const snapshot={id:"HSA",day,stamp:1767315600,metrics:[],seconds:120};
const requests=[];
const state={
    page:5,currentDay:day,calendarDay:day,fromCalendar:false,selected:null,stats:{},dayStats:{},dayRequest:0,dayPending:false,
    healthDay:"",healthMode:"daily",de:false,imperial:false,dark:true,errorText:"",
    dataSet:{rows:[a,b],snapshots:[snapshot],calendar_days:{
        [day]:{activities:1,snapshots:1,wellness:true},[other]:{activities:1,snapshots:0,wellness:false}
    },week:[0,0,0],wellness_days:[day],issues:[],notes:[]},
    info:{},pdfRequesting:false,pdfFeedback:{},live:{},bluetooth:{},filterName:"",sportFilters:[""],tabs:["Home","Activities","Devices","Settings","Health","Calendar"],
    feed:{positionViewAtBeginning(){}},
    Qt:{formatDate(){return clockDay},formatDateTime(){return day}},
    py:{call(name,args,cb){requests.push([name,args]);cb({metrics:[],sleep:[],resting:{},hrv_status:{}})}}
};
const app=new Function("state","with(state){"+functions+"\nreturn {buildRows,act,go,loadDay,refreshCurrentDay,refreshVisibleHealth};}")(state);
let rows=app.buildRows();
assert(rows.some(x=>x.kind==="calendar"));
assert.deepStrictEqual(rows.filter(x=>x.action==="open").map(x=>x.value.id),["A"]);
assert.deepStrictEqual(rows.filter(x=>x.action==="open_health").map(x=>x.value.id),["HSA"]);
const daily=rows.find(x=>x.action==="open_daily");
assert.strictEqual(daily.value,day);
app.act(daily);
assert.strictEqual(state.page,4);
assert.strictEqual(state.fromCalendar,true);
assert.strictEqual(state.healthDay,day);
assert.deepStrictEqual(requests[requests.length-1],["mobile.daily_health",[day]]);
assert.strictEqual(app.buildRows()[0].action,"calendar");
app.act(app.buildRows()[0]);
assert.strictEqual(state.page,5);
assert.strictEqual(state.calendarDay,day);
app.act(app.buildRows().find(x=>x.action==="open_health"));
assert.strictEqual(state.page,4);
assert.strictEqual(state.selected.id,"HSA");
assert.strictEqual(state.fromCalendar,true);
app.act(app.buildRows()[0]);
assert.strictEqual(state.page,5);
app.act(app.buildRows().find(x=>x.action==="open"));
assert.strictEqual(state.page,1);
assert.strictEqual(state.fromCalendar,true);
assert.strictEqual(state.selected.id,"A");
app.act(app.buildRows()[0]);
state.calendarDay=other;
rows=app.buildRows();
assert.deepStrictEqual(rows.filter(x=>x.action==="open").map(x=>x.value.id),["B"]);
assert(!rows.some(x=>x.action==="open_health"));
state.calendarDay="2026-01-04";
assert(app.buildRows().some(x=>x.heading==="No recordings for this date"));
app.go(1);
assert.strictEqual(state.fromCalendar,false);
console.log("Calendar selected-date records and activity/snapshot/health return navigation passed");

// Scale-only dates appear in the calendar and open the same daily-health date.
state.page=5;state.calendarDay="2026-01-05";state.currentDay="2026-01-02";state.busy=false;
state.dataSet.scale_days=["2026-01-05"];
state.dataSet.calendar_days["2026-01-05"]={activities:0,snapshots:0,wellness:false,scale:2,scale_values:{weight:80.2,bmi:23.1}};
rows=app.buildRows();
assert(!rows.some(x=>x.heading==="No recordings for this date"));
const scaleDay=rows.find(x=>x.heading==="Body measurements" && x.action==="open_daily");
assert(scaleDay.body.includes("Weight 80.2 kg"));
assert(scaleDay.body.includes("BMI 23.1 kg/m²"));
app.act(scaleDay);
assert.strictEqual(state.healthDay,"2026-01-05");
assert.strictEqual(state.page,4);
app.go(4);
assert(app.buildRows().some(x=>x.value==="2026-01-05" && x.action==="open_daily"));
assert(raw.includes("visible:!!cell.records.scale"));
console.log("Scale-only calendar dates, latest measurement preview and Daily Health navigation passed");

// BP-only date marker and preview (no false activity or scale record).
state.page=5;state.calendarDay="2026-01-06";
state.dataSet.bpm_days=["2026-01-06"];
state.dataSet.calendar_days["2026-01-06"]={activities:0,snapshots:0,wellness:false,bpm:2,bpm_values:{systolic:124,diastolic:82,pulse:65}};
rows=app.buildRows();
assert(!rows.some(x=>x.heading==="No recordings for this date"));
const bpmDay=rows.find(x=>x.heading==="Blood pressure" && x.action==="open_daily");
assert(bpmDay.body.includes("124/82 mmHg"));
assert(bpmDay.body.includes("65 bpm"));
app.act(bpmDay);
assert.strictEqual(state.healthDay,"2026-01-06");
app.go(4);
assert(app.buildRows().some(x=>x.value==="2026-01-06" && x.action==="open_daily"));
assert(raw.includes("visible:!!cell.records.bpm"));
console.log("Blood-pressure-only calendar dates, paired preview and Daily Health navigation passed");

// Local calendar rollover without a data sync or a Today button tap.
// Match the reported case: December 1 stays selected while the device reaches January 1.
state.page=5; state.currentDay="2026-12-31"; state.calendarDay="2026-12-01";
clockDay="2027-01-01";
state.dataSet.calendar_days[clockDay]={wellness:true};
app.refreshCurrentDay();
assert.strictEqual(state.currentDay,clockDay);
assert.strictEqual(state.calendarDay,clockDay);
assert.strictEqual(c.monthTitle(state.calendarDay.slice(0,7),false),"January 2027");
assert.strictEqual(c.monthTitle(state.calendarDay.slice(0,7),true),"Januar 2027");
rows=app.buildRows();
assert(rows.some(x=>x.kind==="hero" && x.heading===clockDay));
assert(rows.some(x=>x.action==="statistics" && x.value===clockDay));
assert(rows.some(x=>x.action==="manual_open" && x.value===clockDay));
assert(rows.some(x=>x.action==="open_daily" && x.value===clockDay));

// Repeated checks on the same day do not override browsing old records.
state.calendarDay="2026-12-17";
app.refreshCurrentDay();
assert.strictEqual(state.calendarDay,"2026-12-17");

// Calendar opened after sleep or after skipping several days.
state.page=0; clockDay="2027-01-05";
app.go(5);
assert.strictEqual(state.calendarDay,"2027-01-05");
assert.strictEqual(state.currentDay,"2027-01-05");

// Regular day, month, leap day, year and local DST date changes.
for(const [before,after] of [
    ["2027-01-05","2027-01-06"],
    ["2027-01-31","2027-02-01"],
    ["2028-02-28","2028-02-29"],
    ["2028-02-29","2028-03-01"],
    ["2027-03-27","2027-03-28"],
    ["2027-10-30","2027-10-31"]
]) {
    state.currentDay=before; state.calendarDay=before; clockDay=after;
    app.refreshCurrentDay();
    assert.strictEqual(state.calendarDay,after);
    assert.strictEqual(state.currentDay,after);
}

// Daily Health now follows Calendar to the new day; do not change manual drafts.
state.fromCalendar=true;
app.loadDay(clockDay);
const previous=clockDay;
clockDay="2027-11-01";
app.refreshCurrentDay();
assert.strictEqual(state.page,4);
assert.strictEqual(state.healthDay,clockDay);
assert.deepStrictEqual(requests.at(-1),["mobile.daily_health",[clockDay]]);
app.loadDay(clockDay,false); // background scan refresh
assert.strictEqual(state.calendarDay,clockDay);
state.page=9;
state.manualDay=previous;
state.manualDraft={date:previous,kind:"pulse"};
clockDay="2027-11-02";
app.refreshCurrentDay();
assert.strictEqual(state.page,9);
assert.strictEqual(state.manualDay,previous);
assert.strictEqual(state.manualDraft.date,previous);
assert.strictEqual(state.calendarDay,clockDay);

// The foreground timer and activation event must actually call the same rollover logic.
assert(main.includes("onTriggered: { win.refreshCurrentDay(); win.poll() }"));
assert(main.includes("win.refreshCurrentDay()\n                win.refreshVisibleHealth()"));
console.log("Calendar midnight rollover passed: heading, grid, selected date and actions, resume, DST dates, leap/year boundaries and draft preservation");

// Health overview and detail: use the same local-date state, not a stale JS clock binding.
state.page=4;state.healthMode="daily";state.healthDay="";state.selected=null;state.fromCalendar=false;
state.currentDay="2027-12-31";clockDay="2028-01-01";
app.refreshCurrentDay();
assert(app.buildRows().some(x=>x.heading==="Today" && x.value==="2028-01-01"));
assert(app.buildRows().some(x=>x.action==="manual_open" && x.value==="2028-01-01"));
app.act(app.buildRows().find(x=>x.heading==="Today"));
assert.strictEqual(state.healthDay,clockDay);
assert(app.buildRows().some(x=>x.heading==="Refresh health data" && x.action==="scan"));
state.ready=true;state.busy=false;state.feed.moving=false;
let count=requests.length;
app.refreshVisibleHealth();
assert.strictEqual(requests.length,count+1);
state.dayPending=true;count=requests.length;
app.refreshVisibleHealth();
assert.strictEqual(requests.length,count);
state.dayPending=false;state.feed.moving=true;
app.refreshVisibleHealth();
assert.strictEqual(requests.length,count);
state.feed.moving=false;

// Historical dates are navigable, do not get replaced by minute ticks.
app.loadDay("2027-11-15");
assert(app.buildRows().some(x=>x.heading==="Today" && x.value===clockDay));
count=requests.length;
app.refreshVisibleHealth();
assert.strictEqual(requests.length,count);

// An old asynchronous health reply must not replace the new day.
const replies=[];
state.py={call(name,args,callback){replies.push({name,args,callback});}};
app.loadDay(clockDay);
clockDay="2028-01-02";
app.refreshCurrentDay();
assert.strictEqual(state.healthDay,clockDay);
assert.strictEqual(state.dayStats.loading,true);
replies[0].callback({date:"2028-01-01",metrics:[]});
assert.strictEqual(state.dayStats.loading,true);
assert.strictEqual(state.dayPending,true);
replies[1].callback({date:clockDay,metrics:[]});
assert.strictEqual(state.dayStats.date,clockDay);
assert.strictEqual(state.dayPending,false);

// Snapshot selection remains untouched at midnight.
state.healthMode="snapshots";state.selected={id:"HSA"};state.healthDay="";
clockDay="2028-01-03";count=replies.length;
app.refreshCurrentDay();
assert.strictEqual(state.selected.id,"HSA");
assert.strictEqual(replies.length,count);
assert(main.includes("onTriggered: win.refreshVisibleHealth()"));
assert(main.includes("win.dailyHealthVisible() ? healthRows : win.contentRows"));
console.log("Health rollover, refresh controls, minute refresh guards and stale-reply protection passed");
