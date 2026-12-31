"use client";
import {useCallback,useEffect,useRef,useState} from "react";
import {invalidateRequestEpoch} from "@/lib/request-epoch";

type MarketSeries={symbol:string;timeframe:string;requested_bars:number;closed_bars:number;series_status:string;nonuniform_bar_intervals:number;local_observed_utc:string;quote_status:string;server_time_mapping_verified:boolean};
type Evidence={
 reviewed_at_utc:string;archive_status:"not_configured"|"unavailable"|"archive_review_complete"|"archive_review_incomplete";
 service_status:"unknown"|"service_ready"|"service_not_ready";heartbeat_fresh:boolean|null;
 market_service_status?:"unknown"|"market_service_ready"|"market_service_not_ready";market_heartbeat_fresh?:boolean|null;
 market_archive_status?:string;market_validated_receipts?:number|null;market_invalid_receipts?:number|null;market_series?:MarketSeries[]|null;
 historical_checks:number|null;historical_check_called:number|null;historical_check_passed:number|null;invalid_archives:number|null;
 latest_historical_observed_at:string|null;order_authority:boolean;execution_authorized:boolean;order_submitted:boolean;
 archive_completeness_verified:boolean;official_baseline_verified:boolean;actual_fill_verified:boolean;strategy_pnl_verified:boolean;forward_profitability_verified:boolean;
};
const describe:Record<Evidence["archive_status"],string>={
 not_configured:"Native service archive not configured on this workstation.",
 unavailable:"Native archive unavailable or invalid; no evidence inferred.",
 archive_review_complete:"Local archived checks reviewed.",
 archive_review_incomplete:"Local archive review incomplete; evidence is not established."
};
export default function NativeEvidence(){
 const [receipt,setReceipt]=useState<Evidence|null>(null),[busy,setBusy]=useState(false),[failed,setFailed]=useState(false);
 const epoch=useRef(0);
 const refresh=useCallback(async()=>{
  const request=++epoch.current;
  setBusy(true);setFailed(false);setReceipt(null);
  try{
   const r=await fetch("/api/native-evidence",{cache:"no-store",signal:AbortSignal.timeout(8000)});
   if(!r.ok)throw Error();
   const data=await r.json() as Evidence;
   if(!Object.prototype.hasOwnProperty.call(describe,data.archive_status)||typeof data.reviewed_at_utc!=="string")throw Error();
   if(request===epoch.current)setReceipt(data);
  }catch{if(request===epoch.current)setFailed(true)}
  finally{if(request===epoch.current)setBusy(false)}
 },[]);
 useEffect(()=>{void refresh();return()=>{invalidateRequestEpoch(epoch)}},[refresh]);
 return <section aria-label="Native check evidence"><h3>Native MT5 check evidence (read-only)</h3>
 <button disabled={busy} onClick={()=>void refresh()}>Refresh native check evidence</button>
 {busy&&<p role="status">Reviewing local check archive…</p>}
 {failed&&<p role="alert">Native evidence backend unavailable; no current status or receipts.</p>}
 {receipt&&<>
   <p role="status">{describe[receipt.archive_status]}</p>
   <p>Reviewed (UTC): {receipt.reviewed_at_utc}</p>
   <p>Service at review: {receipt.service_status==="service_ready"?"Ready":receipt.service_status==="service_not_ready"?"Not ready":"Unknown"} · Heartbeat: {receipt.heartbeat_fresh===null?"Unavailable":receipt.heartbeat_fresh?"Fresh at review":"Not fresh at review"}</p>
   <p>Native market feed service at review: {receipt.market_service_status==="market_service_ready"?"Ready":receipt.market_service_status==="market_service_not_ready"?"Not ready":"Unknown"} · Heartbeat: {receipt.market_heartbeat_fresh==null?"Unavailable":receipt.market_heartbeat_fresh?"Fresh at review":"Not fresh at review"}. This heartbeat does not verify a current quote or market-data snapshot.</p>
   <h4>Archived native market coverage</h4><p>{receipt.market_archive_status==="local_market_archive_observed"?"Local market archive observed":receipt.market_archive_status==="market_archive_missing_or_incomplete"?"Market archive missing or incomplete":"Market archive review unavailable"} · Validated: {receipt.market_validated_receipts??"Unavailable"} · Invalid: {receipt.market_invalid_receipts??"Unavailable"}</p>
   {receipt.market_series?.map(s=><article key={s.symbol+":"+s.timeframe}><p>{s.symbol} · {s.timeframe} · Closed bars {s.closed_bars} / {s.requested_bars} · {s.series_status}</p><p>Nonuniform bar intervals: {s.nonuniform_bar_intervals} · Historical quote: {s.quote_status} · Observed (UTC): {s.local_observed_utc}</p></article>)}
   <p>Server-time mapping, archive completeness and current quote freshness are not verified. Historical coverage is not a live chart or an execution signal.</p>
   <dl><div><dt>Historical check receipts</dt><dd>{receipt.historical_checks??"Unavailable"}</dd></div><div><dt>Broker checks called</dt><dd>{receipt.historical_check_called??"Unavailable"}</dd></div><div><dt>Broker checks passed</dt><dd>{receipt.historical_check_passed??"Unavailable"}</dd></div><div><dt>Invalid archived receipts</dt><dd>{receipt.invalid_archives??"Unavailable"}</dd></div></dl>
   <p>Latest archived observation (UTC): {receipt.latest_historical_observed_at??"Unavailable"}</p>
 </>}
 <p>Local historical checks are not fills, authenticated account baselines, verified strategy PnL or forward profitability. Archive completeness is unverified. This panel cannot submit or authorize orders.</p>
 </section>
}
