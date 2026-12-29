/** Validate and project paper evaluation counts, not trade returns. */
import {modes} from "@/lib/paper-performance";
type Mode=typeof modes[number];
const scopeFields=["cohort_id","account_scope","instrument","venue","timeframe","strategy","strategy_version","coverage_policy_id","side","session","regime","account_currency","quote_currency"] as const;
type Scope=Record<typeof scopeFields[number],string>&{evidence_mode:Mode;horizon_bars:number};
const countFields=["attempt_count","scan_attempts","scans_with_candidates","observed_empty_scans","scans_skipped","forecast_attempts","empty_forecasts","validated_forecasts","forecasts_skipped","accepted_intents","risk_rejections"] as const;
type Counts=Record<typeof countFields[number],number>;
const statuses=["abstain","stale_bars","market_diagnostic_block","blocked_dynamic_fx_settlement","risk_rejected","paper_pending"] as const;
type Status=typeof statuses[number];
type CountMap=Record<string,number>;
export type CoverageGroup=Counts&{scope:Scope;first_decision_utc:string;last_decision_utc:string;accepted_attempt_fraction:number;status_counts:CountMap;reason_counts:CountMap};
export type CoverageReport={groups:CoverageGroup[];attempt_count:number;accepted_decisions_without_cycle_receipt:number;evidence_basis:"completed_paper_runtime_evaluations_only";independent_opportunities_verified:false;missed_opportunity_profit:null;execution_authorized:false};
const count=(v:unknown):v is number=>typeof v==="number"&&Number.isSafeInteger(v)&&v>=0;
const text=(v:unknown):v is string=>typeof v==="string"&&v.trim().length>0&&v.length<=256;
const currency=(v:unknown)=>typeof v==="string"&&/^[A-Za-z0-9]{1,12}$/.test(v)&&!["unknown","unverified"].includes(v.toLowerCase());
const utc=(v:unknown):v is string=>typeof v==="string"&&/^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}(?:\.\d{1,6})?(?:Z|\+00:00)$/.test(v)&&Number.isFinite(Date.parse(v));
const fail=():never=>{throw Error("Invalid paper decision coverage")};
const sum=(map:CountMap)=>Object.values(map).reduce((a,b)=>a+b,0);
function countMap(value:unknown,allowed?:readonly string[]):CountMap{
 if(!value||typeof value!=="object"||Array.isArray(value))return fail();
 const entries=Object.entries(value);
 if(entries.length>256||entries.some(([k,v])=>!/^[A-Za-z0-9_-]{1,128}$/.test(k)||["__proto__","constructor","prototype"].includes(k)||
    (allowed&&!allowed.includes(k))||!count(v)||v===0||v>20000))return fail();
 return Object.fromEntries(entries);
}
const n=(map:CountMap,k:string)=>Object.prototype.hasOwnProperty.call(map,k)?map[k]:0;
export function coverageScopeKey(s:Scope){return JSON.stringify(Object.entries(s).sort(([a],[b])=>a.localeCompare(b)))}
export function projectCoverage(input:unknown):CoverageReport{
 if(!input||typeof input!=="object")return fail();
 const d=input as CoverageReport;
 if(d.evidence_basis!=="completed_paper_runtime_evaluations_only"||d.independent_opportunities_verified!==false||
    d.missed_opportunity_profit!==null||d.execution_authorized!==false||!count(d.attempt_count)||d.attempt_count>20000||
    !count(d.accepted_decisions_without_cycle_receipt)||!Array.isArray(d.groups)||d.groups.length>256)return fail();
 const seen=new Set<string>();let total=0;
 const groups=d.groups.map(g=>{
  if(!g||typeof g!=="object"||!g.scope||typeof g.scope!=="object")return fail();
  const s=g.scope;
  if(!modes.includes(s.evidence_mode)||!scopeFields.every(k=>text(s[k]))||
     !/^paper-[a-f0-9]{24}$/.test(s.account_scope)||!/^[a-f0-9]{64}$/.test(s.coverage_policy_id)||
     !["buy","sell"].includes(s.side)||!["m15","15m"].includes(s.timeframe.toLowerCase())||
     ![s.account_currency,s.quote_currency].every(currency)||!count(s.horizon_bars)||s.horizon_bars===0)return fail();
  const scope={...Object.fromEntries(scopeFields.map(k=>[k,s[k]])),evidence_mode:s.evidence_mode,horizon_bars:s.horizon_bars} as Scope;
  const key=coverageScopeKey(scope);
  if(seen.has(key))return fail();
  seen.add(key);
  if(!countFields.every(k=>count(g[k])&&g[k]<=20000)||g.attempt_count===0||
     g.scan_attempts+g.scans_skipped!==g.attempt_count||g.scans_with_candidates+g.observed_empty_scans!==g.scan_attempts||
     g.forecast_attempts+g.forecasts_skipped!==g.attempt_count||g.forecast_attempts>g.scans_with_candidates||
     g.empty_forecasts+g.validated_forecasts>g.forecast_attempts||g.accepted_intents+g.risk_rejections>g.validated_forecasts||
     typeof g.accepted_attempt_fraction!=="number"||!Number.isFinite(g.accepted_attempt_fraction)||
     Math.abs(g.accepted_attempt_fraction-g.accepted_intents/g.attempt_count)>1e-12||
     !utc(g.first_decision_utc)||!utc(g.last_decision_utc)||Date.parse(g.first_decision_utc)>Date.parse(g.last_decision_utc))return fail();
  const status_counts=countMap(g.status_counts,statuses),reason_counts=countMap(g.reason_counts);
  if(sum(status_counts)!==g.attempt_count||sum(reason_counts)!==g.attempt_count||
     n(status_counts,"paper_pending")!==g.accepted_intents||n(status_counts,"risk_rejected")!==g.risk_rejections||
     n(reason_counts,"reserved_in_simulation")!==g.accepted_intents||n(reason_counts,"reservation_rejected")!==g.risk_rejections||
     n(reason_counts,"no_setup")!==g.observed_empty_scans||n(reason_counts,"no_forecast")!==g.empty_forecasts)return fail();
  total+=g.attempt_count;
  return {...Object.fromEntries(countFields.map(k=>[k,g[k]])) as Counts,scope,
    first_decision_utc:g.first_decision_utc,last_decision_utc:g.last_decision_utc,
    accepted_attempt_fraction:g.accepted_attempt_fraction,status_counts,reason_counts};
 });
 if(total!==d.attempt_count)return fail();
 return {groups,attempt_count:total,accepted_decisions_without_cycle_receipt:d.accepted_decisions_without_cycle_receipt,
   evidence_basis:"completed_paper_runtime_evaluations_only",independent_opportunities_verified:false,missed_opportunity_profit:null,execution_authorized:false};
}
