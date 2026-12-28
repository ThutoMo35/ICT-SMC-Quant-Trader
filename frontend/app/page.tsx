"use client";
import {useEffect,useState,useRef} from "react";
import "./core-pulse.css";
import TaskPanel from "@/components/TaskPanel";
import BrokerPanel from "@/components/BrokerPanel";
import PortfolioPanel from "@/components/PortfolioPanel";
import "./workstation.css";
import ApexHeroOrb from "@/components/ApexHeroOrb";
import ReasoningWebJs from "@/components/ReasoningWeb";
const Graph=ReasoningWebJs as unknown as React.ComponentType<{state:string;coreless:boolean;roster:unknown[];onSelect:(n:{key:string;name:string})=>void}>;
const names=["HCIDM","Trading strategy","Market charts","Broker manager","Portfolio","Risk governor","Execution","Market data","Fundamentals","Model voting","Backtesting","Optimisation","Monte Carlo","Quant analytics","System health","Storage","Voice & language","Credentials","Updates"];
const roster=names.map((name,i)=>["node"+i,name,i<6?"consultant":i<13?"doer":"tool",340+235*Math.cos(i*2*Math.PI/names.length),240+185*Math.sin(i*2*Math.PI/names.length),true,12,6]);
type Snapshot={execution_mode:string;mt4_latency?:{state:string};mt5_latency?:{state:string};telemetry?:Record<string,unknown>};
export default function Home(){
 const [snapshot,setSnapshot]=useState<Snapshot|null>(null);
 const [selected,setSelected]=useState<string|null>(null);
 const dialog=useRef<HTMLDialogElement>(null);
 useEffect(()=>{const d=dialog.current;if(selected&&d&&!d.open)d.showModal();else if(!selected&&d?.open)d.close()},[selected]);
 const [updateState,setUpdateState]=useState("Not checked");
 const checkUpdates=async()=>{setUpdateState("Checking release service…");try{const r=await fetch("/api/updates",{cache:"no-store",signal:AbortSignal.timeout(5000)});const d=await r.json();setUpdateState(d.message??"Release service unavailable")}catch{setUpdateState("Release service unavailable; no changes made")}};
 useEffect(()=>{let alive=true;const load=async()=>{try{const r=await fetch("/api/status",{cache:"no-store",signal:AbortSignal.timeout(4000)});if(!r.ok)throw Error();const v=await r.json();if(alive)setSnapshot(v)}catch{if(alive)setSnapshot(null)}};void load();const t=setInterval(load,5000);return()=>{alive=false;clearInterval(t)}},[]);
 return <main style={{background:"#04080f",color:"#e5edf5",minHeight:"100vh",padding:20}}>
 <h1>ICT-SMC Quant Trader</h1><p>ICT-SMC Brain v3.0 · {snapshot?.execution_mode??"Backend unavailable"} · Live execution not authorized</p>
 <section aria-label="Intelligence network (visual navigation, not a reasoning trace)" style={{position:"relative",height:480}}>
 <Graph state="standby" coreless roster={roster} onSelect={n=>setSelected(n.name)}/>
 <div className="ict-core-shell"><span aria-hidden="true" className="ict-pulse ict-pulse-back"/><div className="ict-core-original"><ApexHeroOrb state="idle" interactive={false}/></div><span aria-hidden="true" className="ict-pulse ict-pulse-front"/><div className="ict-core-brand">ICT-SMC<br/>QUANT TRADER</div></div></section>

 <dialog ref={dialog} onClose={()=>setSelected(null)} style={{background:"#0b1420",color:"#e5edf5",border:"1px solid #28556b",borderRadius:16,width:"min(920px,92vw)",maxHeight:"85vh",padding:24}}><header style={{display:"flex",justifyContent:"space-between",alignItems:"center"}}><h2>{selected}</h2><button onClick={()=>setSelected(null)} aria-label="Close menu" style={{background:"transparent",color:"#e5edf5",border:"1px solid #28556b",borderRadius:8,padding:10}}>Close ×</button></header>{selected==="Broker manager"?<BrokerPanel mt4={snapshot?.mt4_latency?.state} mt5={snapshot?.mt5_latency?.state}/>:selected==="System health"?<><p>MT4: {snapshot?.mt4_latency?.state??"Unavailable"} · MT5: {snapshot?.mt5_latency?.state??"Unavailable"}</p><p>Operational events: {String(snapshot?.telemetry?.operational_events??"Unavailable")}</p></>:selected==="Execution"?<TaskPanel kind="synthetic_execution"/>:selected==="Market data"?<TaskPanel kind="historical_audit"/>:selected==="Backtesting"?<p>Historical replay is not yet connected to this interface. Use the exact scanner runner; execution diagnostics are under Execution.</p>:selected==="Updates"?<div><p role="status">{updateState}</p><button onClick={checkUpdates}>Check for updates / upgrades</button><button disabled>Install verified update</button><p>Automatic installation requires a signed release, compatibility checks, backup and rollback support. No unsigned code is installed.</p></div>:selected==="Portfolio"?<PortfolioPanel telemetry={snapshot?.telemetry}/>:<p>Backend panel not connected. No results available.</p>}</dialog>
 </main>
}
