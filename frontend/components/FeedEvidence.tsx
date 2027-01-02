"use client";
import {useState} from "react";
import receipt from "../../docs/research/2026-12-28-feed-crosscheck-summary.json";
export default function FeedEvidence(){
 const [asset,setAsset]=useState(receipt.footprints[0].instrument);
 const f=receipt.footprints.find(p=>p.instrument===asset)!;
 const fmt=(v:number|null|undefined)=>typeof v==="number"?v.toFixed(2):"Unavailable";
 return <section><h3>Recorded cross-source audit and footprints</h3><p>Archived research receipt, 28 December 2026 UTC. Not a live feed or independent-source certification.</p>
 <details><summary>Price-feed comparison results ({receipt.comparisons.length})</summary><div style={{overflowX:"auto"}}><table><thead><tr><th>Instrument</th><th>Sources</th><th>Matched</th><th>Median close difference (bps)</th><th>Timestamp verified</th><th>Within tolerance</th></tr></thead><tbody>{receipt.comparisons.map((c,i)=><tr key={i}><td>{c.instrument}</td><td>{c.primary} / {c.reference}</td><td>{c.matched}</td><td>{fmt(c.ohlc?.close?.median_abs_bps)}</td><td>{c.timestamp_verified?"Yes":"No — hypothesis only"}</td><td>{c.within_tolerance}</td></tr>)}</tbody></table></div><p>Matching data does not prove independent upstream sources. No consolidated executable quote.</p></details>
 <h4>Exchange aggressor footprint</h4><label>Footprint instrument <select value={asset} onChange={e=>setAsset(e.target.value)}>{receipt.footprints.map(p=><option key={p.instrument}>{p.instrument}</option>)}</select></label>
 <p>{f.venue} · {f.start} to {f.end} · {f.prints} aggregate prints · Delta {f.delta} · POC {f.poc_price}</p><p>Reported window complete: {f.window_complete?"yes":"no"}; independent coverage verified: {f.coverage_independently_verified?"yes":"no"}. Base-asset volume, not OTC FX trade flow.</p>
 <div style={{overflowX:"auto"}}><table><thead><tr><th>Price</th><th>Sell</th><th>Buy</th><th>Delta</th><th>Prints</th><th>Imbalance flags</th></tr></thead><tbody>{f.levels.map(l=><tr key={l.price}><td>{l.price}</td><td>{l.sell}</td><td>{l.buy}</td><td>{l.delta}</td><td>{l.prints}</td><td>{[l.diagonal_buy_imbalance?"buy":null,l.diagonal_sell_imbalance?"sell":null].filter(Boolean).join(", ")||"None"}</td></tr>)}</tbody></table></div><details><summary>Footprint source digest</summary><code>{f.source_sha256}</code></details>
 </section>
}
