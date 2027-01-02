"""TickerLayer independent research replay; no placement or authorization.
Protected scanner source from c10d0bee8260e835d1c5cfcf376256b7ce3f8b6a.
"""
from ict_smc_quant.scanner import scan_bars
from ict_smc_quant.contracts import MarketBar
from ict_smc_quant.risk_advanced import closed_replay_metrics
import json,math,statistics,hashlib
from datetime import datetime,timezone,timedelta,date
from pathlib import Path
from collections import defaultdict
import argparse
parser=argparse.ArgumentParser()
parser.add_argument('source_dir',type=Path)
parser.add_argument('output',type=Path)
args=parser.parse_args()
ROOT=args.source_dir
TIME=timedelta(minutes=15)
dev0=date(2026,11,4); dev1=date(2026,11,25)
back0=date(2026,11,26); back1=date(2026,12,17)
fwd0=date(2026,12,18); fwd1=date(2026,12,27)
MIN=18; k=20
def summarize(trades):
    rets=[r[2] for r in trades];wins=[r for r in rets if r>0];losses=[-r for r in rets if r<0];eq=pk=1.;dd=0.
    for r in rets:eq*=math.exp(r);pk=max(pk,eq);dd=max(dd,1-eq/pk)
    return dict(n=len(rets),win_rate=len(wins)/len(rets) if rets else None,mean_net_log_bps=statistics.mean(rets)*10000 if rets else None,pf=sum(math.expm1(r) for r in wins)/sum(-math.expm1(-r) for r in losses) if losses else None,compounded_proxy_ret=eq-1,max_closed_dd=dd)
def run(sym):
    raw=json.loads((ROOT/(sym+'.json')).read_text())
    bars=[];bad=[];dups=0; seen=set()
    for r in sorted(raw,key=lambda x:x['t']):
        if r['t'] in seen:dups+=1;continue
        seen.add(r['t'])
        try:
            t=datetime.fromtimestamp(r['t']/1000,timezone.utc)
            o,h,l,c=map(float,[r['o'],r['h'],r['l'],r['c']])
            if not 0<l<=min(o,c)<=max(o,c)<=h:raise ValueError('invalid OHLC')
            # TickerLayer volume semantics unknown; do not assert exchange-traded volume.
            bars.append(MarketBar(sym,'TickerLayer','15m',t,t+TIME+timedelta(seconds=1),o,h,l,c,0,'unknown'))
        except Exception as e:bad.append(str(e))
    idx={b.timestamp:i for i,b in enumerate(bars)};cands=scan_bars(bars);by=defaultdict(list)
    for c in cands:by[idx[c.detected_at]].append(c)
    mid=len(bars)//2
    assert scan_bars(bars[:mid])==[c for c in cands if c.detected_at<=bars[mid-1].timestamp]
    # Signal must precede second-next-open by one full bar, then hold through fourth bar close.
    # No trades across missing intervals or beyond window. Reject opposite-side conflicts.
    opportunity=[]
    for i,cs in sorted(by.items()):
        if len({c.direction for c in cs})!=1 or i+5>=len(bars):continue
        if any(bars[j+1].timestamp-bars[j].timestamp!=TIME for j in range(i,i+5)):continue
        direction=1 if cs[0].direction=='bullish' else -1
        gross=direction*math.log(bars[i+5].close/bars[i+2].open)
        opportunity.append((i,i+5,gross,cs))
    def collect(s,e,cost,select):
        out=[];last=-1; decisions=0
        for i,j,gross,cs in opportunity:
            if i<=last or not s<=bars[i].timestamp.date()<=e or bars[j].timestamp.date()>e:continue
            decisions+=1
            c=select(i,cs)
            if c is None:continue
            out.append((i,j,gross-cost/10000,c.setup_type));last=j
        return out, decisions
    def pick(i,cs):
        return sorted(cs,key=lambda c:(-c.evidence_score,c.setup_type,c.direction))[0]
    report={}
    fams=sorted({c.setup_type for c in cands})
    for cost in (0,6,12):
        dev={}
        for fam in fams:
            trades,_=collect(dev0,dev1,cost,lambda i,cs,f=fam: next((c for c in cs if c.setup_type==f),None))
            dev[fam]=trades
        static={f:statistics.mean([x[2] for x in rows]) for f,rows in dev.items() if len(rows)>=MIN}
        # A frozen family only when dev positive; otherwise no trade. Hybrid combines 50% fixed dev and 50% trailing 20 matured independent family shadow returns; fewer than 10 recent samples -> frozen alone.
        family_hist={}
        for fam in fams:
            trades,_=collect(dev0,fwd1,cost,lambda i,cs,f=fam:next((c for c in cs if c.setup_type==f),None))
            family_hist[fam]=trades
        chosen=max(static,key=static.get) if static and max(static.values())>0 else None
        def frozen(i,cs):return next((c for c in cs if c.setup_type==chosen),None)
        def hybrid(i,cs):
            scores=[]
            for c in cs:
                f=c.setup_type
                if f not in static:continue
                history=[x[2] for x in family_hist[f] if x[1]<i][-k:]
                # Ensure all history outcomes close before signal; dev scores already frozen in evaluation.
                v=.5*static[f]+.5*statistics.mean(history) if len(history)>=10 else static[f]
                if v>0:scores.append((v,c.evidence_score,c.setup_type,c))
            return sorted(scores,key=lambda z:(-z[0],-z[1],z[2]))[0][-1] if scores else None
        d={'development':{f:summarize(ts) for f,ts in dev.items()},'frozen_family':chosen,'phases':{}}
        for name,s,e in [('development',dev0,dev1),('later_backtest',back0,back1),('forward_replay',fwd0,fwd1)]:
            ph={}
            for alg, fn in [('baseline',pick),('frozen',frozen),('hybrid',hybrid)]:
                if name=='development' and alg!='baseline':continue
                trades,opps=collect(s,e,cost,fn)
                ph[alg]={**summarize(trades),'eligible_decisions':opps,'abstentions':opps-len(trades),
                    'risk_metrics':closed_replay_metrics([(bars[j].timestamp+TIME-timedelta(microseconds=1),r) for _,j,r,_ in trades],s,e)}
            d['phases'][name]=ph
        report[str(cost)]=d
    return {'symbol':sym,'sha256':hashlib.sha256((ROOT/(sym+'.json')).read_bytes()).hexdigest(),'rows':len(bars),'invalid':len(bad),'duplicates':dups,'first':bars[0].timestamp.isoformat(),'last':bars[-1].timestamp.isoformat(),'gaps':sum((b.timestamp-a.timestamp)!=TIME for a,b in zip(bars,bars[1:])),'signals':len(cands),'eligible_opps':len(opportunity),'results':report}
out={sym:run(sym) for sym in ('XAUUSD','WTIUSD','US100','USDX')}
args.output.write_text(json.dumps(out,indent=2))
for s,v in out.items():
 print(s,v['rows'],v['first'],v['last'],v['gaps'],v['signals'],v['eligible_opps'])
 for p,z in v['results']['6']['phases'].items():
  print(p,[(k,r['n'],round(r['mean_net_log_bps'],2) if r['n'] else None,round(r['win_rate']*100,1) if r['n'] else None,round(r['compounded_proxy_ret']*100,2)) for k,r in z.items()])
 print('frozen',v['results']['6']['frozen_family'])
