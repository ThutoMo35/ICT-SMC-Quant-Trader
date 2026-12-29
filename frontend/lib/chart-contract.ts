export const TIMEFRAMES=["D1","H4","H1","M30","M15","M1"] as const;
export type ChartQuery={source:"bundled"}|{source:"native";symbol:string;timeframe:string};
export const validSeries=(symbol:unknown,timeframe:unknown):boolean=>
 typeof symbol==="string"&&/^[A-Za-z0-9._#:+-]{1,80}$/.test(symbol)&&typeof timeframe==="string"&&TIMEFRAMES.some(t=>t===timeframe);
export function parseChartQuery(params:URLSearchParams):ChartQuery|null{
 const keys=[...params.keys()];
 if(!keys.length||(keys.length===1&&params.get("source")==="bundled"))return {source:"bundled"};
 const symbol=params.get("symbol"),timeframe=params.get("timeframe");
 if(keys.length!==3||new Set(keys).size!==3||keys.some(k=>!["source","symbol","timeframe"].includes(k))||params.get("source")!=="native"||!validSeries(symbol,timeframe))return null;
 return {source:"native",symbol:symbol!,timeframe:timeframe!};
}
export function chartPath(query:ChartQuery):string{
 return query.source==="bundled"?"/api/chart":"/api/chart?"+new URLSearchParams(query);
}
export type Bar={timestamp:string;open:number;high:number;low:number;close:number;volume:number};
export type Chart={symbol:string;timeframe:string;source:string;source_type:"bundled_historical"|"local_native_unattested";venue:string;digest:string;total_rows:number;live:false;execution_authorized:false;time_basis:"UTC"|"BROKER_SERVER_RAW_UNVERIFIED";volume_type:"TRADED_BASE_VOLUME"|"MT5_TICK_VOLUME";bars:Bar[];premium_discount:{status:string;low?:number;high?:number;equilibrium?:number;price_location?:string};pd_as_of?:string;requested_bars?:number;series_status?:string;nonuniform_bar_intervals?:number;observed_at_utc?:string;observation_age_seconds?:number;quote_status_at_observation?:string;current_quote_verified?:false;server_time_mapping_verified?:false;strategy_data_eligible?:false};
const record=(v:unknown):v is Record<string,unknown>=>!!v&&typeof v==="object"&&!Array.isArray(v);
const number=(v:unknown):v is number=>typeof v==="number"&&Number.isFinite(v);
const integer=(v:unknown):v is number=>number(v)&&Number.isSafeInteger(v)&&v>=0;
const utc=(v:unknown):v is string=>typeof v==="string"&&/(?:Z|\+00:00)$/.test(v)&&Number.isFinite(Date.parse(v));
/** Validate and explicitly project the bounded read-only chart. Never return the raw backend response. */
export function projectChart(value:unknown,query:ChartQuery):Chart|null{
 if(!record(value))return null;
 const d=value,native=query.source==="native",symbol=native?query.symbol:"BTCUSDT",timeframe=native?query.timeframe:"M15";
 if(d.symbol!==symbol||d.timeframe!==timeframe||d.source_type!==(native?"local_native_unattested":"bundled_historical")||d.time_basis!==(native?"BROKER_SERVER_RAW_UNVERIFIED":"UTC")||d.volume_type!==(native?"MT5_TICK_VOLUME":"TRADED_BASE_VOLUME")||d.live!==false||d.execution_authorized!==false||typeof d.digest!=="string"||!/^[a-f0-9]{64}$/.test(d.digest)||!integer(d.total_rows)||!Array.isArray(d.bars)||!d.bars.length||d.bars.length>192||d.bars.length!==Math.min(d.total_rows,192))return null;
 const bars:Bar[]=[];let last=-Infinity;
 for(const b of d.bars){
  if(!record(b)||typeof b.timestamp!=="string"||![b.open,b.high,b.low,b.close,b.volume].every(number))return null;
  const {timestamp,open,high,low,close,volume}=b as Bar;
  let t:number;
  if(native){if(!/^\d{1,16}$/.test(timestamp)||!integer(Number(timestamp))||Number(timestamp)<=0||!integer(volume))return null;t=Number(timestamp);}
  else {if(!utc(timestamp))return null;t=Date.parse(timestamp);}
  if(t<=last||low<=0||low>Math.min(open,close)||high<Math.max(open,close)||volume<0)return null;
  last=t;bars.push({timestamp,open,high,low,close,volume});
 }
 let pd:Chart["premium_discount"]={status:"unavailable"};
 const base:Chart={symbol,timeframe,source:native?"Local MT5 demo archive (unattested)":"Bundled historical Binance USDT-M fixture",source_type:native?"local_native_unattested":"bundled_historical",venue:native?"MT5 demo broker (configured local scope)":"Binance USDT-M",time_basis:native?"BROKER_SERVER_RAW_UNVERIFIED":"UTC",volume_type:native?"MT5_TICK_VOLUME":"TRADED_BASE_VOLUME",digest:d.digest,total_rows:d.total_rows,live:false,execution_authorized:false,bars,premium_discount:pd};
 if(native){
  if(!integer(d.requested_bars)||d.requested_bars>320||d.requested_bars<d.total_rows||!integer(d.nonuniform_bar_intervals)||d.nonuniform_bar_intervals>=d.total_rows||!utc(d.observed_at_utc)||!integer(d.observation_age_seconds)||!["server_clock_fresh","stale","unavailable"].includes(String(d.quote_status_at_observation))||d.current_quote_verified!==false||d.server_time_mapping_verified!==false||d.strategy_data_eligible!==false||d.series_status!==(d.total_rows===d.requested_bars?"requested_count_observed":"partial"))return null;
  return {...base,requested_bars:d.requested_bars,series_status:String(d.series_status),nonuniform_bar_intervals:d.nonuniform_bar_intervals,observed_at_utc:d.observed_at_utc,observation_age_seconds:d.observation_age_seconds,quote_status_at_observation:String(d.quote_status_at_observation),current_quote_verified:false,server_time_mapping_verified:false,strategy_data_eligible:false};
 }
 if(record(d.premium_discount)){
  const z=d.premium_discount;
  if(z.status==="mapped"&&number(z.low)&&number(z.high)&&number(z.equilibrium)&&z.low<=z.equilibrium&&z.equilibrium<=z.high&&utc(d.pd_as_of)){
   pd={status:"mapped",low:z.low,high:z.high,equilibrium:z.equilibrium,price_location:typeof z.price_location==="string"?z.price_location:undefined};
   return {...base,premium_discount:pd,pd_as_of:d.pd_as_of};
  }
 }
 return base;
}
