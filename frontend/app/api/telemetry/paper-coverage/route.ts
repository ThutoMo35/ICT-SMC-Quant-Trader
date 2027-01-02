import {backendRequest} from "@/lib/backend";
import {projectCoverage} from "@/lib/paper-coverage";
export const dynamic="force-dynamic";
const headers={"Cache-Control":"no-store"};
export async function GET(request:Request){
 if(new URL(request.url).search)return Response.json({error:"Paper coverage accepts no query parameters."},{status:400,headers});
 try{
  const r=await backendRequest("/api/telemetry/paper-coverage");
  if(!r.ok)throw Error();
  return Response.json(projectCoverage(await r.json()),{headers});
 }catch{return Response.json({error:"Paper coverage unavailable, inconsistent, or exceeds the report bound."},{status:503,headers})}
}
