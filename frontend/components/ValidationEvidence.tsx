"use client";
import {useEffect,useState} from "react";
type Validation={evidence_type:string;strategy:{assets:number;eligible_bars:number;tested_combinations:number;qualified:number};trailing:{tested_cells:number;qualified_plateaus:number};predictive:{trials:number;selected:[string,number];retrospective_n:number;candidate_log_loss:number;prior_log_loss:number;momentum_log_loss:number;predictive_gate_passed:boolean;mean_normalized_entropy:number;entropy_calibration_verified:boolean};promotion_allowed:boolean;execution_authorized:boolean};
export default function ValidationEvidence(){
 const [status,setStatus]=useState<"loading"|"ready"|"failed">("loading"),[v,setV]=useState<Validation|null>(null);
 useEffect(()=>{let alive=true;async function load(){try{const r=await fetch("/api/validation-evidence",{cache:"no-store",signal:AbortSignal.timeout(8000)});if(!r.ok)throw Error();const data=await r.json() as Validation;if(data.evidence_type!=="packaged_retrospective_reference"||!data.strategy||!data.trailing||!data.predictive||data.promotion_allowed!==false||data.execution_authorized!==false)throw Error();if(alive){setV(data);setStatus("ready")}}catch{if(alive){setV(null);setStatus("failed")}}}void load();return()=>{alive=false}},[]);
 return <section aria-label="Historical validation evidence"><h3>Packaged validation evidence</h3>
 {status==="loading"&&<p role="status">Loading backend research receipts…</p>}
 {status==="failed"&&<p role="alert">Validation evidence unavailable. No qualification inferred.</p>}
 {v&&<><p>Retrospective reference only · not current performance or deployment approval.</p>
 <dl><dt>Daily reference observations</dt><dd>{v.strategy.eligible_bars.toLocaleString("en-US")} across {v.strategy.assets} assets</dd><dt>Qualified strategy combinations</dt><dd>{v.strategy.qualified} / {v.strategy.tested_combinations}</dd><dt>Robust trailing plateaus</dt><dd>{v.trailing.qualified_plateaus} / {v.trailing.tested_cells}</dd><dt>Predictive trials</dt><dd>{v.predictive.trials} · selected {v.predictive.selected.join(" ")} · gate {v.predictive.predictive_gate_passed?"passed":"failed"}</dd><dt>Retrospective model log loss</dt><dd>{v.predictive.candidate_log_loss.toFixed(6)} vs prior {v.predictive.prior_log_loss.toFixed(6)} and simple momentum {v.predictive.momentum_log_loss.toFixed(6)}</dd><dt>Predictive entropy (0–1)</dt><dd>{v.predictive.mean_normalized_entropy.toFixed(4)} · high means uncertain, calibration not verified</dd></dl><p>No model promotion; no execution authority.</p></>}
 </section>
}
