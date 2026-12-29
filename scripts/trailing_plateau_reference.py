"""Locked trailing parameter reference; development selection, one previously-seen eval."""
import argparse,json,hashlib,zipfile,re,datetime,statistics
from pathlib import Path
from itertools import product
from scripts import locked_daily_reference as b
GRID=list(product((1.,1.5,2.),(2.,3.,4.)))
def key(p):return f'{p[0]:g}R_{p[1]:g}ATR'
def summarise(data):
 # Equal descriptive asset summary; not an investable portfolio.
 return {'assets':len(data),'positive_assets':sum(v['return']>0 for v in data.values()),'median_return':statistics.median(x['return'] for x in data.values()),'mean_return':statistics.mean(x['return'] for x in data.values()),
 'median_pf':statistics.median([v['profit_factor'] or 0 for v in data.values()]),'median_sharpe':statistics.median([v['sharpe'] or 0 for v in data.values()]),'median_drawdown':statistics.median(v['drawdown'] for v in data.values()),'worst_drawdown':max(v['drawdown'] for v in data.values()),'trades':sum(v['trades'] for v in data.values()),'turns':2*sum(v['trades'] for v in data.values()),'trail_updates':sum(v.get('trail_updates',0) for v in data.values()),'trail_activated':sum(v.get('trail_activated_episodes',0) for v in data.values()),'trail_exits':sum(v['exit_reasons'].get('trailing_intraday_stop',0)+v['exit_reasons'].get('trailing_gap_stop',0) for v in data.values())}
def load(archive):
 records={}
 with zipfile.ZipFile(archive) as z:
  for info in z.infolist():
   match=re.fullmatch(r'forex-intelligence/data/([A-Z0-9]{2,12})_D1\.csv',info.filename)
   if not match:continue
   sym=match[1]
   if sym in records or len(records)>=50 or info.file_size>16*1024*1024:raise ValueError('invalid member')
   rows,digest=b.parse(z,info)
   if sym=='EURUSD':rows=[r for r in rows if r[0]>=datetime.date(1999,1,1)]
   atr,sigs=b.features(rows);split=next(i for i,r in enumerate(rows) if r[0]>=b.SPLIT)
   records[sym]=(rows,atr,sigs,split,digest)
 return records
def sample(recs,rule,phase,cost,p):
 result={}
 for sym,(rows,atr,sigs,split,digest) in recs.items():
  start,end=(253,split) if phase=='development' else (split,len(rows)-1)
  result[sym]=b.replay(rows,atr,sigs[rule],start,end,cost,p)
 return {'by_asset':result,'summary':summarise(result)}
def neighbors(p):return [q for q in GRID if q==p or (q[0]==p[0] and abs(q[1]-p[1])==1) or (q[1]==p[1] and abs(q[0]-p[0])==.5)]
def pick(dev):
 # Require a contiguous local plateau, all neighbors positive and meeting same
 # modest cross-asset robustness floor. If no plateau qualifies, evaluate best
 # worst-neighbor median-return cell solely as a diagnostic, never promote.
 stats={key(p):dev[key(p)]['summary'] for p in GRID}
 candidates=[]
 for p in GRID:
  hood=[stats[key(q)] for q in neighbors(p)]
  robust=all(s['median_return']>0 and s['positive_assets']>=6 and s['median_pf']>=1.15 and s['median_sharpe']>=.5 and s['median_drawdown']<=.08 for s in hood)
  candidates.append({'parameters':p,'neighbors':[key(q) for q in neighbors(p)],'plateau_qualified':robust,'worst_neighbor_median_return':min(s['median_return'] for s in hood),'worst_neighbor_median_pf':min(s['median_pf'] for s in hood),'worst_neighbor_median_sharpe':min(s['median_sharpe'] for s in hood),'worst_neighbor_median_drawdown':max(s['median_drawdown'] for s in hood)})
 eligible=[c for c in candidates if c['plateau_qualified']]
 selected=max(eligible or candidates,key=lambda c:(c['worst_neighbor_median_return'],c['worst_neighbor_median_pf'],-c['worst_neighbor_median_drawdown'],tuple(-x for x in c['parameters'])))
 return selected,candidates
def main():
 p=argparse.ArgumentParser();p.add_argument('archive',type=Path);p.add_argument('output',type=Path);a=p.parse_args()
 if a.archive.is_symlink() or not a.archive.is_file() or a.archive.stat().st_size>64*1024*1024:raise ValueError("invalid reference archive")
 recs=load(a.archive)
 if not recs:raise ValueError("no reference data")
 result={'protocol':'Same prior locked daily reference, EMA50/200 and 252-session momentum. Grid activation 1,1.5,2 initial R; close-based 2,3,4 ATR14 trailing, step >=10% of distance; one-way ratchet after completed bar, effective next bar; existing stop gap-first; no same-bar retrospective stop. Same 0.5% fixed risk cap <=1x notional; costs 12/20bp round trip and 1bp adverse carry per calendar day. Development pre2016 20bp grid only; global per-rule plateau selection by worst local axial-neighbor median return (tie PF, DD, stable parameter order), robustness floor each neighbor positive median return, >=6 assets positive, median PF>=1.15, Sharpe>=.5, DD<=8%. Unqualified fallback evaluation diagnostic only. Freeze before retrospective 2016+ one comparison of selected vs no-trail baseline at both costs. Already observed reference, not untouched forward evidence; data source unverified/labels proxies, no actual fills or portfolio aggregation, no promotion.','archive_sha256':hashlib.sha256(a.archive.read_bytes()).hexdigest(),'data_hashes':{s:r[-1] for s,r in recs.items()},'grid':[list(p) for p in GRID],'development':{},'selection':{},'reference':{},'promotion_allowed':False,'execution_authorized':False}
 for rule in b.RULES:
  grid={key(p):sample(recs,rule,'development',20,p) for p in GRID}
  result['development'][rule]={'baseline':sample(recs,rule,'development',20,None),'grid':grid}
  chosen,candidates=pick(grid)
  result['selection'][rule]={'chosen':chosen,'candidates':candidates}
 selection_path=a.output.with_suffix('.selection.json')
 with selection_path.open('x',encoding='utf-8') as f:json.dump(result['selection'],f,indent=2,allow_nan=False)
 result['selection_sha256']=hashlib.sha256(selection_path.read_bytes()).hexdigest()
 for rule in b.RULES:
  chosen=tuple(result['selection'][rule]['chosen']['parameters'])
  result['reference'][rule]={str(c):{'baseline':sample(recs,rule,'reference',c,None),'selected':sample(recs,rule,'reference',c,chosen)} for c in (12,20)}
  # Exact no-trail replay equivalence independently regenerated on all assets.
  for sym,(rows,atr,sigs,split,_) in recs.items():
   for c in (12,20):
    v=b.replay(rows,atr,sigs[rule],split,len(rows)-1,c);t=result['reference'][rule][str(c)]['baseline']['by_asset'][sym]
    assert all(v[k]==t[k] for k in v)
 with a.output.open('x',encoding='utf-8') as f:json.dump(result,f,indent=2,allow_nan=False)
 for rule in b.RULES:
  print(rule,result['selection'][rule]['chosen'])
  for c,v in result['reference'][rule].items():print(c,[(name,s['summary']) for name,s in v.items()])
if __name__=='__main__':main()
