"use client";
import {useCallback,useEffect,useRef,useState} from "react";

type Terminal={platform:"MT4"|"MT5"|"unknown";state:"running"|"installed_not_running"|"installed_running_unknown";pid:number|null;executable_path:string|null;platform_evidence:string;execution_authorized:false};
type Broker={platform:"MT4"|"MT5";broker_name:string;server_name:string;account_mode:"demo";heartbeat_age_seconds:number;execution_authorized:false};
type NativeHint={platform:"MT5";server_name:string;account_mode:"demo_reported";evidence:"local_native_heartbeat_unattested";execution_authorized:false};
type Inventory={status:"observed"|"partial"|"busy"|"unavailable"|"unsupported_host";terminals:Terminal[];broker_observations:Broker[];native_server_hint:NativeHint|null;execution_authorized:false};
function valid(data:unknown):data is Inventory {
 if(!data||typeof data!=="object")return false;
 const v=data as Inventory;
 const safe=(x:unknown,n:number):x is string=>typeof x==="string"&&x.length>0&&x.length<=n;
 if(v.execution_authorized!==false||!["observed","partial","busy","unavailable","unsupported_host"].includes(v.status)||!Array.isArray(v.terminals)||v.terminals.length>128||!Array.isArray(v.broker_observations)||v.broker_observations.length>2)return false;
 if(!v.terminals.every(t=>t&&t.execution_authorized===false&&["MT4","MT5","unknown"].includes(t.platform)&&["running","installed_not_running","installed_running_unknown"].includes(t.state)&&(t.state==="running"?Number.isSafeInteger(t.pid)&&Number(t.pid)>0:t.pid===null)&&(t.executable_path===null||safe(t.executable_path,1024))&&["file_version_metadata","unverified"].includes(t.platform_evidence)))return false;
 if(!v.broker_observations.every(b=>b&&b.execution_authorized===false&&["MT4","MT5"].includes(b.platform)&&safe(b.broker_name,160)&&safe(b.server_name,160)&&b.account_mode==="demo"&&Number.isFinite(b.heartbeat_age_seconds)&&b.heartbeat_age_seconds>=0))return false;
 const h=v.native_server_hint;
 return h===null||!!h&&h.execution_authorized===false&&h.platform==="MT5"&&safe(h.server_name,160)&&h.account_mode==="demo_reported"&&h.evidence==="local_native_heartbeat_unattested";
}

export default function TerminalInventory({onSelectPath,onSelectBroker}:{onSelectPath:(path:string)=>void;onSelectBroker:(broker:string|null,server:string)=>void}){
 const [data,setData]=useState<Inventory|null>(null),[loading,setLoading]=useState(false),[error,setError]=useState(false);
 const active=useRef<AbortController|null>(null);
 const load=useCallback(async()=>{
  if(active.current)return;
  const a=new AbortController();active.current=a;setLoading(true);setData(null);setError(false);
  const timeout=setTimeout(()=>a.abort(),13000);
  try{
   const r=await fetch("/api/terminals",{cache:"no-store",signal:a.signal});
   const v:unknown=await r.json();
   if(!r.ok||!valid(v))throw Error();
   if(active.current===a)setData(v);
  }catch{if(active.current===a)setError(true);}
  finally{clearTimeout(timeout);if(active.current===a){active.current=null;setLoading(false);}}
 },[]);
 useEffect(()=>{void load();return()=>{active.current?.abort();active.current=null;};},[load]);
 const label={observed:"Scan completed",partial:"Partial scan; some paths or processes could not be checked",busy:"Discovery in progress; refresh shortly",unavailable:"Windows process inventory unavailable",unsupported_host:"Windows terminal discovery is unavailable on this host"};
 return <section aria-label="Automatic terminal discovery"><h3>Auto-detect MT4 / MT5</h3>
  <p>Read-only local discovery. Running or installed does not mean connected. Broker identity is never inferred from an executable name.</p>
  <button type="button" disabled={loading} onClick={()=>void load()}>{loading?"Detecting terminals…":"Refresh terminal discovery"}</button>
  <p role="status">{loading?"Scanning local terminal processes and install hints…":error?"Terminal discovery unavailable.":data?label[data.status]:"Waiting for terminal discovery."}</p>
  {data&&<>{data.status==="observed"&&data.terminals.length===0&&<p>No matching terminal executable or installation hint observed.</p>}
   {data.terminals.map((t,i)=><article key={i}><strong>{t.platform==="unknown"?"Unclassified terminal":t.platform}</strong> · {t.state.replaceAll("_"," ")}{t.pid!==null?" · PID "+t.pid:""}<p style={{overflowWrap:"anywhere"}}>{t.executable_path??"Executable path unavailable"}</p>{t.platform==="MT5"&&t.executable_path&&<button type="button" onClick={()=>onSelectPath(t.executable_path!)}>Use this MT5 path</button>}</article>)}
   <h4>Last paired broker observations</h4>
   {data.broker_observations.length===0?<p>No fresh paired broker identity. Open/login to the appropriate terminal and pair read-only.</p>:data.broker_observations.map(b=><div key={b.platform}><p>{b.platform} · {b.broker_name} · {b.server_name} · demo · {b.heartbeat_age_seconds.toFixed(1)}s old. Not linked to a specific PID.</p>{b.platform==="MT5"&&<button type="button" onClick={()=>onSelectBroker(b.broker_name,b.server_name)}>Use observed MT5 broker and server</button>}</div>)}
   {data.native_server_hint&&<div><p>Native MT5 server hint: {data.native_server_hint.server_name} · local heartbeat, broker identity not verified.</p><button type="button" onClick={()=>onSelectBroker(null,data.native_server_hint!.server_name)}>Use native server hint</button></div>}
  </>}
 </section>
}
