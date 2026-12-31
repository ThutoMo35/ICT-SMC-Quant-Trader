"use client";
import {useCallback,useEffect,useRef,useState} from "react";
import {DEFAULT_DISPLAY_ZONE,detectedDeviceTimezone,projectTimezone,type TimezoneView} from "@/lib/timezone-view";

export default function TimezonePanel({onSaved}:{onSaved?:()=>void}){
 const [view,setView]=useState<TimezoneView|null>(null),[input,setInput]=useState(""),[detected,setDetected]=useState<{zone:string|null;offset:string|null}>({zone:null,offset:null});
 const [message,setMessage]=useState("Loading saved timezone…"),[busy,setBusy]=useState(false);
 const active=useRef<AbortController|null>(null);
 const onSavedRef=useRef(onSaved);onSavedRef.current=onSaved;
 const request=useCallback(async(zone?:string)=>{
  if(active.current)return;
  const c=new AbortController();active.current=c;setBusy(true);
  const timeout=setTimeout(()=>c.abort(),11000);
  try{
   const r=await fetch("/api/timezone",{cache:"no-store",signal:c.signal,...(zone===undefined?{}:{method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify({display_zone:zone})})});
   const d=await r.json();if(!r.ok)throw Error(d.error??"Timezone unavailable");
   const v=projectTimezone(d);
   if(active.current===c){setView(v);setInput(v.display_zone);setMessage(zone===undefined?"Saved timezone loaded.":"Saved: "+v.display_zone);if(zone!==undefined)onSavedRef.current?.();}
  }catch(e){if(active.current===c){setView(null);setMessage(e instanceof Error?e.message:"Timezone unavailable");}}
  finally{clearTimeout(timeout);if(active.current===c){active.current=null;setBusy(false);}}
 },[]);
 useEffect(()=>{setDetected(detectedDeviceTimezone());void request();return()=>{active.current?.abort();active.current=null;};},[request]);
 return <section aria-label="Display timezone settings"><h3>Display timezone</h3>
  <p>Default: GMT+2 / CAT (Africa/Gaborone). Locked until you explicitly save a different timezone. All market receipt timestamps remain UTC and the risk-policy day is unchanged.</p>
  {view&&<><p><strong>Active timezone:</strong> {view.display_zone} ({view.utc_offset}) · {view.source==="default"?"Default":"User selected"}</p><p>Backend clock at observation: {view.display_now}.</p></>}
  <p>Detected device timezone: {detected.zone??"Unavailable"} {detected.offset?"("+detected.offset+")":""}. Detection is a suggestion only.{view?.host_offset_hint?" Backend host offset: "+view.host_offset_hint+" (not an IANA zone).":""}</p>
  <form onSubmit={e=>{e.preventDefault();void request(input);}}>
   <label>Display timezone identifier<input value={input} onChange={e=>setInput(e.target.value)} placeholder="Africa/Gaborone" maxLength={128} required disabled={busy}/></label>
   <button type="button" disabled={busy||!detected.zone} onClick={()=>setInput(detected.zone!)}>Use detected timezone</button>
   <button type="submit" disabled={busy||!input.trim()}>Save timezone</button>
   <button type="button" disabled={busy} onClick={()=>void request(DEFAULT_DISPLAY_ZONE)}>Reset to GMT+2</button>
  </form>
  <button type="button" disabled={busy} onClick={()=>{setDetected(detectedDeviceTimezone());void request();}}>Refresh timezone</button><p role="status">{message}</p>
 </section>
}
