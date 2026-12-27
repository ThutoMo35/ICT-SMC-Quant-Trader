"use client";
import {useState} from "react";
export default function BrokerPanel({mt4,mt5}:{mt4?:string;mt5?:string}){
 const [busy,setBusy]=useState(false),[message,setMessage]=useState(""),[token,setToken]=useState("");
 async function send(action:string,payload:Record<string,unknown>={}){
  setBusy(true);setMessage("");setToken("");
  try{const r=await fetch("/api/brokers",{method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify({action,...payload}),signal:AbortSignal.timeout(10000)});const d=await r.json();if(!r.ok)throw Error(d.error);setToken(d.pairing_token??"");setMessage("Request accepted. Connection status refreshes automatically.");}
  catch(e){setMessage(e instanceof Error?e.message:"Request failed");}finally{setBusy(false);}
 }
 return <div className="broker-panels"><section><h3>MT5 · {mt5??"Unavailable"}</h3><form onSubmit={e=>{e.preventDefault();const f=e.currentTarget;const d=Object.fromEntries(new FormData(f));f.reset();void send("connect-mt5",d);}}>
 {["broker_name","server_name","login","password","terminal_path"].map((n,i)=><label key={n}>{["Broker","Server","Account login","Password","Terminal path (optional)"][i]}<input name={n} type={n==="password"?"password":"text"} required={i<4} autoComplete={n==="password"?"new-password":"off"}/></label>)}
 <button disabled={busy}>Connect demo MT5</button></form><button disabled={busy} onClick={()=>void send("disconnect-mt5")}>Disconnect MT5</button><button disabled={busy} onClick={()=>{if(window.confirm("Remove the selected MT5 account credential from the OS keychain?"))void send("forget-mt5");}}>Forget selected MT5 account</button></section>
 <section><h3>MT4 · {mt4??"Unavailable"}</h3><p>Log in to demo MT4, install the supplied read-only EA, allow WebRequest to http://127.0.0.1:8765 and enter the pairing token in the EA.</p><button disabled={busy} onClick={()=>void send("pair-mt4")}>Generate MT4 pairing token</button>{token&&<p style={{overflowWrap:"anywhere"}}>{token}</p>}</section><p role="status">{message}</p></div>
}
