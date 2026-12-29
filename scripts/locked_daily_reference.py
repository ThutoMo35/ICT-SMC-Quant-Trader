"""Static ZIP read; locked daily reference strategies; no attachment code executes."""
import argparse,csv,zipfile,datetime,math,json,statistics,hashlib,re
from pathlib import Path
from collections import Counter
SPLIT=datetime.date(2016,1,1)
RULES=('ema50_200','momentum252')
COSTS=(12,20) # bps round trip; adverse carry stress 1bp/calendar day
RISK=.005
CARRY=.0001
def parse(z,info):
 raw=z.read(info)
 rows=[(datetime.date.fromisoformat(r['date']),*(float(r[k]) for k in ('open','high','low','close'))) for r in csv.DictReader(raw.decode().splitlines())]
 if len(rows)<253 or any(not all(math.isfinite(v) and v>0 for v in x[1:]) or x[2]<max(x[1],x[3],x[4]) or x[3]>min(x[1],x[2],x[4]) for x in rows) or any(b[0]<=a[0] for a,b in zip(rows,rows[1:])):raise ValueError('invalid OHLC chronology')
 return rows,hashlib.sha256(raw).hexdigest()
def features(rows):
 n=len(rows);c=[r[4] for r in rows];atr=[];e50=e200=c[0];sig={r:[None]*n for r in RULES};trs=[]
 for i,(dt,o,h,l,cl) in enumerate(rows):
  prev=c[i-1] if i else o;trs.append(max(h-l,abs(h-prev),abs(l-prev)))
  atr.append(statistics.mean(trs[-14:]) if i>=13 else None)
  e50+=2/51*(cl-e50);e200+=2/201*(cl-e200)
  if i>=199:sig['ema50_200'][i]=1 if e50>e200 else -1 if e50<e200 else 0
  if i>=252:sig['momentum252'][i]=1 if cl>c[i-252] else -1 if cl<c[i-252] else 0
 return atr,sig
def stop_fill(direction,stop,o,h,l):
 if direction==1:return min(o,stop) if l<=stop else None
 if direction==-1:return max(o,stop) if h>=stop else None
 raise ValueError('invalid direction')
def replay(rows,atr,signal,start,end,cost,trail=None):
 # Trade boundary exits at opening of end index; no final closing price used.
 cash=1.;peak=1.;last_mark=1.;dd=0.;marks=[];episodes=[];reasons=Counter();position=None
 fee=cost/20000
 trail_updates=0; activated_episodes=0
 def mark(equity):
  nonlocal peak,dd,last_mark
  if equity<=0 or not math.isfinite(equity):raise ValueError('nonpositive wealth')
  peak=max(peak,equity);dd=max(dd,1-equity/peak)
  marks.append(equity/last_mark-1);last_mark=equity
 def exit_at(px,why):
  nonlocal cash,position,peak,dd
  p=position
  cash+=p['qty']*p['d']*(px-p['entry'])-p['notional']*fee
  episodes.append((cash-p['before'])/p['before']);reasons[why]+=1;position=None
  if cash<=0:raise ValueError('equity <=0')
  peak=max(peak,cash);dd=max(dd,1-cash/peak)
 for i in range(start,end+1):
  date,o,h,l,c=rows[i]
  gap=(date-rows[i-1][0]).days
  stopped_at_open=False
  if position:
   cash-=position['notional']*CARRY*gap
   # Adverse opening gap exits old stop before signal changes.
   if position['d']*(o-position['stop'])<=0:
    exit_at(o,'trailing_gap_stop' if position['ratcheted'] else 'gap_stop');stopped_at_open=True
   elif i==end:exit_at(o,'boundary')
   elif signal[i-1]!=position['d']:exit_at(o,'signal_exit')
  if i==end:
   mark(cash);break
  # No immediate reentry after a gap stop or major observed data gap.
  # For ordinary intraday stops, fresh signal may enter next day.
  if position is None and not stopped_at_open and signal[i-1] in (-1,1) and atr[i-1] and gap<=7:
   d=signal[i-1];dist=3*atr[i-1];stop=o-d*dist
   if stop>0:
    before=cash
    notional=min(cash,cash*RISK/(dist/o+2*fee))
    position={'entry':o,'d':d,'stop':stop,'qty':notional/o,'before':before,'notional':notional,'initial_dist':dist,'trail_active':False,'ratcheted':False}
    cash-=notional*fee
  if position:
   px=stop_fill(position['d'],position['stop'],o,h,l)
   if px is not None:exit_at(px,'trailing_intraday_stop' if position['ratcheted'] else 'intraday_stop')
  # The existing stop was checked first; proposed new stop becomes effective
  # only on the next available bar. Activation uses completed close, never
  # the day's high or low to avoid unknown intrabar sequence.
  if trail and position and atr[i] and atr[i]>0:
   p=position;d=p['d'];activation,multiple=trail
   if not p['trail_active'] and d*(c-p['entry'])>=activation*p['initial_dist']:
    p['trail_active']=True;activated_episodes+=1
   if p['trail_active']:
    distance=multiple*atr[i];candidate=c-d*distance
    if candidate>0 and d*(candidate-p['stop'])>0 and d*(candidate-p['stop'])>=.1*distance:
     p['stop']=candidate;p['ratcheted']=True;trail_updates+=1
  eq=cash+(position['qty']*position['d']*(c-position['entry']) if position else 0)
  mark(eq)
 # Sample includes synthetic boundary opening mark; disclose annualization indicative.
 days=max(1,(rows[end][0]-rows[start][0]).days);cagr=cash**(365/days)-1
 m=statistics.mean(marks);sd=statistics.stdev(marks) if len(marks)>1 else 0.
 downside=math.sqrt(statistics.mean(min(0,r)**2 for r in marks))
 wins=[r for r in episodes if r>0];loss=[-r for r in episodes if r<0]
 pf=sum(wins)/sum(loss) if loss else None
 b=statistics.mean(wins)/statistics.mean(loss) if wins and loss else None
 wr=len(wins)/len(episodes) if episodes else None
 result={'first_entry_eligible':str(rows[start][0]),'end_boundary_open':str(rows[end][0]),'daily_marks':len(marks),
  'trades':len(episodes),'win_rate':wr,'return':cash-1,'cagr':cagr,'drawdown':dd,
  'profit_factor':pf,'sharpe':m/sd*math.sqrt(252) if sd else None,'sortino':m/downside*math.sqrt(252) if downside else None,
  'calmar':cagr/dd if dd else None,'kelly_diagnostic':wr-(1-wr)/b if b else None,'exit_reasons':dict(reasons)}
 if trail is not None:result.update(trail_updates=trail_updates,trail_activated_episodes=activated_episodes)
 return result

