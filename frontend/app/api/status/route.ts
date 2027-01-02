import {backendRequest} from "@/lib/backend";
import {projectTimezone} from "@/lib/timezone-view";
import {STATUS_PROXY_TIMEOUT} from "@/lib/broker-deadlines";
export const dynamic="force-dynamic";
export async function GET(){
 try{
 const r=await backendRequest("/api/status",undefined,STATUS_PROXY_TIMEOUT);
 if(!r.ok)throw Error();
 const s=await r.json();
 let timezone=null;try{timezone=projectTimezone(s.timezone_preference)}catch{}
 const headers:Record<string,string>={"Cache-Control":"no-store"};
 const instance=process.env.ICTSMC_DESKTOP_INSTANCE;
 if(instance && /^[0-9a-f]{32}$/.test(instance)) headers["X-ICTSMC-Desktop-Instance"]=instance;
 return Response.json({execution_mode:s.execution_mode,mt4_latency:s.mt4_latency,mt5_latency:s.mt5_latency,session_context:s.session_context,timezone_preference:timezone,storage:s.storage,demo_readiness:s.demo_readiness,mt5_credential_selected:s.mt5_credential_selected,broker_detection:{mt4:s.mt4?.broker_detection??null,mt5:s.mt5?.broker_detection??null},telemetry:Object.fromEntries(["account_count","account_snapshots","closed_trades","unattributed_trades","trades_with_incomplete_costs","net_pnl_status","operational_events","data_status","latest_snapshot","latest_account_id"].map(k=>[k,s.telemetry?.[k]]))},{headers});
 }catch{return Response.json({error:"Broker backend unavailable"},{status:503});}
}
