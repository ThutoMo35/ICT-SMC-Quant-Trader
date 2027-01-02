import {backendRequest} from "@/lib/backend";
import {projectPaperReport} from "@/lib/paper-performance";
export const dynamic="force-dynamic";
const headers={"Cache-Control":"no-store"};
export async function GET(request:Request){
 if(new URL(request.url).search) return Response.json({error:"Paper performance accepts no query parameters."},{status:400,headers});
 try{
  const r=await backendRequest("/api/telemetry/paper-performance");
  if(!r.ok)throw Error();
  return Response.json(projectPaperReport(await r.json()),{headers});
 }catch{return Response.json({error:"Paper evidence unavailable, inconsistent, or exceeds the report bound."},{status:503,headers})}
}
