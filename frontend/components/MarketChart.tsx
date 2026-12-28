"use client";
import {useEffect,useState,useCallback} from "react";
type Bar={timestamp:string;open:number;high:number;low:number;close:number;volume:number};
type Chart={symbol:string;timeframe:string;source:string;digest:string;total_rows:number;live:false;bars:Bar[];premium_discount?:{status:string;low?:number;high?:number;equilibrium?:number;price_location?:string};pd_as_of?:string};
export default function MarketChart(){
 const [data,setData]=useState<Chart|null>(null),[error,setError]=useState(""),[loading,setLoading]=useState(false),[count,setCount]=useState(96),[selected,setSelected]=useState<number|null>(null);
 const load=useCallback(async()=>{setLoading(true);setError("");try{
    const r=await fetch("/api/chart",{cache:"no-store",signal:AbortSignal.timeout(10000)});
    const d=await r.json();if(!r.ok||d.live!==false||!Array.isArray(d.bars)||!d.bars.length)throw Error("Historical chart unavailable");
    setData(d);setSelected(null);
  }catch(e){setData(null);setError(e instanceof Error?e.message:"Chart unavailable");}finally{setLoading(false)}},[]);
 useEffect(()=>{void load()},[load]);
 const bars=data?.bars.slice(-count)??[];
 const pd=data?.premium_discount; const plotted=pd?.status==="mapped"&&Number.isFinite(pd.low)&&Number.isFinite(pd.high)&&Number.isFinite(pd.equilibrium);
 const low=Math.min(...bars.map(b=>b.low),...(plotted?[pd!.low!]:[])),high=Math.max(...bars.map(b=>b.high),...(plotted?[pd!.high!]:[]));
 const y=(p:number)=>20+(high-p)/Math.max(high-low,1)*235;
 const dx=680/Math.max(bars.length,1), x=(i:number)=>40+(i+.5)*dx;
 const current=bars[selected??bars.length-1];
 return <section><h3>Historical candlestick chart</h3><p>Not live quotes. No order entry.</p><button onClick={()=>void load()} disabled={loading}>Reload chart</button><label className="inline-field">Visible bars <select value={count} onChange={e=>{setCount(Number(e.target.value));setSelected(null)}}>{[48,96,192].map(n=><option key={n}>{n}</option>)}</select></label><p role="status">{loading?"Loading historical candles…":error}</p>
 {data&&bars.length>0&&<><p>{data.symbol} · {data.timeframe} · {data.source} · {data.total_rows} total bars</p><svg viewBox="0 0 800 285" width="100%" role="img" aria-label="Historical BTCUSDT candlesticks">{[0,.25,.5,.75,1].map(f=><g key={f}><line x1="34" x2="720" y1={y(low+f*(high-low))} y2={y(low+f*(high-low))} stroke="#29445a"/><text x="725" y={y(low+f*(high-low))+4} fill="#b9cde0" fontSize="12">{(low+f*(high-low)).toFixed(0)}</text></g>)}{plotted&&<g aria-label="Latest confirmed premium and discount zones"><rect x="590" width="130" y={y(pd!.high!)} height={Math.max(0,y(pd!.equilibrium!)-y(pd!.high!))} fill="#c25a6b" opacity=".18"/><rect x="590" width="130" y={y(pd!.equilibrium!)} height={Math.max(0,y(pd!.low!)-y(pd!.equilibrium!))} fill="#49d8ad" opacity=".18"/><line x1="590" x2="720" y1={y(pd!.equilibrium!)} y2={y(pd!.equilibrium!)} stroke="#eecb66" strokeDasharray="5 4"/></g>}{bars.map((b,i)=>{const c=b.close>=b.open?"#49d8ad":"#f17b8e";return <g key={b.timestamp} onClick={()=>setSelected(i)}><line x1={x(i)} x2={x(i)} y1={y(b.high)} y2={y(b.low)} stroke={c}/><rect x={x(i)-dx*.3} y={Math.min(y(b.open),y(b.close))} width={Math.max(dx*.6,1)} height={Math.max(Math.abs(y(b.open)-y(b.close)),1)} fill={c}/><rect x={x(i)-dx/2} y="15" width={dx} height="250" fill="transparent" style={{cursor:"pointer"}}/></g>})}</svg><p>Latest confirmed PD range: {pd?.status??"unavailable"}{plotted?" · Discount "+pd!.low+"–"+pd!.equilibrium+" · Premium "+pd!.equilibrium+"–"+pd!.high+" · as of "+data.pd_as_of:""}. Latest observation only, not historical availability of these levels.</p>
 <label>Inspect candle <select aria-label="Inspect candle" value={selected??bars.length-1} onChange={e=>setSelected(Number(e.target.value))}>{bars.map((b,i)=><option key={b.timestamp} value={i}>{b.timestamp}</option>)}</select></label>
 {current&&<p>O {current.open} · H {current.high} · L {current.low} · C {current.close} · Volume {current.volume}</p>}<p>{bars[0].timestamp} to {bars.at(-1)?.timestamp} (UTC)</p><details><summary>Dataset digest</summary><code>{data.digest}</code></details></>}
 </section>;
}
