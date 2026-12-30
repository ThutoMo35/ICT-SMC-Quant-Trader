/** Strict projection of the local simulation ledger; no raw receipts or broker authority. */
export const modes=["PAPER_SIMULATION","HISTORICAL_REPLAY","PROSPECTIVE_PAPER","HYBRID_FORWARD"] as const;
type Mode=typeof modes[number];
const scopeStrings=["cohort_id","account_scope","strategy","strategy_version","configuration_id","python_source_sha256","model_version","instrument","venue","timeframe","side","session","regime","setup_type","account_currency","quote_currency"] as const;
type Scope=Record<typeof scopeStrings[number],string>&{evidence_mode:Mode;horizon_bars:number};
type ExitTiming={exit_reason_counts?:{stop_exit:number;target_exit:number;time_exit:number};capped_closed_count?:number;delayed_capped_exit_count?:number;max_observed_holding_seconds?:number|null;max_exit_after_deadline_seconds?:number|null};
type EntrySummary={
 filled_count:number; unsettled_fill_count:number; expired_count:number; cancelled_count:number;
 unknown_count:number; nonfill_reasons:Record<string,number>; fill_rate:number|null;
 median_fill_delay_seconds:number|null; mean_entry_improvement_bps:number|null; mean_fill_spread_bps:number|null;
 mean_realized_r:number|null; max_favorable_excursion_r:number|null; max_adverse_excursion_r:number|null;
};
export type PaperGroup=ExitTiming&{entry_summary?:EntrySummary;scope:Scope;scope_id:string;comparison_id:string;decision_count:number;closed_count:number;unresolved_count:number;wins:number;losses:number;breakeven:number;net_pnl:number|null;gross_pnl:number|null;fixed_cost:number|null;win_rate:number|null;profit_factor:number|null;profit_factor_status:string;expectancy:number|null;first_decision_utc:string;last_decision_utc:string;first_exit_utc:string|null;last_exit_utc:string|null;max_drawdown:null;sharpe:null;sortino:null;calmar:null;path_metrics_reason:string};
export type PaperReport={groups:PaperGroup[];decision_count:number;actual_broker_fill_verified:false;execution_authorized:false;evidence_type:"local_simulation_unattested"};
const finite=(v:unknown):v is number=>typeof v==="number"&&Number.isFinite(v);
const count=(v:unknown):v is number=>finite(v)&&Number.isSafeInteger(v)&&v>=0;
const text=(v:unknown):v is string=>typeof v==="string"&&v.trim().length>0&&v.length<=256;
const hash=(v:unknown):v is string=>typeof v==="string"&&/^[a-f0-9]{64}$/.test(v);
const currency=(v:unknown):v is string=>typeof v==="string"&&/^[A-Za-z0-9]{1,12}$/.test(v)&&!["unknown","unverified"].includes(v.toLowerCase());
const utc=(v:unknown):v is string=>typeof v==="string"&&/^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}(?:\.\d{1,6})?(?:Z|\+00:00)$/.test(v)&&Number.isFinite(Date.parse(v));
const close=(a:number,b:number)=>Math.abs(a-b)<=1e-8+1e-9*Math.max(Math.abs(a),Math.abs(b));
const failure=()=>{throw Error("Invalid paper performance evidence")};
function projectEntries(g:PaperGroup):EntrySummary{
 const e=g.entry_summary;
 if(!e||typeof e!=="object"||Array.isArray(e))return failure();
 const {filled_count:f,unsettled_fill_count:u,expired_count:x,cancelled_count:c,unknown_count:k,
   nonfill_reasons:reasons,fill_rate:rate,median_fill_delay_seconds:delay,mean_entry_improvement_bps:improvement,
   mean_fill_spread_bps:spread,mean_realized_r:net,max_favorable_excursion_r:mfe,max_adverse_excursion_r:mae}=e;
 if(![f,u,x,c,k].every(count)||f!==g.closed_count+u||k+u!==g.unresolved_count||f+x+c+k!==g.decision_count||
    !reasons||typeof reasons!=="object"||Array.isArray(reasons))return failure();
 const pairs=Object.entries(reasons);
 if(pairs.length>64||pairs.some(([name,n])=>!/^[a-z][a-z0-9_]{0,63}$/.test(name)||!count(n)||!n)||
    pairs.reduce((total,[,n])=>total+n,0)!==x+c||(reasons.expiry??0)!==x)return failure();
 if(k>0?rate!==null:!finite(rate)||!close(rate,f/g.decision_count)||rate<0||rate>1)return failure();
 if(f===0?delay!==null||improvement!==null||spread!==null:
     !finite(delay)||delay<=0||!finite(improvement)||(spread!==null&&(!finite(spread)||spread<0)))return failure();
 if(g.closed_count===0?net!==null||mfe!==null||mae!==null:
     !finite(net)||!finite(mfe)||!finite(mae)||mfe<0||mae<0)return failure();
 return {filled_count:f,unsettled_fill_count:u,expired_count:x,cancelled_count:c,unknown_count:k,
   nonfill_reasons:Object.fromEntries(pairs),fill_rate:rate,median_fill_delay_seconds:delay,
   mean_entry_improvement_bps:improvement,mean_fill_spread_bps:spread,mean_realized_r:net,
   max_favorable_excursion_r:mfe,max_adverse_excursion_r:mae};
}
export function comparisonKey(scope:Scope){
 // Deliberately exclude only testing mode. Cohort, configuration, exact
 // source version, model, currency and all other dimensions must match.
 const {evidence_mode:_,...other}=scope;
 return JSON.stringify(Object.entries(other).sort(([a],[b])=>a.localeCompare(b)));
}
export function projectPaperReport(input:unknown):PaperReport{
 if(!input||typeof input!=="object")return failure();
 const d=input as PaperReport;
 if(d.actual_broker_fill_verified!==false||d.execution_authorized!==false||d.evidence_type!=="local_simulation_unattested"||
    !count(d.decision_count)||d.decision_count>20000||!Array.isArray(d.groups)||d.groups.length>256)return failure();
 const seen=new Set<string>(), scopes=new Set<string>(), comparisons=new Map<string,string>(), reverse=new Map<string,string>();
 let total=0;
 const groups=d.groups.map(g=>{
  if(!g||typeof g!=="object"||!g.scope||typeof g.scope!=="object")return failure();
  const s=g.scope;
  if(!modes.includes(s.evidence_mode)||!scopeStrings.every(k=>text(s[k]))||
     !/^paper-[a-f0-9]{24}$/.test(s.account_scope)|| !["buy","sell"].includes(s.side)||
     ![s.configuration_id,s.python_source_sha256,s.model_version,g.scope_id,g.comparison_id].every(hash)||
     ![s.account_currency,s.quote_currency].every(currency)||!count(s.horizon_bars)||s.horizon_bars===0||
     seen.has(g.scope_id))return failure();
  const scope={...Object.fromEntries(scopeStrings.map(k=>[k,s[k]])),evidence_mode:s.evidence_mode,horizon_bars:s.horizon_bars} as Scope;
  const family=comparisonKey(scope), exact=family+"|"+s.evidence_mode;
  if(scopes.has(exact)||(comparisons.has(g.comparison_id)&&comparisons.get(g.comparison_id)!==family)||
      (reverse.has(family)&&reverse.get(family)!==g.comparison_id))return failure();
  seen.add(g.scope_id);scopes.add(exact);comparisons.set(g.comparison_id,family);reverse.set(family,g.comparison_id);
  const entry=Object.hasOwn(g,"entry_summary")?projectEntries(g):undefined;
  if(![g.decision_count,g.closed_count,g.unresolved_count,g.wins,g.losses,g.breakeven].every(count)||
     g.decision_count===0||g.closed_count+g.unresolved_count+(entry?.expired_count??0)+(entry?.cancelled_count??0)!==g.decision_count||
     g.wins+g.losses+g.breakeven!==g.closed_count||
     !utc(g.first_decision_utc)||!utc(g.last_decision_utc)||Date.parse(g.first_decision_utc)>Date.parse(g.last_decision_utc)||
     ![g.max_drawdown,g.sharpe,g.sortino,g.calmar].every(v=>v===null)||
     g.path_metrics_reason!=="continuous reconciled equity path unavailable")return failure();
  if(g.closed_count===0){
   if(![g.net_pnl,g.gross_pnl,g.fixed_cost,g.win_rate,g.expectancy,g.profit_factor,g.first_exit_utc,g.last_exit_utc].every(v=>v===null)||g.profit_factor_status!=="NO_TRADES")return failure();
  }else{
   if(!finite(g.net_pnl)||!finite(g.gross_pnl)||!finite(g.fixed_cost)||g.fixed_cost<0||
      !finite(g.win_rate)||!close(g.win_rate,g.wins/g.closed_count)||!finite(g.expectancy)||!close(g.expectancy,g.net_pnl/g.closed_count)||
      !close(g.net_pnl,g.gross_pnl-g.fixed_cost)||!utc(g.first_exit_utc)||!utc(g.last_exit_utc)||
      Date.parse(g.first_exit_utc)>Date.parse(g.last_exit_utc)||Date.parse(g.first_exit_utc)<Date.parse(g.first_decision_utc))return failure();
   if(g.losses>0?g.profit_factor_status!=="FINITE"||!finite(g.profit_factor)||g.profit_factor<0:
      g.profit_factor!==null||g.profit_factor_status!==(g.wins>0?"NO_LOSSES":"NO_WINS_OR_LOSSES"))return failure();
  }
  // Older backends may omit the optional elapsed-cap projection. If any
  // timing field is supplied, require the complete coherent group.
  const timingKeys=["exit_reason_counts","capped_closed_count","delayed_capped_exit_count","max_observed_holding_seconds","max_exit_after_deadline_seconds"] as const;
  let timing:ExitTiming={};
  if(timingKeys.some(k=>Object.hasOwn(g,k))){
   const c=g.exit_reason_counts,n=g.capped_closed_count,l=g.delayed_capped_exit_count,h=g.max_observed_holding_seconds,d=g.max_exit_after_deadline_seconds;
   if(!timingKeys.every(k=>Object.hasOwn(g,k))||!c||typeof c!=="object"||
      ![c.stop_exit,c.target_exit,c.time_exit].every(count)||c.stop_exit+c.target_exit+c.time_exit!==g.closed_count||
      !count(n)||!count(l)||n>g.closed_count||l>n||c.time_exit>n)return failure();
   if(n===0?(h!==null||d!==null):(!finite(h)||h<=0||!finite(d)||d<0||d>h||(l===0?d!==0:d<=0)))return failure();
   timing={exit_reason_counts:{stop_exit:c.stop_exit,target_exit:c.target_exit,time_exit:c.time_exit},
     capped_closed_count:n,delayed_capped_exit_count:l,max_observed_holding_seconds:h,max_exit_after_deadline_seconds:d};
  }
  total+=g.decision_count;
  return {...timing,...(entry?{entry_summary:entry}:{}),scope,scope_id:g.scope_id,comparison_id:g.comparison_id,decision_count:g.decision_count,closed_count:g.closed_count,
    unresolved_count:g.unresolved_count,wins:g.wins,losses:g.losses,breakeven:g.breakeven,net_pnl:g.net_pnl,gross_pnl:g.gross_pnl,
    fixed_cost:g.fixed_cost,win_rate:g.win_rate,profit_factor:g.profit_factor,profit_factor_status:g.profit_factor_status,
    expectancy:g.expectancy,first_decision_utc:g.first_decision_utc,last_decision_utc:g.last_decision_utc,
    first_exit_utc:g.first_exit_utc,last_exit_utc:g.last_exit_utc,max_drawdown:null,sharpe:null,sortino:null,calmar:null,
    path_metrics_reason:g.path_metrics_reason} satisfies PaperGroup;
 });
 if(total!==d.decision_count)return failure();
 return {groups,decision_count:total,actual_broker_fill_verified:false,execution_authorized:false,evidence_type:"local_simulation_unattested"};
}
