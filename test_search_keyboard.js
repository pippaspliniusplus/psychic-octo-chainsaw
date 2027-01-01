// SPDX-License-Identifier: GPL-3.0-or-later
// Exercise the actual QML search keyboard lifecycle JavaScript with mock
// focus signals, input method and timer. No Lomiri compositor is available here.
const assert=require("assert"),fs=require("fs");
const raw=fs.readFileSync("app/Main.qml","utf8");
const logic=raw.slice(raw.indexOf("    function searchFocusChanged("), raw.indexOf("    function present("));
assert(logic.includes("function finishSearchKeyboardDismissal"));
function fixture(query="",page=2) {
    const calls=[];
    let active=false, app;
    const searchInput={text:query,
        get activeFocus(){return active},
        get focus(){return active},
        set focus(v){if(active!==v){active=v;app.searchFocusChanged(v)}}
    };
    const timer={running:false,restart(){this.running=true;calls.push("restart")},stop(){this.running=false;calls.push("stop")}};
    const state={page,searchKeyboardOwned:false,searchKeyboardDismissPending:false,
        get searchVisible(){return [2,3,10].includes(this.page)},
        searchInput,searchKeyboardRetry:timer,
        searchFocusSink:{forceActiveFocus(){calls.push("sink")}},
        Qt:{ApplicationActive:1,application:{state:1},inputMethod:{hide(){calls.push("hide")}}}
    };
    app=new Function("state","with(state){"+logic+"\nreturn {searchFocusChanged,dismissSearchKeyboard,finishSearchKeyboardDismissal};}")(state);
    return {state,app,calls,searchInput,timer,
        hides:()=>calls.filter(x=>x==="hide").length,
        tap:()=>{searchInput.focus=true},
        blur:()=>{searchInput.focus=false},
        rotate:()=>app.dismissSearchKeyboard(),
        retry:()=>{timer.running=false;app.finishSearchKeyboardDismissal()}
    };
}
// Nothing should hide an unrelated keyboard when search does not own it.
let f=fixture();f.rotate();assert.strictEqual(f.hides(),0);
f.state.page=9;f.rotate();assert.strictEqual(f.hides(),0);
// The reported sequence: empty search tapped, rotate, focus released,
// immediate hide, delayed hide after compositor settles.
for(const page of [2,3,10]){
    f=fixture("",page);f.tap();assert(f.state.searchKeyboardOwned);
    f.rotate();assert(!f.searchInput.activeFocus);assert(!f.state.searchKeyboardOwned);
    assert(f.calls.includes("sink"));assert.strictEqual(f.hides(),1);
    assert(f.timer.running && f.state.searchKeyboardDismissPending);
    f.retry();assert.strictEqual(f.hides(),2);assert(!f.state.searchKeyboardDismissPending);
    assert.strictEqual(f.searchInput.text,"");
}
// A populated search stays intact; rotating again or width events may
// restart the hide timer but must not reset the query.
f=fixture("solar");f.tap();f.rotate();f.rotate();f.retry();
assert.strictEqual(f.searchInput.text,"solar");assert.strictEqual(f.hides(),3);
// Some shells remove active focus before announcing orientation.
f=fixture();f.tap();f.blur();assert.strictEqual(f.hides(),1);f.rotate();
assert(f.timer.running);f.retry();assert.strictEqual(f.hides(),3);
// An intentional new search cancels a stale delayed hide.
f=fixture("Garmin");f.tap();f.rotate();f.tap();
assert(f.searchInput.activeFocus && f.state.searchKeyboardOwned);
assert(!f.timer.running && !f.state.searchKeyboardDismissPending);
f.retry();assert.strictEqual(f.hides(),1);assert.strictEqual(f.searchInput.text,"Garmin");
// A non-search page entered while a retry is pending is not affected.
f=fixture();f.tap();f.rotate();f.state.page=9;f.rotate();f.retry();
assert.strictEqual(f.hides(),1);assert(!f.state.searchKeyboardDismissPending);
// Backgrounding or rotation may deactivate the window; retain pending retry
// without hiding a different application's keyboard, then handle on resume.
f=fixture();f.tap();f.state.Qt.application.state=0;f.rotate();f.retry();
assert.strictEqual(f.hides(),1);assert(f.state.searchKeyboardDismissPending);
f.state.Qt.application.state=1;f.retry();assert.strictEqual(f.hides(),2);
// Verify the actual QML wiring, including no height-driven dismissal (OSK
// appearance can resize the viewport height).
const root=raw.slice(0,raw.indexOf("    property var dataSet"));
assert(root.includes("import QtQuick.Window 2.12"));
assert(root.includes("Screen.orientationUpdateMask:") && root.includes("Qt.InvertedLandscapeOrientation"));
assert(root.includes("onSearchScreenOrientationChanged: dismissSearchKeyboard()"));
assert(root.includes("onWidthChanged: dismissSearchKeyboard()"));
assert(!root.includes("onHeightChanged:"));
assert(root.includes("onPageChanged: dismissSearchKeyboard()"));
assert(raw.includes("onActiveFocusChanged:win.searchFocusChanged(activeFocus)"));
assert(raw.includes("onAccepted:win.dismissSearchKeyboard()"));
assert(raw.includes("onTriggered: win.finishSearchKeyboardDismissal()"));
assert(raw.includes("win.finishSearchKeyboardDismissal()\n                win.refreshCurrentDay()"));
assert(raw.includes("Qt.application.state===Qt.ApplicationHidden ||"));
assert(raw.includes("Qt.application.state===Qt.ApplicationSuspended) {\n                win.dismissSearchKeyboard()"));
console.log("Search keyboard: rotate both ways, empty/typed query, focus loss, delayed hide, retap, page switch and resume passed (mocked UI lifecycle)");
