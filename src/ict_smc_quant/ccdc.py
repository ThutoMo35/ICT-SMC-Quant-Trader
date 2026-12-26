"""Research-only CCDC pair, volatility-smile and VaR diagnostics; no broker/order APIs."""
from dataclasses import dataclass
from math import isfinite, log, sqrt, erfc
from statistics import mean, pstdev
from typing import Sequence

@dataclass(frozen=True)
class PairScan:
    symbol_a:str; symbol_b:str; observations:int; correlation:float; beta_b_on_a:float
    spread_zscore:float; spread_mean:float; spread_std:float; half_life_bars:float|None
    adf_residual_t:float|None; adf_critical_5pct_approx:float; cointegration_screen:str
    relationship_state:str; caveats:tuple[str,...]

@dataclass(frozen=True)
class VaRBacktest:
    observations:int; confidence:float; expected_breaches:float; breaches:int
    breach_rate:float; kupiec_lr:float; kupiec_p_value:float; coverage_result:str

@dataclass(frozen=True)
class VolatilitySmile:
    points:int; atm_iv:float|None; downside_iv:float|None; upside_iv:float|None
    downside_skew:float|None; upside_skew:float|None; shape:str; note:str

def _corr(x:Sequence[float],y:Sequence[float])->float:
    mx,my=mean(x),mean(y); dx=[v-mx for v in x]; dy=[v-my for v in y]
    den=sqrt(sum(v*v for v in dx)*sum(v*v for v in dy))
    if den==0: raise ValueError("correlation undefined for a constant series")
    return sum(a*b for a,b in zip(dx,dy))/den

def _ols(x:Sequence[float],y:Sequence[float])->tuple[float,float]:
    mx,my=mean(x),mean(y); den=sum((v-mx)**2 for v in x)
    if den<=1e-18: raise ValueError("hedge ratio undefined")
    beta=sum((a-mx)*(b-my) for a,b in zip(x,y))/den
    return my-beta*mx,beta

def _adf_t(res:Sequence[float])->float|None:
    """ADF(1) residual t-stat with intercept; approximate screen, not formal p-value."""
    if len(res)<35:return None
    y=[res[i]-res[i-1] for i in range(1,len(res))]
    yy,xx,lag=y[1:],res[1:-1],y[:-1]
    my,mx,ml=mean(yy),mean(xx),mean(lag)
    yc=[v-my for v in yy]; xc=[v-mx for v in xx]; lc=[v-ml for v in lag]
    sxx=sum(v*v for v in xc); sll=sum(v*v for v in lc); sxl=sum(a*b for a,b in zip(xc,lc))
    syx=sum(a*b for a,b in zip(yc,xc)); syl=sum(a*b for a,b in zip(yc,lc))
    det=sxx*sll-sxl*sxl
    if abs(det)<1e-18:return None
    b=(syx*sll-syl*sxl)/det; c=(syl*sxx-syx*sxl)/det
    e=[yc[i]-b*xc[i]-c*lc[i] for i in range(len(yc))]; dof=len(e)-3
    if dof<=0:return None
    se=sqrt((sum(v*v for v in e)/dof)*sll/det) if det>0 else 0
    return b/se if se>0 else None

def scan_pair(symbol_a:str,symbol_b:str,prices_a:Sequence[float],prices_b:Sequence[float],*,min_correlation:float=.70,z_entry:float=2.0)->PairScan:
    """Synchronized chronological closed-bar prices; full-sample beta is diagnostic only."""
    if symbol_a==symbol_b or len(prices_a)!=len(prices_b) or len(prices_a)<30: raise ValueError("distinct symbols and >=30 aligned observations required")
    if any(not isfinite(float(v)) or v<=0 for v in (*prices_a,*prices_b)): raise ValueError("prices must be finite and positive")
    a=[log(float(v)) for v in prices_a]; b=[log(float(v)) for v in prices_b]
    ra=[a[i]-a[i-1] for i in range(1,len(a))]; rb=[b[i]-b[i-1] for i in range(1,len(b))]
    corr=_corr(ra,rb); _,beta=_ols(a,b); spread=[v-beta*u for u,v in zip(a,b)]
    sm,sd=mean(spread),pstdev(spread)
    if sd<=1e-12: raise ValueError("spread variance too small")
    z=(spread[-1]-sm)/sd
    phi=_corr(spread[:-1],spread[1:])*(pstdev(spread[1:])/pstdev(spread[:-1])) if pstdev(spread[:-1]) else 0
    half=-log(2)/log(phi) if 0<phi<1 else None
    adf=_adf_t(spread); critical=-3.34 if len(spread)<100 else -3.04
    coint="provisional_stationarity_support" if adf is not None and adf<critical else "not_established"
    state=("relationship_unproven" if coint!="provisional_stationarity_support" else
           "weak_return_correlation" if abs(corr)<min_correlation else
           "inside_entry_band" if abs(z)<z_entry else "divergence_candidate_requires_confirmation")
    return PairScan(symbol_a,symbol_b,len(a),corr,beta,z,sm,sd,half,adf,critical,coint,state,(
      "Correlation is association, not causation or cointegration.",
      "ADF cutoff is approximate; use MacKinnon Engle-Granger critical values for formal inference.",
      "Full-sample beta is look-ahead diagnostic only; replay must estimate beta from past data.",
      "Z-score is not a trade instruction; validate costs, liquidity, stability and out-of-sample economics."))

