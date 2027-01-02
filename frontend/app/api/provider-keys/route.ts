import {backendRequest,backendOrigin} from "@/lib/backend";
export const dynamic="force-dynamic";
const states=["environment","stored","missing","invalid","unavailable"];
const providerIds=["financial-datasets","apify"];
function project(data:unknown){
 const d=data as {providers?:unknown[],execution_authorized?:boolean,discovery?:{status?:string,tools_advertised?:number},
  calendar_import?:{status?:string,events?:number,calendar_verified?:boolean}};
 if(!d||!Array.isArray(d.providers)||d.execution_authorized!==false)throw Error();
 return {providers:d.providers.map(value=>{
  const v=value as {provider?:string,state?:string,storage?:string,scopes?:string[],authentication_verified?:boolean,execution_authorized?:boolean};
  if(!providerIds.includes(v?.provider??"")||!states.includes(v.state??"")||!["stored","missing","invalid","unavailable"].includes(v.storage??"")||
    !Array.isArray(v.scopes)||v.scopes.length!==1||v.scopes[0]!=="market_data"||v.authentication_verified!==false||v.execution_authorized!==false)throw Error();
  return {provider:v.provider,state:v.state,storage:v.storage,scopes:["market_data"],authentication_verified:false,execution_authorized:false};
 }),execution_authorized:false,
 ...(d.discovery?.status==="discovery_ready"&&Number.isSafeInteger(d.discovery.tools_advertised)&&d.discovery.tools_advertised!>=0?{discovery:{status:"discovery_ready",tools_advertised:d.discovery.tools_advertised}}:{}),
 ...(d.calendar_import?.status==="supplemental_imported"&&Number.isSafeInteger(d.calendar_import.events)&&d.calendar_import.events!>=0&&d.calendar_import.calendar_verified===false?
 {calendar_import:{status:"supplemental_imported",events:d.calendar_import.events,calendar_verified:false}}:{})};
}
function reply(data:unknown,status=200){return Response.json(data,{status,headers:{"Cache-Control":"no-store"}});}
export async function GET(request:Request){
 if(new URL(request.url).search)return reply({error:"No query parameters"},400);
 try{const r=await backendRequest("/api/provider-keys",{redirect:"error"});if(!r.ok)throw Error();
  return reply(project(await r.json()));
 }catch{return reply({error:"Credential status unavailable"},503);}
}
export async function POST(request:Request){
 if(!["http://127.0.0.1:8766","http://localhost:8766"].includes(request.headers.get("origin")??""))return reply({error:"Local origin required"},403);
 if(new URL(request.url).search)return reply({error:"No query parameters"},400);
 try{
  const raw=await request.text();if(raw.length>8192)return reply({error:"Request too large"},413);
  const d=JSON.parse(raw);
  if(!d||!providerIds.includes(d.provider)||!["save","forget","discover","import_calendar"].includes(d.action)||
   Object.keys(d).length!==(d.action==="import_calendar"?4:d.action==="save"||d.action==="discover"?3:2)||
   (d.action==="discover"&&(d.provider!=="financial-datasets"||d.approved!==true))||
   (d.action==="import_calendar"&&(d.provider!=="apify"||d.approved!==true||typeof d.run_id!=="string"||!/^[A-Za-z0-9]{1,64}$/.test(d.run_id)))||
   (d.action==="save"&&(typeof d.api_key!=="string"||!/^[!-~]{1,4096}$/.test(d.api_key))))return reply({error:"Invalid provider key request"},400);
  const payload=d.action==="save"?{action:"save",provider:d.provider,api_key:d.api_key}:
   d.action==="discover"?{action:"discover",provider:d.provider,approved:true}:
   d.action==="import_calendar"?{action:"import_calendar",provider:d.provider,approved:true,run_id:d.run_id}:
   {action:"forget",provider:d.provider};
  const r=await backendRequest("/api/provider-keys",{method:"POST",redirect:"error",headers:{"Content-Type":"application/json",Origin:backendOrigin},
   body:JSON.stringify(payload)},d.action==="import_calendar"?25000:d.action==="discover"?17000:8000);
  if(!r.ok)return reply({error:r.status===400?"Invalid provider request":d.action==="import_calendar"?"Completed Apify calendar import unavailable":d.action==="discover"?"Provider discovery unavailable":"Native OS keychain unavailable"},r.status);
  return reply(project(await r.json()));
 }catch{return reply({error:"Credential operation unavailable; refresh status before retrying"},503);}
}
