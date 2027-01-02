import {backendRequest} from "@/lib/backend";
import {chartPath,parseChartQuery,projectChart} from "@/lib/chart-contract";
export const dynamic="force-dynamic";
export async function GET(req:Request){
  const headers={"Cache-Control":"no-store"};
  const query=parseChartQuery(new URL(req.url).searchParams);
  if(!query)return Response.json({error:"Exact chart source, symbol and timeframe required"},{status:400,headers});
  try {
    const r=await backendRequest(chartPath(query));
    if(!r.ok)return Response.json({error:r.status===404?"Selected native series unavailable":"Selected chart unavailable"},{status:r.status===404?404:503,headers});
    const projected=projectChart(await r.json(),query);
    if(!projected)throw Error("Invalid chart response");
    return Response.json(projected,{headers});
  } catch {return Response.json({error:"Selected chart service unavailable or invalid"},{status:503,headers});}
}
