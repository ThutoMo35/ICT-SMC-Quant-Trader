import test from "node:test";
import assert from "node:assert/strict";
import {invalidateRequestEpoch} from "../lib/request-epoch.ts";
import {comparisonKey} from "../lib/paper-performance.ts";
import {traceEventKey,traceIdsForRoster} from "../lib/trace-event.mjs";

test("cleanup invalidates newest in-flight generation",()=>{
  const epoch={current:1};
  const prior=++epoch.current;
  const newest=++epoch.current;
  invalidateRequestEpoch(epoch);
  assert.notEqual(epoch.current,prior);
  assert.notEqual(epoch.current,newest);
  const next=++epoch.current;
  assert.equal(next,5);
  assert.equal(epoch.current,next);
});

test("comparison excludes testing mode only, regardless of property order",()=>{
  const scope={cohort_id:"frozen",configuration_id:"config",account_currency:"USD",evidence_mode:"PAPER_SIMULATION",instrument:"XAUUSD",horizon_bars:2};
  const expected=JSON.stringify(Object.entries(scope).filter(([k])=>k!=="evidence_mode").sort(([a],[b])=>a.localeCompare(b)));
  assert.equal(comparisonKey(scope),expected);
  const newMode={...Object.fromEntries(Object.entries(scope).reverse()),evidence_mode:"HYBRID_FORWARD"};
  assert.equal(comparisonKey(newMode),expected);
  for(const [field,value] of [["cohort_id","other"],["configuration_id","new"],["account_currency","EUR"],["instrument","BTCUSD"],["horizon_bars",3]]){
    assert.notEqual(comparisonKey({...scope,[field]:value}),expected);
  }
});

test("trace deduplicates identical polling payloads, updates on changed helper or event",()=>{
  const trace={n:"job:completed",trace:[{helper:"run_node3"},{helper:"unknown"}]};
  const key=traceEventKey(trace);
  assert.equal(traceEventKey(JSON.parse(JSON.stringify(trace))),key);
  assert.notEqual(traceEventKey({...trace,trace:[{helper:"node4"}]}),key);
  assert.notEqual(traceEventKey({...trace,n:"job:running"}),key);
  assert.deepEqual(traceIdsForRoster(key,[["node3","Execution"],["node4","Portfolio"]]),["node3"]);
  assert.deepEqual(traceIdsForRoster(key,[["node4","Portfolio"]]),[]);
  assert.equal(traceEventKey(null),null);
});

import {advanceAnchoredFlock,createAnchoredFlock,FLOCK_LIMITS} from "../lib/anchored-flock.mjs";
const nodes=Array.from({length:19},(_,i)=>({x:340+235*Math.cos(i*2*Math.PI/19),y:240+185*Math.sin(i*2*Math.PI/19)}));
test("anchored flock is capped, deterministic, finite, local and bounded through long frame gaps",()=>{
 const initial=createAnchoredFlock(nodes,340,240);
 assert.equal(initial.length,12);
 assert.deepEqual(initial,createAnchoredFlock(nodes,340,240));
 assert.equal(createAnchoredFlock([],340,240).length,0);
 assert.equal(createAnchoredFlock(nodes.slice(0,1),340,240).length,4);
 let a=initial;
 for(let i=0;i<1000;i++){
  const state={active:true,phase:i/30,pointer:{x:initial[0].x+30,y:initial[0].y}};
  a=advanceAnchoredFlock(a,i===500?900:1/60,state);
  for(const p of a){
   assert.ok([p.x,p.y,p.vx,p.vy].every(Number.isFinite));
   assert.ok(Math.hypot(p.x-p.homeX,p.y-p.homeY)<=FLOCK_LIMITS.maxOffset+1e-9);
   assert.ok(Math.hypot(p.vx,p.vy)<=FLOCK_LIMITS.maxSpeed+1e-9);
  }
 }
 assert.notDeepEqual(a,initial);
 assert.deepEqual(advanceAnchoredFlock(initial,100,{active:true}),advanceAnchoredFlock(initial,FLOCK_LIMITS.maxDt,{active:true}));
 assert.deepEqual(advanceAnchoredFlock(initial,NaN,{active:true}),initial);
 for(let i=0;i<600;i++)a=advanceAnchoredFlock(a,1/60);
 assert.deepEqual(a,initial,"idle flock must settle into its original positions");
});
test("neighbor separation, alignment and cohesion steer locally; pointer is a visual input",()=>{
 const agent=(x,vx,group=0)=>({group,x,y:0,homeX:x,homeY:0,vx,vy:0});
 const run=(a,b)=>advanceAnchoredFlock([a,b],.05,{pointer:{x:1000,y:0}})[0];
 assert.ok(run(agent(0,0),agent(3,0)).vx<0,"near neighbor repels");
 assert.ok(run(agent(0,0),agent(15,0)).vx>0,"local cohesion attracts");
 assert.ok(run(agent(0,0),agent(15,6)).vx>run(agent(0,0),agent(15,0)).vx,"alignment follows velocity");
 assert.equal(run(agent(0,0),agent(3,6,1)).vx,0,"other clusters do not steer this particle");
 assert.equal(run(agent(0,0),agent(40,6)).vx,0,"outside neighbor radius");
 assert.ok(advanceAnchoredFlock([agent(0,0)],.05,{pointer:{x:20,y:0}})[0].vx>0);
});

