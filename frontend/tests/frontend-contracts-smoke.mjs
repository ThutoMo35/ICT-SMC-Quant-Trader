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
