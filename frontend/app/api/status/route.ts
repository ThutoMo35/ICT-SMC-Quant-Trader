export const dynamic="force-dynamic";
export async function GET(){
 try{
 const r=await fetch("http://127.0.0.1:8765/api/status",{cache:"no-store",signal:AbortSignal.timeout(4000)});
 if(!r.ok)throw Error();
 const s=await r.json();
 return Response.json({execution_mode:s.execution_mode,mt4_latency:s.mt4_latency,mt5_latency:s.mt5_latency},{headers:{"Cache-Control":"no-store"}});
 }catch{return Response.json({error:"Broker backend unavailable"},{status:503});}
}
