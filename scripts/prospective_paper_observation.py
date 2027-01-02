"""Paper-only decision receipt from recently retrieved public market snapshots.
Requires fresh external quotes and validated closed candles; never sends an order.
No fitted/qualified model exists for this diagnostic, so it deliberately abstains.
The source directory is chosen locally; only the derived receipt is saved.
"""
import json,hashlib,argparse
from pathlib import Path
from datetime import datetime,timezone,timedelta
from dataclasses import replace
from ict_smc_quant.contracts import MarketBar
from ict_smc_quant.historical_data import parse_binance_usdm_klines
from ict_smc_quant.data_pipeline import completed_at, timeframe_seconds
from ict_smc_quant.structure_context import safe_top_down_context
from ict_smc_quant.scanner import scan_bars
from ict_smc_quant.risk_boundary import Snapshot,Proposal,Limits
from ict_smc_quant.reservations import ReservationBook
from ict_smc_quant.unified_runtime import UnifiedRuntime
from ict_smc_quant.runtime_feed import RuntimeFeed
from ict_smc_quant.interoperability import EventEnvelope
from ict_smc_quant.paper_review import explain_decision
from ict_smc_quant.telemetry import TelemetryStore
parser=argparse.ArgumentParser(description='Observe a fresh public-data paper decision; no order routing')
parser.add_argument('--data-dir', type=Path, required=True, help='Authorized local provider JSON snapshots with explicit symbol and timeframe names')
parser.add_argument('--output',type=Path,required=True,help='Local receipt JSON, not raw market data')
parser.add_argument('--telemetry-db',type=Path,help='Optional local simulation evidence ledger')
parser.add_argument('--cohort-id',default='UNSPECIFIED',help='Declared prospective cohort, required when recording coverage')
args=parser.parse_args()
if args.telemetry_db is not None and (not args.cohort_id.strip() or args.cohort_id=='UNSPECIFIED'):
 parser.error('an explicit cohort ID is required for persistent coverage')
telemetry=TelemetryStore(args.telemetry_db) if args.telemetry_db is not None else None
P=args.data_dir.resolve()
def load(sym,tf):return json.loads((P/f'{sym}_{tf}.json').read_text())
def ms(x):return datetime.fromtimestamp(int(x)/1000,timezone.utc)
sha=lambda x:hashlib.sha256(json.dumps(x,separators=(',',':'),sort_keys=True).encode()).hexdigest()
now=datetime.now(timezone.utc);start=10000.
book_usdt=ReservationBook(Snapshot('PAPER_USDT',now,start,start,start,0.,0.,start,True,False),Limits(.005,.015,.05,1.,30.))
book_usd=ReservationBook(Snapshot('PAPER_USD',now,start,start,start,0.,0.,start,True,False),Limits(.005,.015,.05,1.,30.))
class FeedEvent:
    def __init__(self,event):self.event=event
    def events(self,*,as_of):return [self.event]
def native(sym,tf,raw,venue):
 rows=raw['results']; source=sha(rows);secs=timeframe_seconds(tf);out=[]
 for r in rows:
  t=ms(r['t'])
  if t+timedelta(seconds=secs)>now:continue
  b=MarketBar(sym,venue,tf,t,now,float(r['o']),float(r['h']),float(r['l']),float(r['c']),float(r['v'] or 0),volume_type='unknown',source_id=source)
  if not 0<b.low<=min(b.open,b.close)<=max(b.open,b.close)<=b.high:raise ValueError('nonpositive or invalid price')
  out.append(b)
 if any(b.timestamp<=a.timestamp for a,b in zip(out,out[1:])):raise ValueError('duplicate or nonmonotonic native history')
 return out, source

