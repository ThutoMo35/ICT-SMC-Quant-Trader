"use client";
import {useEffect,useState,useRef,useCallback} from "react";
import {Brain, ChartCandlestick, Building2, Wallet, Shield, ArrowRightLeft, Database, Newspaper, Network, History, SlidersHorizontal, Dice5, ChartLine, Activity, HardDrive, Languages, KeyRound, RefreshCw, Command, Maximize2, Minimize2, X, Search, Gauge, type LucideIcon} from "lucide-react";
import "./core-pulse.css";
import TaskPanel from "@/components/TaskPanel";
import BrokerPanel from "@/components/BrokerPanel";
import ProviderKeysPanel from "@/components/ProviderKeysPanel";
import TimezonePanel from "@/components/TimezonePanel";
import type {TimezoneView} from "@/lib/timezone-view";
import BrokerRiskPreview from "@/components/BrokerRiskPreview";
import BrokerAccountRisk, {type AccountRisk} from "@/components/BrokerAccountRisk";
import PortfolioPanel from "@/components/PortfolioPanel";
import MarketChart from "@/components/MarketChart";
import FeedEvidence from "@/components/FeedEvidence";
import NativeEvidence from "@/components/NativeEvidence";
import ValidationEvidence from "@/components/ValidationEvidence";
import {invalidateRequestEpoch} from "@/lib/request-epoch";
import {brokerClientTimeout,brokerRequestError,STATUS_CLIENT_TIMEOUT} from "@/lib/broker-deadlines";
import "./workstation.css";
import ApexHeroOrb from "@/components/ApexHeroOrb";
import ReasoningWebJs from "@/components/ReasoningWeb";
import {useWorkstationMotion} from "@/lib/workstation-motion";
import {COMMAND_CENTER_NAME,PRODUCT_NAME} from "@/lib/branding";
const Graph=ReasoningWebJs as unknown as React.ComponentType<{state:string;coreless:boolean;motionEnabled:boolean;roster:unknown[];trace?:{n:string;trace:{helper:string}[]};onSelect:(n:{key:string;name:string})=>void}>;
const names=["HCIDM","Trading strategy","Market charts","Broker manager","Portfolio","Risk governor","Execution","Market data","Fundamentals","Model voting","Backtesting","Optimisation","Monte Carlo","Quant analytics","System health","Storage","Voice & language","Credentials","Updates"] as const;
type NodeName=typeof names[number];
const nodeIcons:Record<NodeName,LucideIcon>={
 "HCIDM":Brain,"Trading strategy":Gauge,"Market charts":ChartCandlestick,"Broker manager":Building2,
 "Portfolio":Wallet,"Risk governor":Shield,"Execution":ArrowRightLeft,"Market data":Database,
 "Fundamentals":Newspaper,"Model voting":Network,"Backtesting":History,"Optimisation":SlidersHorizontal,
 "Monte Carlo":Dice5,"Quant analytics":ChartLine,"System health":Activity,"Storage":HardDrive,
 "Voice & language":Languages,"Credentials":KeyRound,"Updates":RefreshCw,
};
const sections:{title:string;nodes:NodeName[]}[]=[
 {title:"Trade & markets",nodes:["Market charts","Broker manager","Portfolio","Risk governor","Execution","Market data"]},
 {title:"Research & intelligence",nodes:["HCIDM","Trading strategy","Fundamentals","Model voting","Backtesting","Optimisation","Monte Carlo","Quant analytics"]},
 {title:"System",nodes:["System health","Storage","Voice & language","Credentials","Updates"]},
];

