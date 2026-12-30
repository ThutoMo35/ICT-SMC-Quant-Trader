"use client";
import {useCallback,useEffect,useRef,useState} from "react";
import {projectPaperReport,type PaperReport} from "@/lib/paper-performance";
const labels={PAPER_SIMULATION:"Paper simulation",HISTORICAL_REPLAY:"Historical replay",PROSPECTIVE_PAPER:"Prospective paper",HYBRID_FORWARD:"Hybrid forward"};
const fmt=(v:number|null)=>v===null?"Unavailable":v.toFixed(2);
export default function PaperPerformancePanel(){
 const [report,setReport]=useState<PaperReport|null>(null),[error,setError]=useState(""),[loading,setLoading]=useState(false);
 const request=useRef<AbortController|null>(null);
 const load=useCallback(async()=>{
  request.current?.abort();
  const c=new AbortController();request.current=c;setLoading(true);setError("");setReport(null);
  try{
   const r=await fetch("/api/telemetry/paper-performance",{cache:"no-store",signal:AbortSignal.any([c.signal,AbortSignal.timeout(11000)])});
   const d=await r.json();if(!r.ok)throw Error(d.error??"Paper evidence unavailable");
   const validated=projectPaperReport(d);
   if(!c.signal.aborted)setReport(validated);
  }catch(e){if(!c.signal.aborted)setError(e instanceof Error?e.message:"Paper evidence unavailable")}
  finally{if(request.current===c){request.current=null;setLoading(false)}}
 },[]);
 useEffect(()=>{void load();return()=>{request.current?.abort();request.current=null}},[load]);
 const families=new Map<string,PaperReport["groups"]>();
 for(const g of report?.groups??[]){const group=families.get(g.comparison_id)??[];group.push(g);families.set(g.comparison_id,group);}
 return <section aria-label="Persistent paper performance">
  <h3>Persistent paper performance</h3>
  <p>Local simulation evidence only, not verified broker fills. Decision receipts without a settled outcome are unresolved, not losses or open positions. No execution authority.</p>
  <button type="button" onClick={()=>void load()} disabled={loading}>Refresh paper scorecards</button>
  {loading&&<p role="status">Loading paper scorecards…</p>}
  {error&&<p role="alert">{error}</p>}
  {report&&report.decision_count===0&&<p>No recorded paper decisions. Profitability unavailable.</p>}
  {report&&report.decision_count>0&&<>
   <p>{report.decision_count} recorded decisions across {report.groups.length} exact scopes. Matching compares only identical declared cohorts and all other scope dimensions, without pooling results or implying independent periods.</p>
   {[...families.entries()].map(([id,groups])=>{const s=groups[0].scope;
    return <section key={id} aria-label={"Paper cohort "+s.cohort_id}>
     <h4>{s.instrument} · {s.strategy} · {s.cohort_id}</h4>
     <p>{s.venue} · {s.timeframe} · {s.side} · {s.session} · {s.regime} · {s.setup_type} · {s.horizon_bars} bar forecast · {s.account_currency}/{s.quote_currency}</p>
     <p>Strategy version: {s.strategy_version} · Account: {s.account_scope}</p>
     <details><summary>Exact model and configuration identity</summary><dl><dt>Model version digest</dt><dd>{s.model_version}</dd><dt>Configuration digest</dt><dd>{s.configuration_id}</dd><dt>Python source digest</dt><dd>{s.python_source_sha256}</dd></dl></details>
     <p>{groups.length>1?"Matched declared scope across modes; different observed time windows are shown separately.":"No matching declared scope in another testing mode."}</p>
     {groups.map(g=><section key={g.scope_id} aria-label={labels[g.scope.evidence_mode]}>
      <h5>{labels[g.scope.evidence_mode]}</h5>
      <p>Decisions (UTC receipts): {g.first_decision_utc} to {g.last_decision_utc} · Exits: {g.first_exit_utc??"Unavailable"} to {g.last_exit_utc??"Unavailable"}</p>
      <dl><dt>Recorded decisions / closed / unresolved</dt><dd>{g.decision_count} / {g.closed_count} / {g.unresolved_count}</dd>
       <dt>Wins / losses / breakeven</dt><dd>{g.wins} / {g.losses} / {g.breakeven}</dd>
       {g.exit_reason_counts&&<><dt>Stop / target / time exits</dt><dd>{g.exit_reason_counts.stop_exit} / {g.exit_reason_counts.target_exit} / {g.exit_reason_counts.time_exit}</dd>
        <dt>Capped closed / delayed exits</dt><dd>{g.capped_closed_count} / {g.delayed_capped_exit_count}</dd>
        <dt>Maximum observed capped hold</dt><dd>{g.max_observed_holding_seconds==null?"Unavailable":g.max_observed_holding_seconds.toFixed(2)+" s"}</dd>
        <dt>Maximum deadline delay</dt><dd>{g.max_exit_after_deadline_seconds==null?"Unavailable":g.max_exit_after_deadline_seconds.toFixed(2)+" s"}</dd></>}

       <dt>Win rate</dt><dd>{g.win_rate===null?"Unavailable":(g.win_rate*100).toFixed(2)+"%"}</dd>
       <dt>Simulated gross P&L</dt><dd>{fmt(g.gross_pnl)} {s.account_currency}</dd>
       <dt>Reported fixed round-trip cost</dt><dd>{fmt(g.fixed_cost)} {s.account_currency}</dd>
       <dt>Simulated net P&L</dt><dd>{fmt(g.net_pnl)} {s.account_currency}</dd>
       <dt>Profit factor</dt><dd>{g.profit_factor===null?g.profit_factor_status==="NO_LOSSES"?"Undefined: no losing episodes":g.profit_factor_status==="NO_WINS_OR_LOSSES"?"Undefined: no wins or losses":"Unavailable: no closed episodes":fmt(g.profit_factor)}</dd>
       <dt>Net expectancy per episode</dt><dd>{fmt(g.expectancy)} {s.account_currency}</dd>
      </dl>
     </section>)}
    </section>})}
   <p>Drawdown, annualized Sharpe, Sortino, Calmar, Kelly and account return are unavailable without a reconciled continuous equity path or adequate independent evidence. No automatic promotion of strategies.</p>
  </>}
 </section>
}
