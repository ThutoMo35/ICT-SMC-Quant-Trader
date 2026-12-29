import {backendRequest} from "@/lib/backend";
export const dynamic="force-dynamic";
export async function GET(){
 try{
  const r=await backendRequest("/api/telemetry/accounts");
  if(!r.ok)throw Error();
  const d=await r.json();
  if(!Array.isArray(d.accounts)||!Number.isSafeInteger(d.account_count)||d.account_count<d.accounts.length)throw Error();
  const accounts=d.accounts.map((a:Record<string,unknown>)=>{
   if(typeof a.account_id!=="string"||!/^acct-[a-f0-9]{24}$/.test(a.account_id)||!Array.isArray(a.currencies)||
     !a.currencies.every(c=>typeof c==="string"&&/^[A-Za-z0-9]{1,12}$/.test(c))||
     !Array.isArray(a.platforms)||!a.platforms.every(v=>["MT4","MT5","UNKNOWN"].includes(v))||
     !(a.last_observed_utc===null||typeof a.last_observed_utc==="string")||
     typeof a.closed_records!=="number"||!Number.isSafeInteger(a.closed_records)||a.closed_records<0)throw Error();
   return {account_id:a.account_id,currencies:a.currencies,platforms:a.platforms,closed_records:a.closed_records,last_observed_utc:a.last_observed_utc};
  });
  return Response.json({account_count:d.account_count,accounts},{headers:{"Cache-Control":"no-store"}});
 }catch{return Response.json({error:"Account telemetry unavailable"},{status:503,headers:{"Cache-Control":"no-store"}})}
}