def var_backtest(realized_losses:Sequence[float],var_limits:Sequence[float],*,confidence:float=.99)->VaRBacktest:
    """Kupiec unconditional-coverage LR test; exceptions are realized loss > VaR."""
    if not realized_losses or len(realized_losses)!=len(var_limits) or not 0<confidence<1: raise ValueError("aligned non-empty inputs and confidence in (0,1) required")
    if any(not isfinite(float(v)) for v in (*realized_losses,*var_limits)) or any(v<0 for v in var_limits): raise ValueError("finite losses and non-negative VaR required")
    n=len(realized_losses); q=1-confidence; k=sum(x>v for x,v in zip(realized_losses,var_limits)); ph=k/n
    term=lambda count,p: 0.0 if count==0 else count*log(p)
    lr=max(0.0,-2*((term(k,q)+term(n-k,1-q))-(term(k,ph)+term(n-k,1-ph))))
    pv=erfc(sqrt(lr/2))
    return VaRBacktest(n,confidence,n*q,k,k/n,lr,pv,"coverage_not_rejected" if pv>=.05 else "coverage_rejected")

def summarize_volatility_smile(strikes:Sequence[float],implied_vols:Sequence[float],*,spot:float)->VolatilitySmile:
    """Strike/moneyness IV diagnostic from supplied option-chain data only."""
    if len(strikes)!=len(implied_vols) or len(strikes)<3 or spot<=0: raise ValueError("spot and >=3 aligned strike/IV points required")
    if any(k<=0 for k in strikes) or any(iv<=0 or not isfinite(iv) for iv in implied_vols): raise ValueError("strikes and IVs must be finite and positive")
    pts=sorted((k/spot,iv) for k,iv in zip(strikes,implied_vols)); atm=min(pts,key=lambda p:abs(p[0]-1))[1]
    d=[iv for m,iv in pts if m<.95]; u=[iv for m,iv in pts if m>1.05]
    dv=mean(d) if d else None; uv=mean(u) if u else None
    shape=("downside_skew_or_smirk" if dv is not None and uv is not None and dv>uv else
           "smile" if dv is not None and uv is not None and dv>atm and uv>atm else
           "upside_skew" if dv is not None and uv is not None and uv>dv else "insufficient_wings")
    return VolatilitySmile(len(pts),atm,dv,uv,dv-atm if dv is not None else None,uv-atm if uv is not None else None,shape,
      "Options-only: market IV varies by strike/expiry versus flat-vol Black-Scholes assumption. Never infer an options signal for spot/perpetuals without options data.")

def symbol_discovery_report()->dict:
    """Candidate hypotheses only; not a live market scan or measured correlation ranking."""
    return {"status":"candidate_universe_only_no_live_market_scan",
      "mt5_candidates":[
       {"pair":["EURUSD","GBPUSD"],"hypothesis":"shared USD factor; test correlation and cointegration"},
       {"pair":["AUDUSD","NZDUSD"],"hypothesis":"regional/commodity sensitivity; test regime breaks"},
       {"pair":["XAUUSD","XAGUSD"],"hypothesis":"precious-metals relative value; normalize contract risk"},
       {"pair":["US500","NAS100"],"hypothesis":"equity beta/sector composition divergence"}],
      "binance_usdm_candidates":[
       {"pair":["BTCUSDT","ETHUSDT"],"hypothesis":"broad crypto factor; include funding and breakdown risk"},
       {"pair":["SOLUSDT","AVAXUSDT"],"hypothesis":"L1 ecosystem relative value; high idiosyncratic risk"},
       {"pair":["BNBUSDT","ETHUSDT"],"hypothesis":"large-cap ecosystem relative value; test stability"}],
      "filters":["contract/quote compatibility","synchronized closed bars","liquidity and volume","spread/slippage/funding/swap","rolling correlation and beta stability","cointegration and half-life","causal estimation and unseen holdout"],
      "video_concepts":["same-sector pairs and spread subtraction","net-of-cost returns and unseen holdout","strike-dependent implied-volatility smile/skew vs flat Black-Scholes volatility","VaR breach backtest and Kupiec coverage test"],
      "safety":"research only; no broker, account, position or order APIs; no baseline/risk-policy changes"}
