"use client";
import {useEffect,useRef,useState} from "react";
type Provider={provider:string;state:string;storage:string;authentication_verified:false;execution_authorized:false};
export default function ProviderKeysPanel(){
 const [providers,setProviders]=useState<Provider[]|null>(null),[busy,setBusy]=useState(false),[message,setMessage]=useState("");
 const pending=useRef(false),mounted=useRef(false);
 async function refresh(){
  if(pending.current)return;
  pending.current=true;setBusy(true);
  try{const r=await fetch("/api/provider-keys",{cache:"no-store",redirect:"error",signal:AbortSignal.timeout(8000)});if(!r.ok)throw Error();
   const d=await r.json();if(mounted.current){setProviders(d.providers);setMessage("");}
  }catch{if(mounted.current){setProviders(null);setMessage("Credential status unavailable.");}}
  finally{pending.current=false;if(mounted.current)setBusy(false);}
 }
 useEffect(()=>{mounted.current=true;void refresh();return()=>{mounted.current=false;};},[]);
 async function change(provider:string,action:"save"|"forget"|"discover"|"import_calendar",key?:string){
  if(pending.current)return;
  pending.current=true;setBusy(true);setMessage("");
  try{const r=await fetch("/api/provider-keys",{method:"POST",redirect:"error",headers:{"Content-Type":"application/json"},body:JSON.stringify(action==="save"?{provider,action,api_key:key}:action==="discover"?{provider,action,approved:true}:action==="import_calendar"?{provider,action,approved:true,run_id:key}:{provider,action}),signal:AbortSignal.timeout(action==="import_calendar"?27000:action==="discover"?19000:8000)});
   const d=await r.json();if(!r.ok)throw Error();
   if(mounted.current){setProviders(d.providers);setMessage(action==="save"?"Saved to local OS keychain. Authentication not yet verified.":action==="discover"&&d.discovery?.status==="discovery_ready"?`Read-only discovery succeeded; ${d.discovery.tools_advertised} tools advertised. No tools invoked or trading authority granted.`:action==="import_calendar"&&d.calendar_import?.status==="supplemental_imported"?`Imported ${d.calendar_import.events} supplemental observations. Generate the daily plan to review. No Actor started or calendar clearance granted.`:action==="forget"?"Saved key removed. Environment configuration is unchanged.":"Discovery outcome unavailable.");}
  }catch{if(mounted.current){setProviders(null);setMessage("Credential change could not be confirmed. Refresh status before retrying.");}}
  finally{pending.current=false;if(mounted.current)setBusy(false);}
 }
 return <section aria-label="Provider API keys"><h3>Provider API keys</h3>
 <p>Enter keys locally when required. Keys are never displayed or included in trading decisions, logs, or SQLite. Saving a key does not connect to a provider or grant trading authority.</p>
 <button type="button" disabled={busy} onClick={()=>void refresh()}>Refresh API-key status</button>
 {providers?.map(p=><section key={p.provider} aria-label={p.provider==="apify"?"Apify calendar credentials":"Financial Datasets credentials"}><h4>{p.provider==="apify"?"Apify · economic calendar":"Financial Datasets · market data"}</h4>
 <p>Credential status: {p.state==="missing"?"API key required":p.state==="stored"?"Saved in OS keychain":p.state==="environment"?"Environment configured":p.state==="invalid"?"Invalid credential":"OS keychain unavailable"}. Authentication not verified.</p>
 {p.state==="environment"&&<p>The environment key takes precedence; change it in the local environment.</p>}
 {p.storage==="unavailable"?<p>Enable a native OS keychain before saving a key. No plaintext fallback.</p>:<form onSubmit={e=>{e.preventDefault();const field=e.currentTarget.elements.namedItem("api_key") as HTMLInputElement;const key=field.value;field.value="";void change(p.provider,"save",key);}}>
 <label>{p.provider==="apify"?"Apify API key":"Financial Datasets API key"}<input name="api_key" type="password" autoComplete="new-password" required maxLength={4096} spellCheck={false}/></label>
 <button disabled={busy}>{p.storage==="stored"?"Replace API key":"Save API key"}</button></form>}
 {p.provider==="financial-datasets"?<button type="button" disabled={busy||!["stored","environment"].includes(p.state)} onClick={()=>{if(window.confirm("Run read-only discovery at the approved Financial Datasets endpoint? No trades or remote tools will be invoked."))void change(p.provider,"discover");}}>Test read-only provider connection</button>:
 <form onSubmit={e=>{e.preventDefault();const run=(e.currentTarget.elements.namedItem("run_id") as HTMLInputElement).value;if(window.confirm("Read this completed Apify calendar run and save supplemental observations? This does not start a new Actor."))void change(p.provider,"import_calendar",run);}}>
 <p>Import an existing completed Economic Calendar Actor run; no new billed Actor run is started.</p>
 <label>Completed Apify run ID<input name="run_id" required maxLength={64} pattern="[A-Za-z0-9]+" autoComplete="off"/></label>
 <button disabled={busy||!["stored","environment"].includes(p.state)}>Import completed calendar run</button></form>}
 <button type="button" disabled={busy||!["stored","invalid"].includes(p.storage)} onClick={()=>{if(window.confirm("Remove the selected saved provider key from the local OS keychain?"))void change(p.provider,"forget");}}>Forget saved API key</button>
 </section>)}
 {!providers&&!busy&&<p>No verified local credential status.</p>}<p role="status">{message}</p></section>;
}