def qualifies(result):
 return all(v['trades']>=30 and v['return']>0 and (v['profit_factor'] or 0)>=1.15 and (v['sharpe'] or 0)>=.5 and v['drawdown']<=.08 for v in result.values())
def run(archive):
 if archive.is_symlink() or not archive.is_file() or archive.stat().st_size>64*1024*1024:raise ValueError("invalid or oversized reference archive")
 out={'protocol':'locked daily EMA50/200 and trailing 252-session momentum direction; 3x ATR14 initial stop based on prior close; next open entry/exit; stop-first gap open at adverse price; 0.5% nominal risk cap <=1x notional; fixed fraction, no recovery sizing; both 12 and 20 bps roundtrip; 1bp adverse financing per calendar day held; no parameter selection. Each split independently starts flat and closes at boundary open; no intraday path or actual bid/ask; closure and close-mark DD, not intraday MTM. 2016+ is previously observed retrospective reference, not untouched or prospective. Qualification screen both splits at 20bps: >=30 trades, positive net, PF>=1.15, Sharpe>=.5, DD<=8%; no actual promotion.',
 'zip_sha256':hashlib.sha256(archive.read_bytes()).hexdigest(),'data_source':'owner-provided ZIP, upstream provider/venue/timezone/adjustment not independently verified; labels GCUSD, IXIC, USO, UUP not executable spot/futures/index proxies; EURUSD pre-1999 excluded; no BTC in daily archive','assets':{}}
 with zipfile.ZipFile(archive) as z:
  for info in z.infolist():
   match=re.fullmatch(r'forex-intelligence/data/([A-Z0-9]{2,12})_D1\.csv',info.filename)
   if not match:continue
   sym=match[1]
   if sym in out['assets'] or len(out['assets'])>=50 or info.file_size>16*1024*1024:raise ValueError('invalid reference member')
   rows,digest=parse(z,info)
   raw_count=len(rows);raw_first=str(rows[0][0]);raw_last=str(rows[-1][0])
   if sym=='EURUSD':rows=[r for r in rows if r[0]>=datetime.date(1999,1,1)]
   atr,signals=features(rows);split=next(i for i,r in enumerate(rows) if r[0]>=SPLIT)
   gaps=[(b[0]-a[0]).days for a,b in zip(rows,rows[1:])]
   results={}
   for rule in RULES:
    r={}
    for cost in COSTS:
     r[str(cost)]={'pre2016':replay(rows,atr,signals[rule],253,split,cost),'2016plus':replay(rows,atr,signals[rule],split,len(rows)-1,cost)}
    r['reference_qualifies']=qualifies(r['20']);results[rule]=r
   out['assets'][sym]={'sha256':digest,'raw_count':raw_count,'raw_first':raw_first,'raw_last':raw_last,'used_count':len(rows),'used_first':str(rows[0][0]),'max_gap_days':max(gaps),'gaps_gt7':sum(g>7 for g in gaps),'results':results}
 if not out['assets']:raise ValueError('no supported daily reference datasets')
 return out

def main():
 p=argparse.ArgumentParser(description=__doc__);p.add_argument('archive',type=Path);p.add_argument('output',type=Path);a=p.parse_args()
 out=run(a.archive)
 with a.output.open('x',encoding='utf-8') as f:json.dump(out,f,indent=2,allow_nan=False)
 for name,v in out['assets'].items():
  print(name,[(r,round(q['20']['pre2016']['return']*100,2),round(q['20']['2016plus']['return']*100,2),round(q['20']['2016plus']['drawdown']*100,2),round(q['20']['2016plus']['sharpe'] or 0,2),q['20']['2016plus']['trades'],q['reference_qualifies']) for r,q in v['results'].items()])
if __name__=='__main__':main()
