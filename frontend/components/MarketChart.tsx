"use client";
import {useEffect,useState,useCallback,useRef} from "react";
import {invalidateRequestEpoch} from "@/lib/request-epoch";
import {Chart,ChartQuery,chartPath,projectChart,validSeries} from "@/lib/chart-contract";
import {formatVerifiedUtc} from "@/lib/timezone-view";
type Series={symbol:string;timeframe:string};
export default function MarketChart({displayZone=null}:{displayZone?:string|null}){
 const [data,setData]=useState<Chart|null>(null),[error,setError]=useState(""),[loading,setLoading]=useState(false),[count,setCount]=useState(96),[selected,setSelected]=useState<number|null>(null);
 const [source,setSource]=useState<"bundled"|"native">("bundled"),[series,setSeries]=useState<Series[]>([]),[choice,setChoice]=useState("");
 const epoch=useRef(0);
 const chartScroll=useRef<HTMLDivElement>(null);
 // Start a newly loaded or resized bar window at the most recent candles.
 // Candle inspection does not reset the reader's horizontal position.
 useEffect(()=>{const el=chartScroll.current;if(el&&data)el.scrollLeft=el.scrollWidth-el.clientWidth;},[data,count]);
 const load=useCallback(async()=>{
    const request=++epoch.current;
    setLoading(true);setError("");setData(null);setSelected(null);
    try{
      if(source==="native"&&!choice){
        setSeries([]);
        const r=await fetch("/api/native-evidence",{cache:"no-store",signal:AbortSignal.timeout(10000)});
        const d=await r.json();
        if(!r.ok||d.market_archive_status!=="local_market_archive_observed"||d.market_invalid_receipts!==0||!Array.isArray(d.market_series))throw Error("Native archive unavailable or incomplete. No chart displayed.");
        const available:Series[]=d.market_series.filter((s:Record<string,unknown>)=>s&&validSeries(s.symbol,s.timeframe)&&typeof s.closed_bars==="number"&&s.closed_bars>0).map((s:Series)=>({symbol:s.symbol,timeframe:s.timeframe}));
        if(request===epoch.current){setSeries(available);if(!available.length)setError("No native closed-candle series available.");}
        return;
      }
      const selectedSeries=series.find(s=>JSON.stringify([s.symbol,s.timeframe])===choice);
      if(source==="native"&&!selectedSeries)throw Error("Select an available native series.");
      const query:ChartQuery=source==="bundled"?{source:"bundled"}:{source:"native",...selectedSeries!};
      const r=await fetch(chartPath(query),{cache:"no-store",signal:AbortSignal.timeout(10000)});
      const body=await r.json();
      const d=r.ok?projectChart(body,query):null;
      if(!d)throw Error(source==="native"?"Selected native chart unavailable or invalid. No fallback displayed.":"Historical chart unavailable");
      if(request===epoch.current)setData(d);
    }catch(e){if(request===epoch.current)setError(e instanceof Error?e.message:"Chart unavailable");}
    finally{if(request===epoch.current)setLoading(false);}
 },[source,choice,series]);
 // The catalogue load updates series; do not loop on that update. The selected
 // query is driven only by source and explicit choice.
 const loadRef=useRef(load);loadRef.current=load;
 useEffect(()=>{void loadRef.current();return()=>{invalidateRequestEpoch(epoch);}},[source,choice]);
 const changeSource=(value:"bundled"|"native")=>{if(value===source)return;epoch.current++;setData(null);setError("");setSeries([]);setChoice("");setSource(value);};
 const changeChoice=(value:string)=>{if(value===choice)return;epoch.current++;setData(null);setError("");setChoice(value);};
 const bars=data?.bars.slice(-count)??[];
 const pd=data?.premium_discount; const plotted=pd?.status==="mapped"&&Number.isFinite(pd.low)&&Number.isFinite(pd.high)&&Number.isFinite(pd.equilibrium);
 const low=Math.min(...bars.map(b=>b.low),...(plotted?[pd!.low!]:[])),high=Math.max(...bars.map(b=>b.high),...(plotted?[pd!.high!]:[]));
 const y=(p:number)=>20+(high-p)/Math.max(high-low,Math.abs(high)*1e-10,1e-12)*235;
 const dx=680/Math.max(bars.length,1), x=(i:number)=>40+(i+.5)*dx;
 const current=bars[selected??bars.length-1];
 const native=data?.source_type==="local_native_unattested";
 const candleTime=(value:string)=>native?value:formatVerifiedUtc(value,displayZone);
 const formatPrice=(p:number)=>p.toLocaleString("en-US",{useGrouping:false,maximumFractionDigits:Math.abs(p)<10?8:Math.abs(p)<1000?5:2});
 return <section><h3>Historical candlestick chart</h3><p>Not live quotes. No order entry.</p><label>Chart source <select value={source} onChange={e=>changeSource(e.target.value as "bundled"|"native")}><option value="bundled">Bundled BTCUSDT historical fixture</option><option value="native">Native MT5 demo archive</option></select></label>{source==="native"&&<><label>Native series <select value={choice} onChange={e=>changeChoice(e.target.value)}><option value="">Select available series</option>{series.map(s=><option key={JSON.stringify([s.symbol,s.timeframe])} value={JSON.stringify([s.symbol,s.timeframe])}>{s.symbol} · {s.timeframe}</option>)}</select></label><button disabled={loading} onClick={()=>{if(choice)changeChoice("");else void load();}}>Refresh available series</button></>}<button onClick={()=>void load()} disabled={loading}>Reload chart</button><label className="inline-field">Visible bars <select value={count} onChange={e=>{setCount(Number(e.target.value));setSelected(null)}}>{[48,96,192].map(n=><option key={n}>{n}</option>)}</select></label><p role="status">{loading?"Loading historical candles…":error}</p>
 {data&&bars.length>0&&<><p>{data.symbol} · {data.timeframe} · {data.source} · {data.total_rows} total bars</p><p>Venue: {data.venue}</p>{native&&<p>Archived observation (UTC): {data.observed_at_utc} · Age at review: {data.observation_age_seconds} seconds · Closed bars {data.total_rows} / {data.requested_bars} · {data.series_status} · Nonuniform intervals: {data.nonuniform_bar_intervals}. Historical quote status: {data.quote_status_at_observation}. Current quote freshness and UTC server-time mapping unverified. Not eligible for strategy execution.</p>}<p className="surface-note">On narrow screens, scroll the chart horizontally to inspect earlier candles. The price scale and latest candles are on the right.</p><div ref={chartScroll} className="chart-scroll" role="region" aria-label="Scrollable historical candlestick chart" tabIndex={0} onKeyDown={e=>{if(e.target!==e.currentTarget)return;if(e.key==="Home"||e.key==="End"){e.preventDefault();e.currentTarget.scrollLeft=e.key==="Home"?0:e.currentTarget.scrollWidth-e.currentTarget.clientWidth;}}}><svg viewBox="0 0 800 285" width="100%" role="img" aria-label={`Historical ${data.symbol} candlesticks`}>{[0,.25,.5,.75,1].map(f=><g key={f}><line x1="34" x2="720" y1={y(low+f*(high-low))} y2={y(low+f*(high-low))} stroke="#29445a"/><text x="725" y={y(low+f*(high-low))+4} fill="#b9cde0" fontSize="12">{formatPrice(low+f*(high-low))}</text></g>)}{plotted&&<g aria-label="Latest confirmed premium and discount zones"><rect x="590" width="130" y={y(pd!.high!)} height={Math.max(0,y(pd!.equilibrium!)-y(pd!.high!))} fill="#c25a6b" opacity=".18"/><rect x="590" width="130" y={y(pd!.equilibrium!)} height={Math.max(0,y(pd!.low!)-y(pd!.equilibrium!))} fill="#49d8ad" opacity=".18"/><line x1="590" x2="720" y1={y(pd!.equilibrium!)} y2={y(pd!.equilibrium!)} stroke="#eecb66" strokeDasharray="5 4"/></g>}{bars.map((b,i)=>{const c=b.close>=b.open?"#49d8ad":"#f17b8e";return <g key={b.timestamp} onClick={()=>setSelected(i)}><line x1={x(i)} x2={x(i)} y1={y(b.high)} y2={y(b.low)} stroke={c}/><rect x={x(i)-dx*.3} y={Math.min(y(b.open),y(b.close))} width={Math.max(dx*.6,1)} height={Math.max(Math.abs(y(b.open)-y(b.close)),1)} fill={c}/><rect x={x(i)-dx/2} y="15" width={dx} height="250" fill="transparent" style={{cursor:"pointer"}}/></g>})}</svg></div><p>Latest confirmed PD range: {pd?.status??"unavailable"}{plotted?" · Discount "+pd!.low+"–"+pd!.equilibrium+" · Premium "+pd!.equilibrium+"–"+pd!.high+" · as of "+data.pd_as_of:""}. {native?"Native server-time mapping unverified; no derived zones.":"Latest observation only, not historical availability of these levels."}</p>
 <label>Inspect candle <select aria-label="Inspect candle" value={selected??bars.length-1} onChange={e=>setSelected(Number(e.target.value))}>{bars.map((b,i)=><option key={b.timestamp} value={i}>{candleTime(b.timestamp)}</option>)}</select></label>
 {current&&<p>O {current.open} · H {current.high} · L {current.low} · C {current.close} · {native?"MT5 tick volume":"Traded base volume"} {current.volume}</p>}<p>{candleTime(bars[0].timestamp)} to {candleTime(bars.at(-1)!.timestamp)} ({native?"raw broker server timestamps; not UTC":displayZone??"UTC"})</p><details><summary>{native?"Receipt digest":"UTC range and dataset digest"}</summary>{!native&&<p>{bars[0].timestamp} to {bars.at(-1)?.timestamp} UTC</p>}<code>{data.digest}</code></details></>}
 </section>;
}
