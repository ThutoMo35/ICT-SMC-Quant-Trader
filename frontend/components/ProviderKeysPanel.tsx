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
 async function change(provider:string,action:"save"|"forget"|"discover",key?:string){
  if(pending.current)return;
  pending.current=true;setBusy(true);setMessage("");
  try{const r=await fetch("/api/provider-keys",{method:"POST",redirect:"error",headers:{"Content-Type":"application/json"},body:JSON.stringify(action==="save"?{provider,action,api_key:key}:action==="discover"?{provider,action,approved:true}:{provider,action}),signal:AbortSignal.timeout(action==="discover"?19000:8000)});
   const d=await r.json();if(!r.ok)throw Error();
   if(mounted.current){setProviders(d.providers);setMessage(action==="save"?"Saved to local OS keychain. Authentication not yet verified.":action==="discover"&&d.discovery?.status==="discovery_ready"?`Read-only discovery succeeded; ${d.discovery.tools_advertised} tools advertised. No tools invoked or trading authority granted.`:action==="forget"?"Saved key removed. Environment configuration is unchanged.":"Discovery outcome unavailable.");}
  }catch{if(mounted.current){setProviders(null);setMessage("Credential change could not be confirmed. Refresh status before retrying.");}}
  finally{pending.current=false;if(mounted.current)setBusy(false);}
 }
 return <section aria-label="Provider API keys"><h3>Provider API keys</h3>
 <p>Enter keys locally when required. Keys are never displayed or included in trading decisions, logs, or SQLite. Saving a key does not connect to a provider or grant trading authority.</p>
 <button type="button" disabled={busy} onClick={()=>void refresh()}>Refresh API-key status</button>
 {providers?.map(p=><section key={p.provider}><h4>Financial Datasets · market data</h4>
 <p>Credential status: {p.state==="missing"?"API key required":p.state==="stored"?"Saved in OS keychain":p.state==="environment"?"Environment configured":p.state==="invalid"?"Invalid credential":"OS keychain unavailable"}. Authentication not verified.</p>
 {p.state==="environment"&&<p>The environment key takes precedence; change it in the local environment.</p>}
 {p.storage==="unavailable"?<p>Enable a native OS keychain before saving a key. No plaintext fallback.</p>:<form onSubmit={e=>{e.preventDefault();const field=e.currentTarget.elements.namedItem("api_key") as HTMLInputElement;const key=field.value;field.value="";void change(p.provider,"save",key);}}>
 <label>Financial Datasets API key<input name="api_key" type="password" autoComplete="new-password" required maxLength={4096} spellCheck={false}/></label>
 <button disabled={busy}>{p.storage==="stored"?"Replace API key":"Save API key"}</button></form>}
 <button type="button" disabled={busy||!["stored","environment"].includes(p.state)} onClick={()=>{if(window.confirm("Run read-only discovery at the approved Financial Datasets endpoint? No trades or remote tools will be invoked."))void change(p.provider,"discover");}}>Test read-only provider connection</button>
 <button type="button" disabled={busy||!["stored","invalid"].includes(p.storage)} onClick={()=>{if(window.confirm("Remove the saved Financial Datasets key from the local OS keychain?"))void change(p.provider,"forget");}}>Forget saved API key</button>
 </section>)}
 {!providers&&!busy&&<p>No verified local credential status.</p>}<p role="status">{message}</p></section>;
}
