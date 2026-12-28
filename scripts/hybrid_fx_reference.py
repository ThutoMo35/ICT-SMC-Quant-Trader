"""Offline FRED indicative daily benchmark; not ICT execution. No orders."""
import csv,datetime,math,statistics,json,hashlib,urllib.request,os
from pathlib import Path
import argparse
parser=argparse.ArgumentParser()
parser.add_argument('source',type=Path)
parser.add_argument('output',type=Path)
a=parser.parse_args()
url='https://fred.stlouisfed.org/graph/fredgraph.csv?id=DEXJPUS,DEXUSUK,DEXSZUS,DEXCAUS,DEXUSAL,DEXUSEU,DEXUSNZ&cosd=1971-01-01&coed=2026-12-24'
raw=a.source.read_bytes()
rows=list(csv.DictReader(raw.decode().splitlines()))
series={'USDJPY':'DEXJPUS','GBPUSD':'DEXUSUK','USDCHF':'DEXSZUS','USDCAD':'DEXCAUS','AUDUSD':'DEXUSAL','EURUSD':'DEXUSEU','NZDUSD':'DEXUSNZ'}
dates=[];quotes={s:[] for s in series}
for row in rows:
 if all(row[c] not in ('','.') for c in series.values()):
  dates.append(datetime.date.fromisoformat(row['observation_date']))
  for s,c in series.items(): quotes[s].append(float(row[c]))
N=len(dates)
cost=.0003
rules={'trend_10_40':(10,40,1),'trend_20_100':(20,100,1),'trend_50_200':(50,200,1),'reversion_5_20':(5,20,-1),'reversion_10_40':(10,40,-1),'cash':(1,1,0)}
def signals(p,rule):
 fast,slow,direction=rule
 result=[0]*N
 for i in range(slow+1,N):
  if (dates[i-1]-dates[i-2]).days>4: continue
  j=i-1
  result[i]=(1 if sum(p[j-fast:j])/fast>sum(p[j-slow:j])/slow else -1)*direction
 return result
def replay(p,s,a,b):
 daily=[];nav=peak=1.;dd=0.;trade=[];acc=0.;prev=0;changes=0
 for i in range(a,b):
  new=s[i]
  # Log returns, illustrative constant unit notional. Fee allocated to exit/entry trade.
  rr=new*math.log(p[i]/p[i-1])
  if new!=prev:
   changes+=1
   if prev: acc-=cost;trade.append(acc);acc=0.;rr-=cost
   if new: acc-=cost;rr-=cost
  if new: acc+=new*math.log(p[i]/p[i-1])
  prev=new
  if i==b-1 and prev: rr-=cost;acc-=cost;trade.append(acc)
  daily.append(rr);nav*=math.exp(rr);peak=max(peak,nav);dd=max(dd,1-nav/peak)
 r=[math.expm1(x) for x in daily];m=statistics.mean(r);sd=statistics.stdev(r) if len(r)>1 else 0
 downs=math.sqrt(statistics.mean(min(0,x)**2 for x in r));cagr=math.exp(sum(daily)*252/len(daily))-1
 wins=[x for x in trade if x>0];loss=[-x for x in trade if x<0]
 winrate=len(wins)/len(trade) if trade else None
 payoff=statistics.mean(wins)/statistics.mean(loss) if wins and loss else None
 kelly=winrate-(1-winrate)/payoff if payoff else None
 return {'intervals':len(daily),'trades':len(trade),'wins':len(wins),'win_pct':100*winrate if winrate is not None else None,'net_return_pct':100*(nav-1),'max_drawdown_pct':100*dd,'cagr_pct':100*cagr,'sharpe':m/sd*math.sqrt(252) if sd else None,'sortino':m/downs*math.sqrt(252) if downs else None,'calmar':cagr/dd if dd else None,'profit_factor':sum(wins)/sum(loss) if loss else None,'kelly_diagnostic':kelly,'position_changes':changes}
def idx(y):return next((i for i,d in enumerate(dates) if d.year>=y),N)
def pick(p,ss,a,b):
 results={n:replay(p,s,a,b) for n,s in ss.items()}
 # Necessary hurdle +20 closed trades, positive net, annual Sharpe >=0.2.
 elig={n:v for n,v in results.items() if n!='cash' and v['trades']>=20 and v['net_return_pct']>0 and (v['sharpe'] or 0)>=.2}
 return (max(elig,key=lambda n:elig[n]['sharpe']) if elig else 'cash'),results
out={'dataset_url':url,'sha256':hashlib.sha256(raw).hexdigest(),'first':str(dates[0]),'last':str(dates[-1]),'common_rows':N,'cost_per_side':cost,'protocol':'daily noon quote only; signal ends i-2, position held i-1 to i; no forward fill. If already observed gap >4 days stand aside; unknown later gaps fully captured. One complete quote embargo on each selection; train 2010-2018; frozen pick by past net Sharpe hurdle; annual rolling prior five years; hybrid trades frozen/rolling agreement. Chronological simulated forward 2019-2026, split 2019-2022 and 2023-2026. Not prospective; no actual execution, spreads, swap, carry, broker margin or ICT scanner. Ex-post selection across markets invalid as proof. All strategies fixed before this run, but prior research already used overlapping windows. Diagnostic Kelly descriptive only, never used sizing.','results':{}}
for sym,p in quotes.items():
 ss={n:signals(p,r) for n,r in rules.items()}
 fixed='trend_20_100'
 champ,discovery=pick(p,ss,idx(2010),idx(2019)-1)
 rolling=[0]*N;hybrid=[0]*N;yearchoices={}
 for y in range(2019,2027):
  cand,_=pick(p,ss,idx(y-5),idx(y)-1)
  yearchoices[y]=cand
  for i in range(idx(y),idx(y+1)):
   rolling[i]=ss[cand][i];hybrid[i]=ss[champ][i] if ss[champ][i]==rolling[i] else 0
 modes={'baseline':ss[fixed],'frozen':ss[champ],'rolling':rolling,'hybrid_gate':hybrid}
 out['results'][sym]={'frozen_selection':champ,'historical_candidates':discovery,'yearly_rolling_selection':yearchoices,'forward':{n:replay(p,s,idx(2019),N) for n,s in modes.items()},'early_forward':{n:replay(p,s,idx(2019),idx(2023)) for n,s in modes.items()},'late_forward':{n:replay(p,s,idx(2023),N) for n,s in modes.items()}}
a.output.write_text(json.dumps(out,indent=2))
print('rows',N,'dates',dates[0],dates[-1])
for sym,o in out['results'].items():
 print(sym,o['frozen_selection'],[(n,round(v['net_return_pct'],2),round(v['max_drawdown_pct'],2),round(v['sharpe'] or 0,3),v['trades'],round(v['win_pct'] or 0,1)) for n,v in o['forward'].items()])
