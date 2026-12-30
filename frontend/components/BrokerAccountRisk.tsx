"use client";
import {useEffect,useState,useRef} from "react";
import {brokerClientTimeout,brokerRequestError} from "@/lib/broker-deadlines";

export type AccountRisk={status:string;fresh:boolean;execution_authorized:false;risk_receipt_id?:string;inventory_receipt_id?:string;observed_at?:string;currency?:string;policy_day?:string;policy_timezone?:string;equity?:number;balance?:number;free_margin?:number;margin_used?:number|null;position_count?:number;order_count?:number;gross_stop_loss?:number|null;gross_stop_fraction?:number|null;gross_notional_account?:number|null;estimated_pending_margin?:number|null;opening_equity_observed?:number|null;observed_policy_day_peak_equity?:number|null;observed_daily_loss_fraction?:number|null;observed_drawdown_lower_bound_fraction?:number|null;blockers?:string[];valuations?:{kind:string;ticket:string;symbol:string;gross_stop_loss:number|null;blockers:string[]}[];day_deal_classification?:{reported_trade_net:number;nontrade_deals:number;unknown_deals:number}};
export default function BrokerAccountRisk({connected,blocked=false,canStart=()=>true,receipt,onRefresh}:{connected:boolean;blocked?:boolean;canStart?:()=>boolean;receipt?:AccountRisk;onRefresh:()=>void}){
 const [busy,setBusy]=useState(false),[message,setMessage]=useState(""),[current,setCurrent]=useState<AccountRisk|null>(null);
 const pending=useRef<AbortController|null>(null);
 useEffect(()=>{if(!connected){pending.current?.abort();setCurrent(null);setMessage("");setBusy(false);}return()=>{pending.current?.abort()}},[connected]);
 // Server status is authoritative; a response which has not yet been reflected
 // in polling is displayed as archived rather than assumed current.
 const serverHasNewer=!!receipt?.observed_at&&!!current?.observed_at&&receipt.observed_at>=current.observed_at;
 const data=receipt?.risk_receipt_id===current?.risk_receipt_id||serverHasNewer?receipt:current?{...current,fresh:false}:receipt;
 async function reconcile(){
  if(!connected||blocked||busy||pending.current)return;
  if(!canStart()){setMessage("Broker status refresh in progress; wait for current status before retrying.");return;}
  const controller=new AbortController();pending.current=controller;setBusy(true);setMessage("");setCurrent(null);
  try{
    const response=await fetch("/api/brokers",{method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify({action:"reconcile-account-risk"}),signal:AbortSignal.any([controller.signal,AbortSignal.timeout(brokerClientTimeout("reconcile-account-risk"))])});
    const body=await response.json();if(!response.ok||body.account_risk?.execution_authorized!==false)throw Error(body.error??"Account risk unavailable");
    if(!controller.signal.aborted){setCurrent(body.account_risk);setMessage("Read-only reconciliation recorded. No order permission.")}
  }catch(e){if(!controller.signal.aborted)setMessage(brokerRequestError(e,"Account risk unavailable"))}finally{if(pending.current===controller){pending.current=null;setBusy(false);onRefresh()}}
 }
 const n=(value?:number|null)=>typeof value==="number"&&Number.isFinite(value)?value.toFixed(2):"Unverified";
 const percent=(value?:number|null)=>value==null?"Unverified":n(value*100)+"%";
 return <section aria-label="Broker-account risk reconciliation"><h3>Broker-account risk reconciliation (read-only)</h3>
 <p>Aggregate current positions and pending orders, protective stop risk, account margin and observed policy-day equity. Unknown exposure is not zero.</p>
 <button disabled={!connected||blocked||busy} onClick={()=>void reconcile()}>{busy?"Reconciling…":"Reconcile broker-account risk"}</button>
 <p role="status">{message}</p>{!connected&&<p>Healthy exact MT5 demo pairing required.</p>}{connected&&blocked&&<p>Broker busy or status unavailable; no new request.</p>}
 {connected&&data&&<><p>{data.fresh&&!blocked?"Fresh evidence":"Not current"} · {data.status}</p>{data.risk_receipt_id&&<>
 <h4>Account risk receipt</h4><p>{data.policy_day} · {data.policy_timezone} · {data.observed_at}</p>
 <dl><dt>Account equity ({data.currency})</dt><dd>{n(data.equity)}</dd><dt>Free margin</dt><dd>{n(data.free_margin)}</dd><dt>Margin used</dt><dd>{n(data.margin_used)}</dd>
 <dt>Open positions</dt><dd>{data.position_count}</dd><dt>Pending orders</dt><dd>{data.order_count}</dd><dt>Gross additional stop loss</dt><dd>{n(data.gross_stop_loss)}</dd><dt>Gross equity stop risk</dt><dd>{percent(data.gross_stop_fraction)}</dd><dt>Account-currency gross notional</dt><dd>{n(data.gross_notional_account)}</dd><dt>Estimated pending margin (not additive)</dt><dd>{n(data.estimated_pending_margin)}</dd>
 <dt>Observed day-opening equity (not authoritative)</dt><dd>{n(data.opening_equity_observed)}</dd><dt>Observed policy-day peak</dt><dd>{n(data.observed_policy_day_peak_equity)}</dd><dt>Observed daily loss</dt><dd>{percent(data.observed_daily_loss_fraction)}</dd><dt>Observed drawdown lower bound</dt><dd>{percent(data.observed_drawdown_lower_bound_fraction)}</dd><dt>Reported trading deal net (not complete costs)</dt><dd>{n(data.day_deal_classification?.reported_trade_net)}</dd></dl>
 <p>Immutable receipt: <code>{data.risk_receipt_id}</code></p><p>Broker routing remains locked. Gross stop risk excludes unverified costs, gaps and slippage.</p>
 {data.blockers?.length?<ul>{data.blockers.map(b=><li key={b}>{b.replaceAll("_"," ")}</li>)}</ul>:null}
 {data.valuations?.some(v=>v.blockers.length>0)&&<details open><summary>Inventory valuation gaps</summary><ul>{data.valuations.filter(v=>v.blockers.length>0).map(v=><li key={v.kind+v.ticket}>{v.kind} {v.symbol}: {v.blockers.map(b=>b.replaceAll("_"," ")).join(", ")}</li>)}</ul></details>}
 </>}</>}
 </section>
}