test("idle flock returns inside the existing eight-second bound even at a constrained 2.5fps",()=>{
 const initial=createAnchoredFlock(nodes,340,240);
 let a=initial;
 for(let i=0;i<180;i++)a=advanceAnchoredFlock(a,1/60,{pointer:{x:initial[0].x+35,y:initial[0].y}});
 assert.notDeepEqual(a,initial);
 assert.deepEqual(advanceAnchoredFlock(a,900),advanceAnchoredFlock(a,FLOCK_LIMITS.maxReturnDt));
 assert.deepEqual(advanceAnchoredFlock(a,NaN),a);
 for(let i=0;i<20;i++){
  const previous=a;
  a=advanceAnchoredFlock(a,.4);
  for(let j=0;j<a.length;j++){
   const p=a[j];
   assert.ok(Math.hypot(p.x-p.homeX,p.y-p.homeY)<=FLOCK_LIMITS.maxOffset+1e-9);
   assert.ok(Math.hypot(p.vx,p.vy)<=FLOCK_LIMITS.maxSpeed+1e-9);
   assert.ok(Math.hypot(p.x-previous[j].x,p.y-previous[j].y)<=FLOCK_LIMITS.maxSpeed*.4+.08);
  }
 }
 assert.deepEqual(a,initial,"discarded idle wall time leaves the return incomplete");
});

import {narrowestViewportWidth,orbRenderDpr,orbScale,ORB_STAGE_PX,ORB_MAX_BUFFER_PX} from "../lib/orb-render-budget.ts";
test("decorative orb uses transformed physical pixel demand within the workstation budget",()=>{
  const pixels=(s,d)=>orbRenderDpr(s,d)*ORB_STAGE_PX;
  assert.equal(pixels(.3,1),270);
  assert.equal(pixels(.3,2),540);
  assert.equal(pixels(.3,3),810);
  assert.equal(pixels(.4,3),ORB_MAX_BUFFER_PX);
  assert.equal(pixels(.5,1),450);
  assert.equal(pixels(.5,2),ORB_MAX_BUFFER_PX);
  for(const s of [0,-1,NaN,Infinity,.001,.1,.3,.62,1.6,100])for(const d of [0,-1,NaN,Infinity,.5,1,2,3,100]){
    const side=pixels(s,d);
    assert.ok(side>=90&&side<=ORB_MAX_BUFFER_PX&&Number.isFinite(side));
  }
  assert.equal(pixels(.5,NaN),450);
  assert.ok(orbScale(900,900,640)<orbScale(900,900,1440));
});
test("decorative orb chooses the narrowest viewport signal under emulation",()=>{
  assert.equal(narrowestViewportWidth([873,873,640,640]),640);
  assert.ok(orbScale(900,900,narrowestViewportWidth([873,873,640,640]))<orbScale(900,900,1440));
});