const roster=names.map((name,i)=>["node"+i,name,i<6?"consultant":i<13?"doer":"tool",340+235*Math.cos(i*2*Math.PI/names.length),240+185*Math.sin(i*2*Math.PI/names.length),true,12,6]);
type Session={name:string;open_local:string;close_local:string;active:boolean};
type BrokerDetection={platform?:string;account_mode?:string;margin_model?:string;broker_execution_business_model?:string};
type Latency={state:string;heartbeat_age_ms?:number|null;terminal_ping_ms?:number|null;bridge_rtt_ms?:number|null;jitter_ms?:number|null};
type Snapshot={execution_mode:string;timezone_preference?:TimezoneView|null;demo_readiness?:{target_mode:string;status:string;checks:Record<string,boolean>;blockers:string[];demo_order_routing_enabled:boolean;live_execution_authorized:boolean;account_risk?:AccountRisk;reconciliation?:{status:string;fresh:boolean;receipt_id?:string;observed_at?:string;positions?:number;orders?:number;deals_24h?:number;reason?:string}};broker_detection?:{mt4?:BrokerDetection|null;mt5?:BrokerDetection|null};session_context?:{display_zone:string;broker_calendar_verified:boolean;sessions:Session[];session_profile?:{session:string;active_sessions:string[];overlap:boolean;killzones:string[]}};mt4_latency?:Latency;mt5_latency?:Latency;telemetry?:Record<string,unknown>;storage?:{diagnostic_history_persistent:boolean;telemetry_persistent:boolean};mt5_credential_selected?:boolean};
const taskNodes:Record<string,NodeName>={synthetic_execution:"Execution",historical_audit:"Market data",scanner_replay:"Backtesting",sniper_replay:"Optimisation",top_down_analysis:"Trading strategy",daily_plan:"HCIDM",monte_carlo:"Monte Carlo"};
type Task={id:string;kind:string;state:string};
const taskActive=(j:Task)=>["queued","running","paused","stopping"].includes(j.state);
function Health({snapshot}:{snapshot:Snapshot|null}){
 return <section><h3>Backend connection health</h3>{!snapshot?<p role="alert">Backend unavailable. No current broker or telemetry status.</p>:<>{(["mt4","mt5"] as const).map(platform=>{const d=snapshot[platform==="mt4"?"mt4_latency":"mt5_latency"];return <div key={platform}><h4>{platform.toUpperCase()} · {d?.state??"Unavailable"}</h4><dl>{(["heartbeat_age_ms","terminal_ping_ms","bridge_rtt_ms","jitter_ms"] as const).map(k=><div key={k}><dt>{k.replaceAll("_"," ")}</dt><dd>{d?.[k]??"Unavailable"}</dd></div>)}</dl></div>})}<p>Operational events: {String(snapshot.telemetry?.operational_events??"Unavailable")}</p></>}</section>
}
function Voice({snapshot,tasks}:{snapshot:Snapshot|null;tasks:Task[]|null}){
 const [message,setMessage]=useState("");
 useEffect(()=>()=>{if("speechSynthesis" in window)window.speechSynthesis.cancel()},[]);
 return <section><h3>Local accessibility and language</h3><p>English interface. Live multilingual assistant and microphone command execution are not configured. Read-aloud uses the device&apos;s available speech engine, not trading authority.</p><button onClick={()=>{if(!("speechSynthesis" in window)){setMessage("Speech synthesis unavailable on this device");return}window.speechSynthesis.cancel();const audio=new SpeechSynthesisUtterance("Trading workstation. "+(snapshot?.execution_mode??"Backend unavailable")+". "+(tasks?tasks.filter(taskActive).length+" active diagnostic tasks.":"Task service unavailable.")+" Live execution not authorized.");audio.onend=()=>setMessage("Read-aloud finished");audio.onerror=()=>setMessage("Read-aloud unavailable on this device");window.speechSynthesis.speak(audio);setMessage("Reading status…")}}>Read workstation status aloud</button><button onClick={()=>{if("speechSynthesis" in window)window.speechSynthesis.cancel();setMessage("Read-aloud stopped")}}>Stop reading</button><p role="status">{message}</p></section>
}
export default function Home(){
 const [lastSnapshot,setSnapshot]=useState<Snapshot|null>(null),[statusFailed,setStatusFailed]=useState(false),[tasks,setTasks]=useState<Task[]|null>(null),[selected,setSelected]=useState<NodeName|null>(null),[query,setQuery]=useState(""),[updateState,setUpdateState]=useState("Not checked");
 const [maximized,setMaximized]=useState(false);
 const motion=useWorkstationMotion();
 const [refreshing,setRefreshing]=useState(false),[updatesBusy,setUpdatesBusy]=useState(false),[reconciling,setReconciling]=useState(false),[reconcileMessage,setReconcileMessage]=useState("");
 const dialog=useRef<HTMLDialogElement>(null), opener=useRef<HTMLElement|SVGElement|null>(null), statusEpoch=useRef(0);
 const statusPending=useRef<Promise<void>|null>(null), reconcilePending=useRef(false);
 // Preserve last observed metadata on a transport error, but never label it current
 // or allow a new broker risk request until another successful verified status.
 const snapshot=lastSnapshot&&statusFailed?{...lastSnapshot,
  mt4_latency:{...lastSnapshot.mt4_latency,state:"unavailable"},
  mt5_latency:{...lastSnapshot.mt5_latency,state:"unavailable"},
  demo_readiness:undefined}:lastSnapshot;
 const brokerConnected=snapshot?.broker_detection?.mt5?.account_mode==="demo"&&snapshot?.mt5_latency?.state!=="not_connected";
 // A pending status refresh can itself hold the native MT5 lock. Do not
 // start a same-page risk operation against the previous healthy snapshot.
 const brokerBlocked=refreshing||snapshot?.mt5_latency?.state!=="healthy";
 const canStartRiskRequest=()=>!statusPending.current&&!brokerBlocked;
 const open=(name:NodeName)=>{opener.current=document.activeElement instanceof HTMLElement||document.activeElement instanceof SVGElement?document.activeElement:null;setMaximized(false);setSelected(name)};
 useEffect(()=>{const d=dialog.current;if(selected&&d&&!d.open)d.showModal();else if(!selected&&d?.open)d.close()},[selected]);
 const loadStatus=useCallback(()=>{
  if(statusPending.current)return statusPending.current;
  const epoch=++statusEpoch.current;setRefreshing(true);
  const pending=(async()=>{
   try{const r=await fetch("/api/status",{cache:"no-store",signal:AbortSignal.timeout(STATUS_CLIENT_TIMEOUT)});if(!r.ok)throw Error();
    const v=await r.json();if(epoch===statusEpoch.current){setSnapshot(v);setStatusFailed(false)}}
   catch{if(epoch===statusEpoch.current)setStatusFailed(true)}
   finally{if(epoch===statusEpoch.current){statusPending.current=null;setRefreshing(false)}}
  })();
  statusPending.current=pending;return pending;
 },[]);
 useEffect(()=>{let alive=true;let timer:ReturnType<typeof setTimeout>;async function poll(){await loadStatus();if(alive)timer=setTimeout(poll,5000)}void poll();return()=>{alive=false;invalidateRequestEpoch(statusEpoch);statusPending.current=null;clearTimeout(timer)}},[loadStatus]);
 useEffect(()=>{let alive=true;let timer:ReturnType<typeof setTimeout>;async function poll(){try{const r=await fetch("/api/tasks?summary=1",{cache:"no-store",signal:AbortSignal.timeout(8000)});if(!r.ok)throw Error();const d=await r.json();if(alive)setTasks(Array.isArray(d.tasks)?d.tasks:null)}catch{if(alive)setTasks(null)}finally{if(alive)timer=setTimeout(poll,2000)}}void poll();return()=>{alive=false;clearTimeout(timer)}},[]);
 const reconcileDemo=async()=>{if(reconcilePending.current||!canStartRiskRequest())return;reconcilePending.current=true;setReconciling(true);setReconcileMessage("");try{const r=await fetch("/api/brokers",{method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify({action:"reconcile-demo"}),signal:AbortSignal.timeout(brokerClientTimeout("reconcile-demo"))});const d=await r.json();if(!r.ok)throw Error(d.error);setReconcileMessage("Read-only broker inventory recorded. No execution permission.");await loadStatus()}catch(e){setReconcileMessage(brokerRequestError(e,"Reconciliation unavailable"));await loadStatus()}finally{reconcilePending.current=false;setReconciling(false)}};
 const checkUpdates=async()=>{setUpdatesBusy(true);setUpdateState("Checking release service…");try{const r=await fetch("/api/updates",{cache:"no-store",signal:AbortSignal.timeout(5000)});const d=await r.json();setUpdateState(d.message??"Release service unavailable")}catch{setUpdateState("Release service unavailable; no changes made")}finally{setUpdatesBusy(false)}};
 const activeTask=tasks?.find(taskActive),latestTask=tasks?.at(-1),active=!!activeTask&&activeTask.state!=="paused";
 const shownTask=activeTask??latestTask,activeNode=shownTask?names.indexOf(taskNodes[shownTask.kind]):-1;
 const trace=shownTask&&activeNode>=0?{n:shownTask.id+":"+shownTask.state,trace:[{helper:"node"+activeNode}]}:undefined;
 const broker=<BrokerPanel mt4={snapshot?.mt4_latency?.state} mt5={statusFailed?"unavailable":snapshot?.mt5_latency?.state} detection={snapshot?.broker_detection} credentialSelected={snapshot?.mt5_credential_selected} onRefresh={()=>void loadStatus()}/>;
 const nodeStatus=(name:NodeName)=>{const matching=tasks?.filter(j=>taskNodes[j.kind]===name).at(-1);return matching?.state??(["Updates","Voice & language"].includes(name)?"Limited":"Open")};
 const cockpit=()=>{
 switch(selected){
 case "Broker manager":return broker;
 case "Credentials":return <><p>Demo credentials are stored in the OS keychain only after verified connection. No secrets are displayed.</p><ProviderKeysPanel/>{broker}</>;
 case "Portfolio":return <PortfolioPanel telemetry={snapshot?.telemetry}/>;
 case "Market charts":return <MarketChart displayZone={statusFailed?null:snapshot?.timezone_preference?.display_zone??null}/>;
 case "System health":return <><TimezonePanel onSaved={()=>void loadStatus()}/><button disabled={refreshing} onClick={()=>void loadStatus()}>Refresh backend status</button><Health snapshot={snapshot}/></>;
 case "Storage":return <><h3>Local persistence</h3><p>Broker telemetry: {snapshot?snapshot.storage?.telemetry_persistent?"Persistent SQLite":"Unavailable":"Backend unavailable"}</p><p>Diagnostic history: {snapshot?snapshot.storage?.diagnostic_history_persistent?"Persistent SQLite":"In-memory only; restart loses receipts":"Backend unavailable"}</p><PortfolioPanel telemetry={snapshot?.telemetry} summaryOnly/><TaskPanel kind="historical_audit"/></>;
 case "Risk governor":return <><h3>Independent execution boundary</h3><p>Live orders are disabled. Hard risk authorization and anti-martingale policy are separate from strategy scoring. Account-specific limits are not verified.</p><BrokerAccountRisk connected={brokerConnected} blocked={brokerBlocked} canStart={canStartRiskRequest} receipt={snapshot?.demo_readiness?.account_risk} onRefresh={()=>void loadStatus()}/><BrokerRiskPreview connected={brokerConnected} blocked={brokerBlocked} canStart={canStartRiskRequest}/><TaskPanel kind="daily_plan"/><TaskPanel kind="synthetic_execution"/></>;
 case "Execution":return <><h3>Demo trading commissioning</h3><p>Trading system target: autonomous demo trading. Broker routing status: {snapshot?.demo_readiness?.demo_order_routing_enabled?"Enabled":"Blocked — not commissioned"}. Live routing locked.</p>{snapshot?.demo_readiness?<ul>{Object.entries(snapshot.demo_readiness.checks).map(([k,v])=><li key={k}>{v?"PASS":"BLOCKED"} · {k.replaceAll("_"," ")}</li>)}</ul>:<p>Broker readiness unavailable.</p>}<button disabled={refreshing} onClick={()=>void loadStatus()}>Check demo readiness</button><button disabled={reconciling||brokerBlocked} onClick={()=>void reconcileDemo()}>Reconcile demo inventory (read-only)</button><p role="status">{reconcileMessage}</p>{snapshot?.demo_readiness?.reconciliation&&<section aria-label="Broker reconciliation receipt"><h4>Broker inventory receipt</h4><p>{snapshot.demo_readiness.reconciliation.status} · {snapshot.demo_readiness.reconciliation.fresh?"Fresh":"Not current"}</p>{snapshot.demo_readiness.reconciliation.receipt_id&&<><p>Positions: {snapshot.demo_readiness.reconciliation.positions} · Orders: {snapshot.demo_readiness.reconciliation.orders} · Deals (24h): {snapshot.demo_readiness.reconciliation.deals_24h}</p><p>Observed: {snapshot.demo_readiness.reconciliation.observed_at}</p><code>{snapshot.demo_readiness.reconciliation.receipt_id}</code><p>{snapshot.demo_readiness.reconciliation.reason}</p></>}</section>}<button onClick={()=>setSelected("Broker manager")}>Connect demo terminal</button><NativeEvidence/><TaskPanel kind="synthetic_execution"/></>;
 case "Market data":return <><TimezonePanel onSaved={()=>void loadStatus()}/><h3>Indicative FX session clock ({snapshot?.session_context?.display_zone??"unavailable"})</h3><p>Not a broker-verified trading calendar. Crypto may trade continuously.</p><p>Current session: {snapshot?.session_context?.session_profile?.session??"Unavailable"} · Overlap: {snapshot?.session_context?.session_profile?snapshot.session_context.session_profile.overlap?"yes":"no":"Unavailable"}</p><p>Killzones: {snapshot?.session_context?.session_profile?snapshot.session_context.session_profile.killzones?.join(", ")||"None":"Unavailable"}</p>{snapshot?.session_context?.sessions?.map(s=><p key={s.name}>{s.name}: {s.open_local.slice(11,16)}–{s.close_local.slice(11,16)} · {s.active?"open":"closed"}</p>)}<FeedEvidence/><button onClick={()=>setSelected("Credentials")}>Configure provider API keys</button><TaskPanel kind="historical_audit"/><button onClick={()=>setSelected("Market charts")}>Open historical chart</button></>;
 case "Backtesting":case "Quant analytics":return <><ValidationEvidence/><TaskPanel kind="scanner_replay"/></>;
 case "Optimisation":return <><ValidationEvidence/><TaskPanel kind="sniper_replay"/></>;
 case "Model voting":return <><p>Independent historical challenger calibration and optimization receipts. No model consensus or promotion is assumed.</p><ValidationEvidence/><TaskPanel kind="sniper_replay"/></>;
 case "Trading strategy":return <TaskPanel kind="top_down_analysis"/>;
 case "HCIDM":return <TaskPanel kind="daily_plan"/>;
 case "Fundamentals":return <><h3>Fundamental / news readiness</h3><p>Authenticated news calendar and current fundamental feed are not connected. The real daily-plan receipt records abstention until evidence exists.</p><TaskPanel kind="daily_plan"/></>;
 case "Monte Carlo":return <TaskPanel kind="monte_carlo"/>;
 case "Voice & language":return <Voice snapshot={snapshot} tasks={tasks}/>;
 case "Updates":return <div><p role="status">{updateState}</p><button disabled={updatesBusy} onClick={checkUpdates}>Check for updates / upgrades</button><button disabled>Install verified update</button><p>Automatic installation requires a signed release, compatibility checks, backup and rollback support. No unsigned code is installed.</p></div>;
 default:return null;
 }
 };
 const backendState=statusFailed||!snapshot?"unavailable":"observed";
 const filtered=sections.map(s=>({...s,nodes:s.nodes.filter(n=>n.toLowerCase().includes(query.trim().toLowerCase()))})).filter(s=>s.nodes.length);
 return <main className="workstation" data-motion={motion.fluid?"fluid":"calm"}>
 <header className="app-titlebar">
  <div className="app-identity"><div className="app-mark" aria-hidden="true"><Command size={24}/></div><div><span className="app-kicker">INTELLIGENCE WORKSTATION</span><h1>{PRODUCT_NAME}</h1><p>ICT-SMC Brain v3.0 · Adaptive quantitative trading and financial intelligence</p></div></div>
  <div className="app-state" aria-label="Verified system status"><span className="app-badge" data-state={backendState}><span className="status-dot" aria-hidden="true"/>{backendState==="observed"?"Backend observed":"Backend unavailable"}</span><span className="app-badge readonly"><Shield size={15} aria-hidden="true"/>Live execution not authorized</span><span className="app-badge">MT5 · {snapshot?.mt5_latency?.state??"unavailable"}</span></div>
 </header>
 <div className="context-strip"><span>{statusFailed?"Backend unavailable; last observed status is not current":snapshot?.execution_mode??"Backend unavailable"}</span><span>Display timezone: {statusFailed?"Unavailable":snapshot?.timezone_preference? snapshot.timezone_preference.display_zone+" ("+snapshot.timezone_preference.utc_offset+")":"Unavailable"} · Market receipts UTC</span></div>
 {snapshot?.mt5_latency?.state==="busy"&&<p role="status">MT5 broker operation in progress; displayed broker evidence is not current. No new risk request.</p>}
 <p role="status" aria-live="polite">{tasks===null?"Task service unavailable":activeTask?`${taskNodes[activeTask.kind]??activeTask.kind}: ${activeTask.state}`:latestTask?`Last task: ${taskNodes[latestTask.kind]??latestTask.kind} · ${latestTask.state}`:"Task service ready; no tasks yet"}</p>
 <div className="workspace-layout"><section className="network-panel"><div className="surface-heading"><span className="app-kicker">CENTRAL INTELLIGENCE</span><span className="surface-note">Verified task activity</span><button type="button" className="motion-control" aria-pressed={motion.calm} onClick={motion.toggle}>Calm motion</button><span className="visually-hidden" role="status">{motion.systemReduced?"System reduced motion is active":motion.calm?"Calm motion enabled":"Fluid motion preferred"}</span></div><section ref={motion.networkRef} data-network-motion={motion.animate?"running":"paused"} aria-label="Intelligence network (verified task activity and visual navigation, not hidden reasoning)" className="network">
 <Graph motionEnabled={motion.animate} state={active?"processing":"standby"} coreless roster={roster} trace={trace} onSelect={n=>open(n.name as NodeName)}/>
 <div className="ict-core-shell"><span aria-hidden="true" className="ict-pulse ict-pulse-back"/><div className="ict-core-original"><ApexHeroOrb motionEnabled={motion.animate} state={active?"thinking":"idle"} interactive={false}/></div><span aria-hidden="true" className="ict-pulse ict-pulse-front"/><button className="ict-core-brand core-control" aria-label="Open central brain" onClick={()=>open("HCIDM")}>ICT-SMC<br/>QUANT TRADER</button></div></section><p className="surface-note network-caption">Select any node to open its cockpit. Flock particles are decorative; highlighted paths visualize observed task activity, not hidden model reasoning.</p></section>
 <nav aria-label="Workstation controls" className="command-surface"><div className="surface-heading"><h2>{COMMAND_CENTER_NAME}</h2><span className="surface-note">{names.length} controls</span></div><label className="command-search"><Search size={18} aria-hidden="true"/><span className="visually-hidden">Find a control</span><input type="search" value={query} onChange={e=>setQuery(e.target.value)} placeholder="Find a control"/></label>{filtered.map(s=><section key={s.title} className="command-group"><h3>{s.title}</h3><div className="node-grid">{s.nodes.map(n=>{const Icon=nodeIcons[n];const state=nodeStatus(n);return <button key={n} aria-haspopup="dialog" onClick={()=>open(n)} data-task-state={state}><span className="node-icon" aria-hidden="true"><Icon size={21}/></span><span className="node-label"><span>{n}</span><small>{state}</small></span></button>})}</div></section>)}{!filtered.length&&<p>No matching controls.</p>}</nav></div>
 <dialog ref={dialog} aria-labelledby="cockpit-heading" onClose={()=>{setSelected(null);setMaximized(false);opener.current?.focus()}} className="cockpit" data-expanded={maximized}><header className="cockpit-titlebar"><div><span className="app-kicker">WORKSTATION / COCKPIT</span><h2 id="cockpit-heading">{selected}</h2></div><div className="window-controls"><button type="button" className="window-size-control" aria-label={maximized?"Restore window":"Maximize window"} aria-pressed={maximized} onClick={()=>setMaximized(x=>!x)}>{maximized?<Minimize2 size={18} aria-hidden="true"/>:<Maximize2 size={18} aria-hidden="true"/>}</button><button type="button" onClick={()=>dialog.current?.close()} aria-label="Close menu"><X size={19} aria-hidden="true"/><span>Close</span></button></div></header><div className="cockpit-content" key={selected}>{cockpit()}</div></dialog>
 </main>
}
