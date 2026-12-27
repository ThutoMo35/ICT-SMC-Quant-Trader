"use client";
import {useEffect,useState} from "react";
type Job={id:string;state:string;result?:unknown;error?:string};
export default function TaskPanel(){
 const [jobs,setJobs]=useState<Job[]>([]),[error,setError]=useState(""),[busy,setBusy]=useState(false);
 useEffect(()=>{let alive=true;let timer:ReturnType<typeof setTimeout>;async function poll(){try{const r=await fetch("/api/tasks",{cache:"no-store",signal:AbortSignal.timeout(9000)});if(!r.ok)throw Error("Task service unavailable");const d=await r.json();if(alive){setJobs(d.tasks);setError("");}}catch{if(alive)setError("Task service unavailable");}finally{if(alive)timer=setTimeout(poll,2000);}}void poll();return()=>{alive=false;clearTimeout(timer);};},[]);
 async function start(){setBusy(true);try{const r=await fetch("/api/tasks",{method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify({kind:"synthetic_execution"}),signal:AbortSignal.timeout(10000)});const d=await r.json();if(!r.ok)throw Error(d.error);setJobs(j=>[...j,d]);}catch(e){setError(String(e));}finally{setBusy(false);}}
 return <section><h3>Execution diagnostic</h3><p>Synthetic fixtures only. Not historical backtesting or live-market paper trading.</p><button disabled={busy||jobs.some(j=>["queued","running"].includes(j.state))} onClick={()=>void start()}>Run synthetic paper execution test</button><p role="status">{error}</p>{jobs.slice().reverse().map(j=><article key={j.id}><h4>{j.id.slice(0,8)} · {j.state}</h4>{j.error&&<p>{j.error}</p>}{j.result!==undefined&&<pre style={{whiteSpace:"pre-wrap"}}>{JSON.stringify(j.result,null,2)}</pre>}</article>)}</section>;
}
