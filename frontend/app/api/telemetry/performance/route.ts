import {backendRequest} from "@/lib/backend";
import {projectEpisodeReview} from "@/lib/episode-review";
export const dynamic="force-dynamic";
const noStore={"Cache-Control":"no-store"};
const finite=(v:unknown)=>typeof v==="number"&&Number.isFinite(v);
const numberFields=["trade_count","wins","losses","gross_pnl","net_pnl","total_costs"];
const optionalFields=["win_rate","profit_factor","expectancy","average_win","average_loss","max_drawdown","max_drawdown_pct","sharpe_per_trade"];
export async function GET(request:Request){
 const q=new URL(request.url).searchParams;
 const account=q.get("account_id"),baseline=q.get("starting_equity"),tag=q.get("strategy_id");
 if([...q.keys()].some(k=>!["account_id","starting_equity","strategy_id"].includes(k)||q.getAll(k).length!==1)||
  !account||!/^acct-[a-f0-9]{24}$/.test(account)||!baseline||baseline.length>80||
  !/^(?:\d+(?:\.\d*)?|\.\d+)(?:[eE][+-]?\d+)?$/.test(baseline)||!Number.isFinite(Number(baseline))||Number(baseline)<=0||
  (tag!==null&&(!tag.trim()||tag!==tag.trim()||tag.length>128)))
   return Response.json({error:"Select an observed account and enter finite positive starting equity."},{status:400,headers:noStore});
 const scoped=new URLSearchParams({account_id:account,starting_equity:baseline});
 if(tag!==null)scoped.set("strategy_id",tag);
 try{
  const r=await backendRequest("/api/telemetry/performance?"+scoped.toString());
  if(r.status===404)return Response.json({error:"Account telemetry not found."},{status:404,headers:noStore});
  if(r.status===400)return Response.json({error:"Invalid baseline, mixed account currencies, or invalid performance evidence."},{status:400,headers:noStore});
  if(!r.ok)throw Error();
  const d=await r.json(),p=d.performance;
  if(d.account_id!==account||d.strategy_id!==(tag??"all")||d.starting_equity!==Number(baseline)||
     d.starting_equity_source!=="CALLER_SUPPLIED_UNVERIFIED"||d.evidence_basis!=="PERSISTED_BROKER_CLOSED_RECORDS"||
     d.strategy_attribution_verified!==false||d.execution_authorized!==false||typeof d.currency!=="string"||!/^[A-Za-z0-9]{1,12}$/.test(d.currency)||!p||
     !numberFields.every(k=>finite(p[k]))||!optionalFields.every(k=>p[k]===null||finite(p[k]))||
     ![p.trade_count,p.wins,p.losses].every(v=>Number.isSafeInteger(v)&&v>=0)||p.wins+p.losses>p.trade_count||
     (p.losses>0?(p.profit_factor_status!=="FINITE"||p.profit_factor===null||p.profit_factor<0):
       p.profit_factor!==null||p.profit_factor_status!==(p.wins>0?"NO_LOSSES":p.trade_count>0?"NO_WINS_OR_LOSSES":"NO_TRADES"))||
     !["FINITE","NO_LOSSES","NO_WINS_OR_LOSSES","NO_TRADES"].includes(p.profit_factor_status)||
     !["PARTIAL_COSTS_NOT_FINAL","COMPLETE_REPORTED_COMPONENTS","NO_TRADE_DATA"].includes(d.net_pnl_status)||
     ![d.unattributed_closed_records,d.reported_tag_closed_records,d.trades_with_incomplete_costs].every(v=>Number.isSafeInteger(v)&&v>=0)||
     d.unattributed_closed_records+d.reported_tag_closed_records!==p.trade_count||
     d.trades_with_incomplete_costs>p.trade_count||
     d.net_pnl_status!==(p.trade_count===0?"NO_TRADE_DATA":d.trades_with_incomplete_costs>0?"PARTIAL_COSTS_NOT_FINAL":"COMPLETE_REPORTED_COMPONENTS")||
     ![d.history_first_close_utc,d.history_last_close_utc].every(v=>v===null||typeof v==="string"))
   throw Error();
  const episode_review=projectEpisodeReview(d.episode_review);
  if(tag!==null&&episode_review!==null)throw Error("Unverified strategy episode filter");
  return Response.json({episode_review,account_id:account,strategy_id:d.strategy_id,currency:d.currency,starting_equity:d.starting_equity,
    starting_equity_source:d.starting_equity_source,evidence_basis:d.evidence_basis,net_pnl_status:d.net_pnl_status,
    history_first_close_utc:d.history_first_close_utc,history_last_close_utc:d.history_last_close_utc,
    unattributed_closed_records:d.unattributed_closed_records,reported_tag_closed_records:d.reported_tag_closed_records,
    trades_with_incomplete_costs:d.trades_with_incomplete_costs,strategy_attribution_verified:false,execution_authorized:false,
    performance:{...Object.fromEntries([...numberFields,...optionalFields].map(k=>[k,p[k]])),profit_factor_status:p.profit_factor_status}},{headers:noStore});
 }catch{return Response.json({error:"Account performance evidence unavailable or inconsistent."},{status:503,headers:noStore})}
}