def observation(sym):
 crypto=sym.endswith('USDT');venue='BINANCE_FUTURES_USDM' if crypto else 'TICKERLAYER_FX' if sym=='EURUSD' else 'TICKERLAYER_COMMODITIES'
 q=load(sym,'quote');q=q['result'] if crypto else q;qt=ms(q['time'] if crypto else q['timestamp']);bid=float(q['bidPrice'] if crypto else q['bid']);ask=float(q['askPrice'] if crypto else q['ask']);mid=(bid+ask)/2
 quote_age=(now-qt).total_seconds();spread=ask-bid
 raw=load(sym,'M15' if crypto else 'bars');htf={};digest={}
 if crypto:
  for fname,tf in [('M15','15m'),('D1','1d')]:
   r=load(sym,fname)['result'];b=parse_binance_usdm_klines(r,symbol=sym,interval=tf,retrieved_at=now,require_contiguous=True);digest[fname]=b.content_sha256
   actual=[replace(x,received_at=now) for x in b.bars]
   if fname=='M15':bar=actual
   else:htf['D1']=actual
 else:
  bar,digest['M15']=native(sym,'15m',raw,venue)
  for tf in ('D1','H4','H1'):
   htf[tf],digest[tf]=native(sym,tf,load(sym,tf),venue)
 if not bar:raise ValueError('no current closed bars')
 # Do not silently bridge older weekend gaps. A documented contiguous suffix is used;
 # the full dataset counts and gaps remain in the receipt.
 full_count=len(bar);gap_count=sum(y.timestamp-x.timestamp!=timedelta(minutes=15) for x,y in zip(bar,bar[1:]));suffix=1
 while suffix<len(bar) and bar[-suffix].timestamp-bar[-suffix-1].timestamp==timedelta(minutes=15):suffix+=1
 bar=bar[-suffix:];last=bar[-1]
 out=dict(symbol=sym,venue=venue,decision_at=now.isoformat(),quote_timestamp=qt.isoformat(),quote_age_seconds=quote_age,
  spread_bps=spread/mid*10000,bar_count=full_count,contiguous_suffix=suffix,gap_count=gap_count,last_closed_open=last.timestamp.isoformat(),last_close_age_seconds=(now-completed_at(last)).total_seconds(),data_hashes=digest,quote_hash=sha(q),execution_authorized=False)
 if not (0<=quote_age<=15) or not 0<bid<=ask:
  return dict(out,status='abstain',reason='stale_or_invalid_quote',orders=0)
 # All retrieved history was received now. No backdating observations or fabricating forecasts.
 td=safe_top_down_context(bar,as_of=now,higher_timeframes=htf)
 candidates=[c for c in scan_bars(bar) if c.detected_at==last.timestamp];dirs={c.direction for c in candidates}
 out['top_down']=td;out['candidate_count']=len(candidates);out['candidate_ids']=[c.setup_id for c in candidates]
 # Provide bounded candidate terms only as input to the runtime. A real proposal can
 # never be authorized by these diagnostic placeholders or an unqualified forecast.
 side='sell' if dirs=={'bearish'} else 'buy';d=1 if side=='buy' else -1
 volatility=max(spread*2, sum(x.high-x.low for x in bar[-14:])/min(14,len(bar)),mid*.0001)
 entry=mid;stop=entry-d*volatility;target=entry+d*2*volatility
 if stop<=0 or target<=0:raise ValueError('invalid candidate price geometry')
 qty=min((start*.005)/(volatility+entry*.0006),start/entry)
 reserve=entry*.0006*qty;book=book_usdt if crypto else book_usd;acc='PAPER_USDT' if crypto else 'PAPER_USD';currency='USDT' if crypto else 'USD'
 proposal=Proposal(acc,side,entry,stop,qty,1.,1.,reserve,entry*qty)
 runtime=UnifiedRuntime(book,sym,venue,quote_currency=currency,account_currency=currency,max_spread=max(spread,mid*.0001),round_trip_cost=reserve,evidence_mode="PROSPECTIVE_PAPER",cohort_id=args.cohort_id,telemetry=telemetry)
 ev=EventEnvelope('market_data_receipt','public_provider',sym,venue,'15m',now,{'data_hashes':digest,'quote_hash':sha(q)})
 feed=RuntimeFeed(runtime)
 # There is no independently promoted model for these series. Forecast deliberately
 # abstains, rather than constructing a bullish number to force a fill.
 result=feed.closed_bars(FeedEvent(ev),bar,now=now,forecast=lambda *_:[],rates=[],proposal=proposal,target=target,require_top_down=True,higher_timeframes=htf,horizon_bars=4)
 return dict(out,status=result['status'],reason=result['trace']['reason'],trade_validation=result['trade_validation'],trace=result['trace'],paper_review=explain_decision(result),orders=len([e for e in runtime.engine.events if e.state=='pending']),forecast_qualified=False,paper_cycle_persistence=result['paper_cycle_persistence'],paper_cycle_receipt_id=result.get('paper_cycle_receipt',{}).get('receipt_id'))
observed=[]
for sym in ['BTCUSDT','ETHUSDT','XRPUSDT','EURUSD','XAUUSD']:
 try:observed.append(observation(sym))
 except Exception as e:observed.append(dict(symbol=sym,status='error',type=type(e).__name__,error=str(e),execution_authorized=False,orders=0))
out={'decision_at':now.isoformat(),'mode':'prospective read-only paper decision observation, no broker order routing','observations':observed,'simulated_orders':sum(x.get('orders',0) for x in observed),'initial_balances':{'USD':start,'USDT':start},'balances_after':{'USD':book_usd.snapshot.equity,'USDT':book_usdt.snapshot.equity},'model_status':'no validated/qualified forecast; no promotion','future_observations_not_backdated':True}
args.output.write_text(json.dumps(out,indent=2,allow_nan=False));print(json.dumps({'decision_at':out['decision_at'],'observations':[{k:v.get(k) for k in ('symbol','status','reason','type','error','quote_age_seconds','bar_count','contiguous_suffix','candidate_count','orders')} for v in observed],'orders':out['simulated_orders'],'balances':out['balances_after']},indent=2))
