import {backendRequest,backendOrigin} from "@/lib/backend";
import {projectTimezone} from "@/lib/timezone-view";
export const dynamic="force-dynamic";
export async function GET(request:Request){
 if(new URL(request.url).search)return Response.json({error:"No timezone query parameters"},{status:400});
 try{
  const r=await backendRequest("/api/timezone");
  if(!r.ok)throw Error();
  return Response.json(projectTimezone(await r.json()),{headers:{"Cache-Control":"no-store"}});
 }catch{return Response.json({error:"Saved timezone unavailable; no automatic change"},{status:503});}
}
export async function POST(request:Request){
 if(!["http://127.0.0.1:8766","http://localhost:8766"].includes(request.headers.get("origin")??""))return Response.json({error:"Local origin required"},{status:403});
 if(new URL(request.url).search)return Response.json({error:"No timezone query parameters"},{status:400});
 try{
  const raw=await request.text();
  if(raw.length>512)return Response.json({error:"Request too large"},{status:413});
  const d=JSON.parse(raw);
  if(!d||typeof d!=="object"||Object.keys(d).length!==1||typeof d.display_zone!=="string"||d.display_zone.length>128)return Response.json({error:"Explicit display timezone required"},{status:400});
  const r=await backendRequest("/api/timezone",{method:"POST",headers:{"Content-Type":"application/json",Origin:backendOrigin},body:JSON.stringify({display_zone:d.display_zone})});
  if(!r.ok)return Response.json({error:r.status===400?"Invalid display timezone":"Timezone preference unavailable"},{status:r.status});
  return Response.json(projectTimezone(await r.json()),{headers:{"Cache-Control":"no-store"}});
 }catch{return Response.json({error:"Timezone change failed; refresh before retrying"},{status:503});}
}
