import {backendRequest} from "@/lib/backend";
export const dynamic="force-dynamic";
export async function GET(){
 try{
  const response=await backendRequest("/api/validation-evidence");
  if(!response.ok)throw Error();
  return Response.json(await response.json(),{headers:{"Cache-Control":"no-store"}});
 }catch{return Response.json({error:"Validation evidence unavailable"},{status:503,headers:{"Cache-Control":"no-store"}});}
}
