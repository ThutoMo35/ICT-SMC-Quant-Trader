import {backendRequest} from "@/lib/backend";
export const dynamic="force-dynamic";
export async function GET(){
 try{
    const r=await backendRequest("/api/native-evidence");
    if(!r.ok)throw Error();
    const s=await r.json();
    // Explicit projection even if a future backend returns additional fields.
    const keys=["reviewed_at_utc","archive_status","service_status","heartbeat_fresh","market_service_status","market_heartbeat_fresh","market_archive_status","market_validated_receipts","market_invalid_receipts","historical_checks","historical_check_called","historical_check_passed","invalid_archives","latest_historical_observed_at","evidence_type","archive_completeness_verified","official_baseline_verified","actual_fill_verified","strategy_pnl_verified","forward_profitability_verified","order_authority","execution_authorized","order_submitted"];
    const seriesKeys=["symbol","timeframe","requested_bars","closed_bars","series_status","nonuniform_bar_intervals","local_observed_utc","quote_status","server_time_mapping_verified"];
    const market_series=Array.isArray(s.market_series)?s.market_series.map((row:Record<string,unknown>)=>Object.fromEntries(seriesKeys.map(k=>[k,row[k]]))):null;
    return Response.json({...Object.fromEntries(keys.map(k=>[k,s[k]])),market_series},{headers:{"Cache-Control":"no-store"}});
 }catch{return Response.json({error:"Native evidence backend unavailable"},{status:503,headers:{"Cache-Control":"no-store"}});}
}
