import argparse, json, math, statistics as s, random, hashlib, pathlib
from datetime import datetime, timezone, date, timedelta
from zoneinfo import ZoneInfo
ROOT=pathlib.Path(__file__).resolve().parent
LONDON=ZoneInfo('Europe/London')
def load(input_dir=ROOT):
    a=[]; manifest=[]
    for p in sorted(input_dir.glob('source-*.json')):
        b=p.read_bytes(); arr=json.loads(b); a+=arr
        manifest.append({'file':p.name,'sha256':hashlib.sha256(b).hexdigest(),'rows':len(arr)})
    assert len(a)==18438
    assert len({r['t'] for r in a})==len(a)
    for r in a:
        assert all(math.isfinite(r[k]) and r[k]>0 for k in 'ohlc')
        assert r['l']<=min(r['o'],r['c'])<=max(r['o'],r['c'])<=r['h']
        assert r['t']%3600000==0
    return a,manifest
def trade(h):
    hi=max(h[8]['h'],h[9]['h']); lo=min(h[8]['l'],h[9]['l'])
    for j in (10,11):
        side=1 if h[j]['c']>hi else -1 if h[j]['c']<lo else 0
        if not side: continue
        entry=h[j+1]['o']; stop=lo if side==1 else hi
        if side*(entry-stop)<=0: return None
        exit=h[15]['c']
        for k in range(j+1,16):
            b=h[k]
            if side*(b['o']-stop)<=0:
                exit=b['o']; break
            if (b['l']<=stop if side==1 else b['h']>=stop):
                exit=stop; break
        return side*(exit-entry)/entry
    return None
def days(a,start,end):
    groups={}
    for r in a:
        dt=datetime.fromtimestamp(r['t']/1000,timezone.utc).astimezone(LONDON)
        groups.setdefault(dt.date(),{})[dt.hour]=r
    d=start; rows=[]; missing=[]
    while d<=end:
        if d.weekday()<5:
            h=groups.get(d,{})
            if all(k in h for k in range(8,16)):
                rows.append((d.isoformat(),trade(h)))
            else: missing.append(d.isoformat())
        d+=timedelta(days=1)
    return rows,missing
def metrics(rows,bp):
    t=[r-bp/10000 for _,r in rows if r is not None]
    if not t: return {'n':0}
    rets=[0 if r is None else .01*(r-bp/10000) for _,r in rows]
    wins=[r for r in t if r>0]; losses=[-r for r in t if r<0]
    equity=peak=1.; dd=0
    for r in rets:
        equity*=1+r; peak=max(equity,peak); dd=max(dd,1-equity/peak)
    cagr=equity**(252/len(rows))-1
    st=s.stdev(rets); downside=math.sqrt(s.mean(min(0,r)**2 for r in rets))
    # Circular block bootstrap five available chronological sessions, 3000 draws.
    rng=random.Random(72619); n=len(rows); means=[]
    for _ in range(3000):
        sample=[]
        for _ in range((n+4)//5):
            k=rng.randrange(n); sample.extend(rows[(k+j)%n][1] for j in range(5))
        vals=[r-bp/10000 for r in sample[:n] if r is not None]
        if vals: means.append(s.mean(vals)*1e4)
    means.sort()
    return dict(n=len(t),win_rate=len(wins)/len(t),net_expectancy_bps=s.mean(t)*1e4,
        profit_factor=sum(wins)/sum(losses) if losses else None, max_drawdown=dd,
        account_proxy_return=equity-1,sharpe=math.sqrt(252)*s.mean(rets)/st if st else None,
        sortino=math.sqrt(252)*s.mean(rets)/downside if downside else None,
        calmar=cagr/dd if dd else None,kelly=(len(wins)/len(t)-(1-len(wins)/len(t))*s.mean(losses)/s.mean(wins)) if wins and losses else None,
        ci95_bps=[means[int(.025*len(means))],means[int(.975*len(means))]])
def run(input_dir=ROOT):
    a,manifest=load(input_dir); report={'source':'TickerLayer historical EURUSD hourly forex UTC, six inclusive half-year windows 2024-01-01 to 2026-12-27, limit5000 ascending offset0, all next_offset null','manifest':manifest,'rows':len(a),'research_only':True,'execution_authorized':False}
    report['method'] = {
        'hypothesis':'Fixed EURUSD London opening-range continuation; no parameter fitting or retuning.',
        'range':'08:00–10:00 Europe/London with DST, use completed 08 and 09 hourly high/low',
        'entry':'First close at 11 or 12 outside range, next hourly open (zero-latency proxy); at most one trade per calendar date',
        'exit':'Opposite range edge stop; adverse opening gaps exit at that open; otherwise stop at first touched level, or 16:00 London close. No same signal-candle trades, no targets, no rollover.',
        'session_coverage':'Require complete 08–15 London hourly bars and report all missing weekdays; no holiday calendar or bid/ask verification.',
        'costs':'2bp total round trip base, 4/8bp stress; 0bp gross diagnostic only. Provider OHLC quotation side unknown; spread, slippage and commission not independently observed.',
        'risk':'1% equity notional allocated per trade, unlevered; no martingale. Return, maximum drawdown, annualized Sharpe/Sortino/Calmar calculated on daily equity proxy, not actual broker account. Annualization 252 sessions, zero risk-free; Kelly binary average-payoff estimate diagnostic only, no sizing authorization.',
        'uncertainty':'3000 circular blocks of 5 completed trading sessions, seed 72619; conditional per-trade net return percentile interval; missing sessions excluded transparently.',
        'locked_gate':'n>=100, net expectancy>0, 95% lower bound>0, PF>1.2 at 2bp AND net expectancy>0 at 4bp. No retuning or live promotion.',
        'windows':[['2024-01-01','2024-06-30'],['2024-07-01','2024-12-31'],['2025-01-01','2025-06-30'],['2025-07-01','2025-12-31'],['2026-01-01','2026-06-30'],['2026-07-01','2026-12-27']],
        'provider_params':{'asset_class':'forex','symbol':'EURUSD','multiplier':1,'timespan':'hour','sort':'asc','limit':5000,'offset':0},
        'source_rows_by_window':[3064,3092,3025,3102,3084,3071],
        'raw_manifest':'sha256 of each local JSON array chunk written with trailing newline; content preserved, source raw not redistributed.'
    }
    for label,start,end in [('development',date(2024,1,1),date(2025,12,31)),('locked',date(2026,1,1),date(2026,12,27))]:
        rows,missing=days(a,start,end); report[label]={'complete_sessions':len(rows),'missing_weekdays':missing,'first':rows[0][0],'last':rows[-1][0],'costs':{str(bp):metrics(rows,bp) for bp in (0,2,4,8)}}
    h=report['locked']['costs']; b=h['2']; report['qualified']=b['n']>=100 and b['net_expectancy_bps']>0 and b['ci95_bps'][0]>0 and b['profit_factor']>1.2 and h['4']['net_expectancy_bps']>0
    return report
if __name__=='__main__':
    parser=argparse.ArgumentParser(description='Research-only EURUSD fixed London opening range test')
    parser.add_argument('--input-dir',type=pathlib.Path,default=ROOT)
    parser.add_argument('--output',type=pathlib.Path,default=ROOT/'results.json')
    args=parser.parse_args()
    result=run(args.input_dir); args.output.write_text(json.dumps(result,indent=2)); print(json.dumps({k:v for k,v in result.items() if k not in ('manifest','method')},indent=2))
