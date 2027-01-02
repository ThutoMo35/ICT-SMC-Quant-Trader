"use client";
import {useCallback,useEffect,useRef,useState} from "react";
import {coverageScopeKey,projectCoverage,type CoverageReport} from "@/lib/paper-coverage";
const labels={PAPER_SIMULATION:"Paper simulation",HISTORICAL_REPLAY:"Historical replay",PROSPECTIVE_PAPER:"Prospective paper",HYBRID_FORWARD:"Hybrid forward"};
const reasonLabels:Record<string,string>={no_setup:"Observed scan: no setup",no_forecast:"Forecast returned no models",forecast_error:"Forecast adapter failed",stale_bars:"Stale completed bars",reservation_rejected:"Independent risk rejected entry",reserved_in_simulation:"Accepted simulated intent",top_down_not_aligned:"Higher timeframes not aligned",precision_entry_unqualified:"Precision entry not qualified",session_affinity_unqualified:"Session not qualified",paper_decision_persistence_failed:"Decision persistence unavailable"};
const statusLabels:Record<string,string>={abstain:"Abstained",stale_bars:"Stale bars",market_diagnostic_block:"Market diagnostic block",blocked_dynamic_fx_settlement:"Dynamic FX blocked",risk_rejected:"Risk rejected",paper_pending:"Accepted simulated intent"};
export default function PaperCoveragePanel(){
 const [report,setReport]=useState<CoverageReport|null>(null),[error,setError]=useState(""),[loading,setLoading]=useState(false);
 const active=useRef<AbortController|null>(null);
 const load=useCallback(async()=>{
  active.current?.abort();
  const c=new AbortController();active.current=c;
  setLoading(true);setError("");setReport(null);
  try{
   const r=await fetch("/api/telemetry/paper-coverage",{cache:"no-store",signal:AbortSignal.any([c.signal,AbortSignal.timeout(11000)])});
   const d=await r.json();if(!r.ok)throw Error(d.error??"Paper coverage unavailable");
   const validated=projectCoverage(d);
   if(!c.signal.aborted)setReport(validated);
  }catch(e){if(!c.signal.aborted)setError(e instanceof Error?e.message:"Paper coverage unavailable")}
  finally{if(active.current===c){active.current=null;setLoading(false)}}
 },[]);
 useEffect(()=>{void load();return()=>{active.current?.abort();active.current=null}},[load]);
 return <section aria-label="Paper decision coverage">
  <h3>Paper decision coverage</h3>
  <p>Counts of completed recorded runtime evaluations, not independent opportunities or trades. Skipped gates remain unknown. No missed-profit estimate, broker fills or execution authority.</p>
  <button type="button" onClick={()=>void load()} disabled={loading}>Refresh decision coverage</button>
  {loading&&<p role="status">Loading decision coverage…</p>}
  {error&&<p role="alert">{error}</p>}
  {report&&<>
   <p>{report.accepted_decisions_without_cycle_receipt} accepted decision receipts without linked coverage (older versions or failed coverage persistence).</p>
   {report.attempt_count===0?<p>No recorded completed paper evaluations. Decision quality unavailable.</p>:<>
    <p>{report.attempt_count} recorded evaluations across {report.groups.length} exact scopes. Earlier or interrupted evaluations may be absent.</p>
    {report.groups.map(g=>{const s=g.scope;return <section key={coverageScopeKey(s)} aria-label={"Decision coverage "+s.cohort_id+" "+labels[s.evidence_mode]}>
     <h4>{s.instrument} · {s.strategy} · {s.cohort_id} · {labels[s.evidence_mode]}</h4>
     <p>{s.venue} · {s.timeframe} · {s.side} · {s.session} · {s.regime} · {s.horizon_bars} bar forecast · {s.account_currency}/{s.quote_currency}</p>
     <p>{g.first_decision_utc} to {g.last_decision_utc} (UTC) · Strategy version: {s.strategy_version}</p>
     <details><summary>Exact coverage policy and account scope</summary><dl><dt>Declared policy digest</dt><dd>{s.coverage_policy_id}</dd><dt>Paper account</dt><dd>{s.account_scope}</dd></dl></details>
     <dl><dt>Recorded evaluations</dt><dd>{g.attempt_count}</dd><dt>Scanner attempted / skipped</dt><dd>{g.scan_attempts} / {g.scans_skipped}</dd>
      <dt>Scans with candidates / observed empty scans</dt><dd>{g.scans_with_candidates} / {g.observed_empty_scans}</dd>
      <dt>Forecast attempted / skipped</dt><dd>{g.forecast_attempts} / {g.forecasts_skipped}</dd><dt>Returned empty / validated forecasts</dt><dd>{g.empty_forecasts} / {g.validated_forecasts}</dd>
      <dt>Other unvalidated forecast attempts</dt><dd>{g.forecast_attempts-g.empty_forecasts-g.validated_forecasts}</dd>
      <dt>Accepted intents / risk rejections</dt><dd>{g.accepted_intents} / {g.risk_rejections}</dd>
      <dt>Accepted evaluation fraction (not win rate)</dt><dd>{(g.accepted_attempt_fraction*100).toFixed(2)}%</dd></dl>
     <h5>Evaluation status</h5><dl>{Object.entries(g.status_counts).sort().map(([k,v])=><div key={k}><dt>{statusLabels[k]??k}</dt><dd>{v}</dd></div>)}</dl>
     <h5>Decision reasons</h5><dl>{Object.entries(g.reason_counts).sort().map(([k,v])=><div key={k}><dt>{reasonLabels[k]??k}</dt><dd>{v}</dd></div>)}</dl>
    </section>})}
   </>}
  </>}
 </section>
}
