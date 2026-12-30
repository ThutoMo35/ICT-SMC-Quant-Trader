import {backendRequest} from "@/lib/backend";
export const dynamic="force-dynamic";
export async function GET(){
 try {
  const r=await backendRequest("/api/terminals",undefined,11000);
  if(!r.ok)throw Error();
  return Response.json(await r.json(),{headers:{"Cache-Control":"no-store"}});
 }catch{return Response.json({error:"Local terminal discovery unavailable"},{status:503});}
}
