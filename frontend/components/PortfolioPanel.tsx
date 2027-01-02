"use client";
import {useCallback,useEffect,useRef,useState} from "react";
import PaperPerformancePanel from "./PaperPerformancePanel";
import PaperCoveragePanel from "./PaperCoveragePanel";
import type {EpisodeReview} from "@/lib/episode-review";

type Account={account_id:string;currencies:string[];platforms:string[];closed_records:number;last_observed_utc:string|null};
type Options={account_count:number;accounts:Account[]};
type Metric={trade_count:number;wins:number;losses:number;win_rate:number|null;gross_pnl:number;net_pnl:number;total_costs:number;profit_factor:number|null;profit_factor_status:string;expectancy:number|null;average_win:number|null;average_loss:number|null;max_drawdown:number|null;max_drawdown_pct:number|null;sharpe_per_trade:number|null};
type Result={account_id:string;strategy_id:string;currency:string;starting_equity:number;starting_equity_source:string;evidence_basis:string;net_pnl_status:string;history_first_close_utc:string|null;history_last_close_utc:string|null;unattributed_closed_records:number;reported_tag_closed_records:number;trades_with_incomplete_costs:number;strategy_attribution_verified:false;execution_authorized:false;performance:Metric;episode_review:EpisodeReview|null};
const fmt=(v:number|null)=>v===null?"Unavailable":v.toFixed(2);
const pct=(v:number|null)=>v===null?"Unavailable":(100*v).toFixed(2)+"%";
const pfReason:Record<string,string>={NO_TRADES:"No closed records",NO_LOSSES:"No losing records; ratio undefined",NO_WINS_OR_LOSSES:"No winning or losing records; ratio undefined"};
export default function PortfolioPanel({telemetry,summaryOnly=false}:{telemetry?:Record<string,unknown>;summaryOnly?:boolean}){
 const fields=[["account_count","Observed accounts"],["account_snapshots","Account snapshots"],["closed_trades","Closed trades"],["unattributed_trades","Unattributed trades"],["trades_with_incomplete_costs","Incomplete cost records"],["net_pnl_status","PnL evidence status"]];
 const [options,setOptions]=useState<Options|null>(null),[listError,setListError]=useState(""),[loading,setLoading]=useState(false);
 const [account,setAccount]=useState(""),[baseline,setBaseline]=useState(""),[filter,setFilter]=useState("all"),[tag,setTag]=useState("");
 const [result,setResult]=useState<Result|null>(null),[error,setError]=useState(""),[busy,setBusy]=useState(false);
 const pending=useRef<AbortController|null>(null),listPending=useRef<AbortController|null>(null);
 const clearResult=useCallback(()=>{pending.current?.abort();pending.current=null;setBusy(false);setResult(null);setError("");},[]);
 const loadAccounts=useCallback(async()=>{
  if(listPending.current)return;
  clearResult();setOptions(null);setListError("");setLoading(true);
  const c=new AbortController();listPending.current=c;
  try{
   const r=await fetch("/api/telemetry/accounts",{cache:"no-store",signal:AbortSignal.any([c.signal,AbortSignal.timeout(11000)])});
   const d=await r.json();if(!r.ok||!Array.isArray(d.accounts))throw Error(d.error??"Account telemetry unavailable");
   if(!c.signal.aborted){setOptions(d);setAccount(old=>d.accounts.some((a:Account)=>a.account_id===old)?old:"");}
  }catch(e){if(!c.signal.aborted)setListError(e instanceof Error?e.message:"Account telemetry unavailable")}
  finally{if(listPending.current===c){listPending.current=null;setLoading(false)}}
 },[clearResult]);
 useEffect(()=>{if(!summaryOnly)void loadAccounts();return()=>{listPending.current?.abort();listPending.current=null;pending.current?.abort();pending.current=null;}},[loadAccounts,summaryOnly]);
 const chosen=options?.accounts.find(a=>a.account_id===account);
 const singleCurrency=chosen?.currencies.length===1&&!["unknown","unverified"].includes(chosen.currencies[0].toLowerCase());
 const validBaseline=/^(?:\d+(?:\.\d*)?|\.\d+)(?:[eE][+-]?\d+)?$/.test(baseline)&&Number.isFinite(Number(baseline))&&Number(baseline)>0;
 const selectedTag=filter==="unattributed"?"unattributed":filter==="tag"?tag.trim():null;
 const ready=!!chosen&&singleCurrency&&validBaseline&&(filter!=="tag"||!!selectedTag)&&!loading;
 async function request(e:React.FormEvent<HTMLFormElement>){
  e.preventDefault();if(!ready||pending.current)return;
  const c=new AbortController();pending.current=c;setBusy(true);setResult(null);setError("");
  const q=new URLSearchParams({account_id:account,starting_equity:baseline});
  if(selectedTag!==null)q.set("strategy_id",selectedTag);
  try{
   const r=await fetch("/api/telemetry/performance?"+q.toString(),{cache:"no-store",signal:AbortSignal.any([c.signal,AbortSignal.timeout(11000)])});
   const d=await r.json() as Result&{error?:string};if(!r.ok)throw Error(d.error??"Account performance unavailable");
   if(d.account_id!==account||d.starting_equity!==Number(baseline)||d.strategy_id!==(selectedTag??"all")||d.execution_authorized!==false||d.strategy_attribution_verified!==false)throw Error("Mismatched account report; not displayed");
   if(!c.signal.aborted)setResult(d);
  }catch(e){if(!c.signal.aborted)setError(e instanceof Error?e.message:"Account performance unavailable")}
  finally{if(pending.current===c){pending.current=null;setBusy(false)}}
 }
 const p=result?.performance;
 const ep=result?.episode_review, em=ep?.metrics;
 return <section>
 {telemetry?<dl>{fields.map(([key,label])=><div key={key}><dt>{label}</dt><dd>{String(telemetry[key]??"Unavailable")}</dd></div>)}</dl>:<p>Broker telemetry unavailable.</p>}
 {!summaryOnly&&<>
 <PaperPerformancePanel/>
 <PaperCoveragePanel/>
 <h3>Account performance (read-only history)</h3>
 <p>Choose one observed account. Account references are pseudonymous, ordered by latest observation. A latest snapshot is not necessarily an active connection. A reported strategy tag is not verified system attribution. Closed records may be partial closing deals rather than complete trades.</p>
 <button type="button" disabled={loading} onClick={()=>void loadAccounts()}>Refresh observed accounts</button>
 {loading&&<p role="status">Loading observed accounts…</p>}{listError&&<p role="alert">{listError}</p>}
 {options&&options.accounts.length===0&&<p>No observed accounts. No performance data available.</p>}
 {options&&options.account_count>options.accounts.length&&<p>Showing the latest {options.accounts.length} of {options.account_count} observed accounts.</p>}
 <form onSubmit={request}>
 <label>Observed account<select value={account} disabled={loading||!options} onChange={e=>{clearResult();setAccount(e.target.value);setBaseline("");setFilter("all");setTag("")}} required>
 <option value="">Select an account</option>{options?.accounts.map(a=><option key={a.account_id} value={a.account_id}>{a.account_id} · {a.platforms.join(", ")} · {a.currencies.join(", ")} · {a.closed_records} closed records{a.account_id===telemetry?.latest_account_id?" · latest recorded snapshot":""} · {a.last_observed_utc??"time unavailable"}</option>)}</select></label>
 {chosen&&!singleCurrency&&<p role="alert">Mixed or unknown account currencies; performance unavailable.</p>}
 <label>Starting equity ({chosen?.currencies.length===1?chosen.currencies[0]:"account currency"})<input type="number" value={baseline} disabled={!chosen||!singleCurrency} onChange={e=>{clearResult();setBaseline(e.target.value)}} min="0" step="any" required placeholder="Enter starting equity"/></label>
 <p>Enter a positive opening equity for the observed history. The system does not verify it or account for cashflows; do not interpret this as verified account ROI.</p>
 <label>Closed-record filter<select value={filter} disabled={!chosen||!singleCurrency} onChange={e=>{clearResult();setFilter(e.target.value);setTag("")}}><option value="all">All reported records</option><option value="unattributed">Unattributed only</option><option value="tag">Exact reported strategy tag</option></select></label>
 {filter==="tag"&&<label>Reported strategy ID<input value={tag} onChange={e=>{clearResult();setTag(e.target.value)}} maxLength={128} required/></label>}
 <button disabled={!ready||busy} type="submit">{busy?"Loading performance…":"Calculate historical performance"}</button>
 </form>
 {error&&<p role="alert">{error}</p>}
 {result&&p&&<section aria-label="Archived account performance">
 <h4>Archived account performance</h4>
 <p>Selected account: <code>{result.account_id}</code> · {result.currency} · Filter: {filter==="all"?"All reported records":result.strategy_id}</p>
 <p>Supplied starting equity: {result.starting_equity.toFixed(2)} {result.currency} (unverified).</p>
 <p>Reported closing-record interval: {result.history_first_close_utc??"Unavailable"} to {result.history_last_close_utc??"Unavailable"}</p>
 <p>{result.net_pnl_status==="PARTIAL_COSTS_NOT_FINAL"?"Partial reported costs; not final P&L.":result.net_pnl_status==="COMPLETE_REPORTED_COMPONENTS"?"Complete reported components only; not verified account P&L.":"No closed records; profitability unavailable."}</p>
 <dl><dt>Closed records</dt><dd>{p.trade_count}</dd><dt>Unattributed records</dt><dd>{result.unattributed_closed_records}</dd><dt>Records with reported tags (not verified)</dt><dd>{result.reported_tag_closed_records}</dd><dt>Incomplete cost records</dt><dd>{result.trades_with_incomplete_costs}</dd></dl>
 {!!p.trade_count&&<dl>
 <dt>Win / loss / breakeven records</dt><dd>{p.wins} / {p.losses} / {p.trade_count-p.wins-p.losses}</dd>
 <dt>Win rate</dt><dd>{pct(p.win_rate)}</dd>
 <dt>Reported gross P&L</dt><dd>{fmt(p.gross_pnl)} {result.currency}</dd>
 <dt>Reported costs</dt><dd>{fmt(p.total_costs)} {result.currency}</dd>
 <dt>Net P&L from reported components</dt><dd>{fmt(p.net_pnl)} {result.currency}</dd>
 <dt>Profit factor</dt><dd>{p.profit_factor===null?(pfReason[p.profit_factor_status]??"Unavailable"):fmt(p.profit_factor)}</dd>
 <dt>Net expectancy per closed record</dt><dd>{fmt(p.expectancy)} {result.currency}</dd>
 <dt>Average win</dt><dd>{fmt(p.average_win)} {result.currency}</dd>
 <dt>Average loss</dt><dd>{fmt(p.average_loss)} {result.currency}</dd>
 <dt>Closed-record drawdown (supplied baseline)</dt><dd>{fmt(p.max_drawdown)} {result.currency} · {pct(p.max_drawdown_pct)}</dd>
 <dt>Trade-sample Sharpe (not annualized)</dt><dd>{fmt(p.sharpe_per_trade)}</dd>
 </dl>}
 {filter==="all"&&<section aria-label="Observed MT5 trade episodes"><h4>Observed MT5 trade episodes</h4>
 <p>Separate from closing-record metrics. Partial closes are reconciled into one flat-to-flat observed episode where possible. No verified strategy attribution or complete account history.</p>
 {!ep?<p>Episode reconciliation unavailable; no completed trade score inferred.</p>:<>
 <p>Archived 30-day history review: {ep.history_window_start_utc} to {ep.history_window_end_utc} (UTC) · {ep.status==="INVALID_BATCH"?"Invalid batch; no score":"Observed account subset"}</p>
 <dl><dt>Reconstructed closed episodes</dt><dd>{ep.closed_episodes}</dd><dt>Scored episodes</dt><dd>{ep.scored_episodes}</dd><dt>Unscored closed episodes</dt><dd>{ep.incomplete_closed_episodes}</dd><dt>Open episodes</dt><dd>{ep.open_episodes}</dd><dt>Unmatched positions</dt><dd>{ep.unmatched_positions}</dd><dt>Nontrade records (not allocated to score)</dt><dd>{ep.nontrade_records}</dd><dt>Invalid trade records</dt><dd>{ep.invalid_trading_deals}</dd></dl>
 {em?<dl><dt>Episode wins / losses / breakeven</dt><dd>{em.wins} / {em.losses} / {em.breakeven}</dd><dt>Episode win rate</dt><dd>{pct(em.win_rate)}</dd><dt>Observed episode net P&L</dt><dd>{fmt(em.net_pnl)} {result.currency}</dd><dt>Observed episode profit factor</dt><dd>{em.profit_factor===null?(em.profit_factor_status==="NO_WINS_OR_LOSSES"?"Undefined: no winning or losing episodes":"Undefined: no losing episodes"):fmt(em.profit_factor)}</dd><dt>Episode net expectancy</dt><dd>{fmt(em.expectancy)} {result.currency}</dd></dl>:<p>No scorable complete-component episodes; profitability unavailable.</p>}
 <p>Only reported components of reconstructable episodes are scored; reversals, ambiguous allocations and incomplete costs remain unscored. Cash adjustments, spread/slippage comparison and execution lineage are not established.</p>
 </>}</section>}
 <p>Cashflow-adjusted returns, intraday equity drawdown, annualized Sharpe, Sortino, Calmar, Kelly and verified strategy P&L are not established by these records. No execution authority.</p>
 </section>}
 </>}
 </section>;
}
