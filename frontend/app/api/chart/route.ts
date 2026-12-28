import {backendRequest} from "@/lib/backend";
export const dynamic="force-dynamic";
export async function GET(){
  try {
    const r=await backendRequest("/api/chart");
    return Response.json(await r.json(),{status:r.status,headers:{"Cache-Control":"no-store"}});
  } catch {return Response.json({error:"Historical chart service unavailable"},{status:503});}
}
