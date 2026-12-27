"use client";
import {useEffect,useState} from "react";
import ApexHeroOrb from "@/components/ApexHeroOrb";
import ReasoningWebJs from "@/components/ReasoningWeb";
const Graph=ReasoningWebJs as unknown as React.ComponentType<{state:string;coreless:boolean;roster:unknown[];onSelect:(n:{key:string;name:string})=>void}>;
const names=["HCIDM","Trading strategy","Market charts","Broker manager","Portfolio","Risk governor","Execution","Market data","Fundamentals","Model voting","Backtesting","Optimisation","Monte Carlo","Quant analytics","System health","Storage","Voice & language","Credentials"];
const roster=names.map((name,i)=>["node"+i,name,i<6?"consultant":i<13?"doer":"tool",340+235*Math.cos(i*Math.PI/9),240+185*Math.sin(i*Math.PI/9),true,12,6]);
type Snapshot={execution_mode:string;mt4_latency?:{state:string};mt5_latency?:{state:string};telemetry?:unknown};
export default function Home(){
 const [snapshot,setSnapshot]=useState<Snapshot|null>(null);
 const [selected,setSelected]=useState("Broker manager");
 useEffect(()=>{let alive=true;const load=async()=>{try{const r=await fetch("/api/status",{cache:"no-store",signal:AbortSignal.timeout(4000)});if(!r.ok)throw Error();const v=await r.json();if(alive)setSnapshot(v)}catch{if(alive)setSnapshot(null)}};void load();const t=setInterval(load,5000);return()=>{alive=false;clearInterval(t)}},[]);
 return <main style={{background:"#04080f",color:"#e5edf5",minHeight:"100vh",padding:20}}>
 <h1>ICT-SMC Quant Trader</h1><p>ICT-SMC Brain v3.0 · {snapshot?.execution_mode??"Backend unavailable"} · Live execution not authorized</p>
 <section aria-label="Intelligence network (visual navigation, not a reasoning trace)" style={{position:"relative",height:480}}>
 <Graph state="standby" coreless roster={roster} onSelect={n=>setSelected(n.name)}/>
 <div style={{position:"absolute",inset:"20% 30%",pointerEvents:"none"}}><ApexHeroOrb state="idle" interactive={false}/><div style={{position:"absolute",left:"50%",top:"50%",transform:"translate(-50%,-50%)",width:"min(76%, 12rem)",textAlign:"center",fontSize:"clamp(7px, 1.15vw, 12px)",fontWeight:600,letterSpacing:"0.09em",lineHeight:1.35,color:"#e1f5fa",textShadow:"0 1px 5px #04080f, 0 0 9px #04080f",overflowWrap:"normal"}}>ICT-SMC<br/>QUANT TRADER</div></div></section>
 <nav style={{display:"flex",flexWrap:"wrap",gap:8}}>{names.map(n=><button key={n} onClick={()=>setSelected(n)} style={{padding:8}}>{n}</button>)}</nav>
 <section aria-live="polite"><h2>{selected}</h2>{selected==="Broker manager"||selected==="System health"?<><p>MT4: {snapshot?.mt4_latency?.state??"Unavailable"} · MT5: {snapshot?.mt5_latency?.state??"Unavailable"}</p><a href="http://127.0.0.1:8765/" target="_blank" rel="noreferrer">Open existing broker manager</a></>:selected==="Portfolio"?<pre style={{whiteSpace:"pre-wrap"}}>{snapshot?JSON.stringify(snapshot.telemetry??null,null,2):"No telemetry available"}</pre>:<p>Backend panel not connected. No results available.</p>}</section>
 </main>
}
