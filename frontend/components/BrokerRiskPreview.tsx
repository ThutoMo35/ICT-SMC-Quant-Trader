"use client";
import {useEffect,useState,useRef} from "react";

type Valuation={symbol:string;side:string;volume:number;currency:string;observed_at:string;entry:number;stop:number;target:number;gross_stop_loss:number;gross_target_reward:number;gross_reward_risk:number;gross_stop_fraction:number;estimated_margin:number;gross_notional_account:number|null;blockers:string[];execution_authorized:false;valuation_receipt_id?:string;inventory_receipt_id?:string|null};
type Decision={status:string;blockers:string[];eligibility_receipt_id:string;projection?:{aggregate_gross_stop_loss?:number|null;aggregate_gross_stop_fraction?:number|null;projected_gross_leverage?:number|null;free_margin_after_estimate?:number|null}|null;persistent_risk_reservation_created:false;execution_authorized:false};
export default function BrokerRiskPreview({connected}:{connected:boolean}){
 const [busy,setBusy]=useState(false),[result,setResult]=useState<Valuation|null>(null),[error,setError]=useState(""),[decision,setDecision]=useState<Decision|null>(null);
 const pending=useRef<AbortController|null>(null);
 useEffect(()=>{if(!connected){pending.current?.abort();setResult(null);setError("");setBusy(false);setDecision(null);}return()=>{pending.current?.abort()}},[connected]);
 async function submit(e:React.FormEvent<HTMLFormElement>){
    e.preventDefault();if(!connected||busy)return;
    const data=new FormData(e.currentTarget);const combined=(e.nativeEvent as SubmitEvent).submitter?.getAttribute("value")==="combined";setResult(null);setDecision(null);setError("");setBusy(true);const controller=new AbortController();pending.current=controller;
    try{
      const response=await fetch("/api/brokers",{method:"POST",headers:{"Content-Type":"application/json"},signal:AbortSignal.any([controller.signal,AbortSignal.timeout(combined?27000:9000)]),
       body:JSON.stringify({action:combined?"evaluate-combined-risk":"preview-risk",symbol:data.get("symbol"),side:data.get("side"),volume:Number(data.get("volume")),stop:Number(data.get("stop")),target:Number(data.get("target"))})});
      const payload=await response.json();if(!response.ok||payload.valuation?.execution_authorized!==false)throw Error(payload.error??"Valuation unavailable");
      if(combined&&(payload.decision?.execution_authorized!==false||payload.decision?.persistent_risk_reservation_created!==false))throw Error("Eligibility evidence unavailable");
      if(!controller.signal.aborted){setResult(payload.valuation);if(combined)setDecision(payload.decision);}
    }catch(e){if(!controller.signal.aborted)setError(e instanceof Error?e.message:"Valuation unavailable")}finally{if(pending.current===controller){pending.current=null;setBusy(false)}}
 }
 return <section><h3>Broker risk preview (read-only)</h3><p>Hypothetical stop, target and margin valuation from the exact paired demo broker. This cannot reserve or place an order. Commissions, gaps, slippage and outstanding exposure are not included.</p>
 <form onSubmit={submit}><fieldset disabled={!connected||busy}><label>Exact symbol<input name="symbol" required maxLength={80}/></label> <label>Side<select name="side"><option value="buy">Buy</option><option value="sell">Sell</option></select></label>
 <label>Lots<input name="volume" required type="number" min="0.00000001" step="any"/></label><label>Stop price<input name="stop" required type="number" min="0.00000001" step="any"/></label><label>Target price<input name="target" required type="number" min="0.00000001" step="any"/></label>
 <button type="submit" value="preview" disabled={!connected||busy}>{busy?"Valuing…":"Calculate hypothetical broker risk"}</button><button type="submit" value="combined" disabled={!connected||busy}>Evaluate combined account risk (read-only)</button></fieldset></form>
 {!connected&&<p>Pair a healthy MT5 demo account before previewing.</p>}{error&&<p role="alert">{error}</p>}
 {connected&&result&&<section><h4>Archived valuation · {result.symbol} · {result.observed_at}</h4><dl><dt>Gross stop loss</dt><dd>{result.gross_stop_loss} {result.currency}</dd><dt>Gross target reward</dt><dd>{result.gross_target_reward} {result.currency}</dd><dt>Gross reward/risk</dt><dd>{result.gross_reward_risk.toFixed(2)}</dd><dt>Gross equity risk</dt><dd>{(result.gross_stop_fraction*100).toFixed(2)}%</dd><dt>Estimated margin</dt><dd>{result.estimated_margin} {result.currency}</dd><dt>Account-currency notional</dt><dd>{result.gross_notional_account??"Unverified"}</dd></dl><p>Receipt: {result.valuation_receipt_id??"Unavailable"} · Inventory: {result.inventory_receipt_id??"No fresh receipt"}</p><p>No order authority. Quote may no longer be current.</p><ul>{result.blockers.map(b=><li key={b}>{b.replaceAll("_"," ")}</li>)}</ul></section>}
 {connected&&decision&&<section aria-label="Persistent risk eligibility decision"><h4>Evidence-bound risk decision: {decision.status}</h4><p>No reservation or order was created. Receipt: <code>{decision.eligibility_receipt_id}</code></p>{decision.projection&&<dl><dt>Projected aggregate gross stop loss</dt><dd>{decision.projection.aggregate_gross_stop_loss??"Unverified"}</dd><dt>Projected gross equity risk</dt><dd>{decision.projection.aggregate_gross_stop_fraction==null?"Unverified":(100*decision.projection.aggregate_gross_stop_fraction).toFixed(2)+"%"}</dd><dt>Projected gross leverage</dt><dd>{decision.projection.projected_gross_leverage??"Unverified"}</dd><dt>Estimated margin headroom</dt><dd>{decision.projection.free_margin_after_estimate??"Unverified"}</dd></dl>}<ul>{decision.blockers.map(b=><li key={b}>{b.replaceAll("_"," ")}</li>)}</ul></section>}
 </section>
}
