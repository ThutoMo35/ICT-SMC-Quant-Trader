export default function PortfolioPanel({telemetry}:{telemetry?:Record<string,unknown>}){
 if(!telemetry)return <p>Broker telemetry unavailable.</p>;
 const fields=[["account_count","Observed accounts"],["account_snapshots","Account snapshots"],["closed_trades","Closed trades"],["unattributed_trades","Unattributed trades"],["trades_with_incomplete_costs","Incomplete cost records"],["net_pnl_status","PnL evidence status"]];
 return <dl>{fields.map(([key,label])=><div key={key}><dt>{label}</dt><dd>{String(telemetry[key]??"Unavailable")}</dd></div>)}</dl>;
}
