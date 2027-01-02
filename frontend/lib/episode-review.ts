export type EpisodeMetrics={episode_count:number;wins:number;losses:number;breakeven:number;win_rate:number;net_pnl:number;gross_pnl:number;reported_costs:number;expectancy:number;profit_factor:number|null;profit_factor_status:string};
export type EpisodeReview={skill_id:string;rule_version:string;status:"OBSERVED_WINDOW"|"INVALID_BATCH";history_window_start_utc:string;history_window_end_utc:string;input_sha256:string;reported_rows:number;duplicate_deals:number;invalid_trading_deals:number;nontrade_records:number;unmatched_positions:number;open_episodes:number;closed_episodes:number;scored_episodes:number;incomplete_closed_episodes:number;metrics:EpisodeMetrics|null;account_history_completeness_verified:false;strategy_attribution_verified:false;execution_authorized:false};
const rec=(x:unknown):x is Record<string,unknown>=>!!x&&typeof x==="object"&&!Array.isArray(x);
const finite=(x:unknown):x is number=>typeof x==="number"&&Number.isFinite(x);
const count=(x:unknown):x is number=>finite(x)&&Number.isSafeInteger(x)&&x>=0;
const utc=(x:unknown):x is string=>typeof x==="string"&&/(?:Z|\+00:00)$/.test(x)&&Number.isFinite(Date.parse(x));
export function projectEpisodeReview(value:unknown):EpisodeReview|null{
 if(value===null||value===undefined)return null;
 if(!rec(value))throw Error("Invalid episode review");
 const d=value;
 const counts=["reported_rows","duplicate_deals","invalid_trading_deals","nontrade_records","unmatched_positions","open_episodes","closed_episodes","scored_episodes","incomplete_closed_episodes"] as const;
 if(d.skill_id!=="ict_smc.mt5_episode_reconciliation"||d.rule_version!=="mt5-observed-episodes-v1"||
    (d.status!=="OBSERVED_WINDOW"&&d.status!=="INVALID_BATCH")||
    !utc(d.history_window_start_utc)||!utc(d.history_window_end_utc)||Date.parse(d.history_window_start_utc)>=Date.parse(d.history_window_end_utc)||
    typeof d.input_sha256!=="string"||!/^[a-f0-9]{64}$/.test(d.input_sha256)||
    !counts.every(k=>count(d[k]))||Number(d.scored_episodes)+Number(d.incomplete_closed_episodes)!==d.closed_episodes||
    d.account_history_completeness_verified!==false||d.strategy_attribution_verified!==false||d.execution_authorized!==false||
    (d.status==="INVALID_BATCH"&&d.scored_episodes!==0))throw Error("Invalid episode evidence");
 let metrics:EpisodeMetrics|null=null;
 if(d.scored_episodes===0){
    if(d.metrics!==null)throw Error("No scorable episode sample");
 }else{
    const p=d.metrics;
    if(!rec(p)||!count(p.episode_count)||p.episode_count!==d.scored_episodes||!count(p.wins)||!count(p.losses)||!count(p.breakeven)||p.wins+p.losses+p.breakeven!==p.episode_count||
       !finite(p.win_rate)||p.win_rate!==p.wins/p.episode_count||
       !finite(p.net_pnl)||!finite(p.gross_pnl)||!finite(p.reported_costs)||!finite(p.expectancy)||
       (p.losses>0?(p.profit_factor_status!=="FINITE"||!finite(p.profit_factor)||p.profit_factor<0):
          p.profit_factor!==null||p.profit_factor_status!==(p.wins>0?"NO_LOSSES":"NO_WINS_OR_LOSSES")))throw Error("Invalid episode metrics");
    metrics={episode_count:p.episode_count,wins:p.wins,losses:p.losses,breakeven:p.breakeven,win_rate:p.win_rate,
      net_pnl:p.net_pnl,gross_pnl:p.gross_pnl,reported_costs:p.reported_costs,expectancy:p.expectancy,
      profit_factor:p.profit_factor as number|null,profit_factor_status:String(p.profit_factor_status)};
 }
 return {skill_id:d.skill_id,rule_version:d.rule_version,status:d.status,history_window_start_utc:d.history_window_start_utc,history_window_end_utc:d.history_window_end_utc,input_sha256:d.input_sha256,
    ...Object.fromEntries(counts.map(k=>[k,d[k]])),metrics,account_history_completeness_verified:false,strategy_attribution_verified:false,execution_authorized:false} as EpisodeReview;
}
