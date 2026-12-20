import test from "node:test";
import assert from "node:assert/strict";
import { restoreLayout, movePanel, resizeColumns, fitWidths, defaultWidths, jumpTargets, togglePanel } from "./review-layout.js";

test("review starts with three columns, and keeps the board first on a phone",()=>{
  const {columns}=restoreLayout(null,false);
  assert.deepEqual(columns[0],["history","moves","recorded"]);
  assert.deepEqual(columns[1].slice(0,3),["board","line0","line1"]);
  assert.deepEqual(columns[2],["position","concepts","heatmap","neurons"]);
  const mobile=restoreLayout({columns},true);
  assert.equal(mobile.columns[0][0],"board");
  assert.equal(mobile.columns.length,1);
});

test("mobile jumps follow rearranged panels and omit hidden or unavailable analysis",()=>{
  const {columns}=restoreLayout(null,true);
  const [stack]=movePanel(movePanel(columns,"neurons",0,"board"),"heatmap",0,"history");
  const available=["board","position","moves","history","heatmap","concepts","neurons"];
  assert.deepEqual(jumpTargets(stack,available,["concepts"]),{
    primary:["board","moves","position","neurons"], more:["heatmap","history"],
  });
  assert.deepEqual(jumpTargets(stack,["board","history","moves"],["moves","history"]),{
    primary:["board"], more:[],
  });
});

test("moving a panel preserves unavailable slots and doesn't change the defaults",()=>{
  const {columns}=restoreLayout(null,false);
  const first=movePanel(columns,"neurons",2,"position");
  assert.equal(first[2][0],"neurons");
  const moved=movePanel(first,"neurons",0,"moves");
  assert.deepEqual(moved[0],["history","neurons","moves","recorded"]);
  const last=movePanel(moved,"neurons",1);
  assert.equal(last[1].at(-1),"neurons");
  assert.deepEqual(restoreLayout(JSON.parse(JSON.stringify({columns:last})),false).columns,last);
  assert.equal(columns[2].at(-1),"neurons");
  assert.deepEqual(last.flat().sort(),columns.flat().sort());
});

test("visibility survives rearranging, sizing and reloading without changing panel order",()=>{
  const initial=restoreLayout(null,false);
  const hidden=togglePanel(togglePanel(initial.hidden,"neurons"),"line1");
  const changed={hidden,columns:movePanel(initial.columns,"moves",2,"neurons"),
    widths:resizeColumns(initial.widths,0,60,1500)};
  const restored=restoreLayout(JSON.parse(JSON.stringify(changed)),false);
  assert.deepEqual(restored,changed);
  assert.deepEqual(restored.columns[2].slice(-2),["moves","neurons"]);
  assert.deepEqual(togglePanel(restored.hidden,"neurons"),["line1"]);
  assert.deepEqual(restoreLayout(null,false).hidden,[]);
  assert.deepEqual(initial.hidden,[]);
});

test("old or invalid visibility preferences cannot hide the board or unknown panels",()=>{
  assert.deepEqual(restoreLayout({hidden:"history"},false).hidden,[]);
  assert.deepEqual(restoreLayout({columns:restoreLayout(null,true).columns},true).hidden,[]);
  const hidden=restoreLayout({hidden:["board","history","history",null,"unknown",["moves"]]},true).hidden;
  assert.deepEqual(hidden,["history"]);
  for(const id of ["board","unknown","__proto__"]) assert.deepEqual(togglePanel(hidden,id),["history"]);
});

test("invalid saved data resets safely and width clamps prevent collapsed columns",()=>{
  const defaults=restoreLayout(null,false);
  assert.deepEqual(restoreLayout({columns:[[],[],[]],widths:[0,0,100]},false),defaults);
  const broken=structuredClone(defaults);
  broken.columns[0][0]="board";
  assert.deepEqual(restoreLayout(broken,false),defaults);
  for(const space of [935,1200,1800]){
    for(const dir of [-1,1]){
      for(const i of [0,1]){
        const widths=resizeColumns(defaultWidths,i,dir*2000,space);
        assert.ok(widths.every(w=>w*space/100>308.99));
        assert.ok(Math.abs(widths.reduce((a,b)=>a+b)-100)<0.001);
        assert.ok(fitWidths(widths,950).every(w=>w*950/100>308.99));
      }
    }
  }
});
