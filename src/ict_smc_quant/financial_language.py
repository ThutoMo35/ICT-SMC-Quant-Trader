"""Read-only financial language normalization. No execution authority."""
import re
from nltk.tokenize import RegexpTokenizer
from nltk.stem import SnowballStemmer

VERSION = "1.0"
ALIASES = {
 "EURUSD": ("fiber","euro dollar"), "GBPUSD": ("cable","sterling dollar"),
 "USDJPY": ("dollar yen","gopher"), "USDCHF": ("dollar swiss",),
 "USDCAD": ("dollar cad",), "AUDUSD": ("aussie dollar",),
 "NZDUSD": ("kiwi dollar",), "EURGBP": ("chunnel",),
 "GBPJPY": ("guppy","geppy"), "EURJPY": ("euro yen",),
 "EURCAD": ("euro cad",), "XAUUSD": ("gold","spot gold"),
 "XAGUSD": ("silver","spot silver"), "BTCUSD": ("bitcoin dollar",),
 "BTCUSDT": ("bitcoin tether",), "ETHUSDT": ("ethereum tether",),
 "USDZAR": ("dollar rand",), "USDBWP": ("dollar pula",),
}
FAMILIES = {"NASDAQ100": ("nas100","us100","ustec","ndx","nasdaq 100"),
 "DJIA": ("us30","dow jones"), "SP500": ("us500","spx","s&p 500"),
 "DXY": ("usdx","dollar index"), "WTI": ("us oil","wti"),
 "BRENT": ("uk oil","brent crude")}
CURRENCIES = {"greenback":"USD","sterling":"GBP","loonie":"CAD",
 "swissy":"CHF","aussie":"AUD","kiwi":"NZD","pula":"BWP","rand":"ZAR"}
GLOSSARY = {
 "BOS":"break of structure", "CHOCH":"change of character",
 "MSS":"market structure shift","FVG":"fair value gap","IFVG":"inverse fair value gap",
 "OB":"order block","OTE":"optimal trade entry","CISD":"change in state of delivery",
 "ORB":"opening range breakout","CRT":"candle range theory",
 "BSL":"buy side liquidity","SSL":"sell side liquidity",
 "ERL":"external range liquidity","IRL":"internal range liquidity",
 "AMD":"accumulation manipulation distribution","ATR":"average true range",
 "VWAP":"volume weighted average price","ADX":"average directional index",
 "NFP":"nonfarm payrolls","CPI":"consumer price index","PCE":"personal consumption expenditures",
 "GDP":"gross domestic product","PMI":"purchasing managers index",
 "FOMC":"federal open market committee","COT":"commitments of traders",
 "QE":"quantitative easing","QT":"quantitative tightening",
 "hawkish":"preference for tighter monetary policy",
 "dovish":"preference for easier monetary policy",
 "spread":"difference between ask and bid","slippage":"difference between expected and executed price",
 "pip":"conventional price increment; instrument dependent",
 "swap":"overnight financing adjustment","drawdown":"decline from equity peak",
 "margin":"collateral required for exposure","liquidity sweep":"price moves beyond a reference liquidity level",
 "risk off":"reduced appetite for risky assets","risk on":"increased appetite for risky assets",
 "carry trade":"exposure seeking interest rate differential",
 "priced in":"expectation already reflected in price",
 "stop loss":"protective exit order","take profit":"profit target order",
 "rate differential":"difference between interest rates",
 "real yield":"inflation adjusted yield","consensus":"market forecast",
 "revision":"change to previously published data",
}
TOKENIZER = RegexpTokenizer(r"[A-Za-z]+(?:[0-9]+)?|[0-9]+(?:\.[0-9]+)?|[^\w\s]")
STEMMER = SnowballStemmer("english")
def normalize(text):
    return re.sub(r"\s+", " ", text.casefold().strip())
def resolve_symbol(value, broker_symbols=None):
    """Exact aliases only. Broker mappings must be externally verified."""
    key=normalize(value)
    if broker_symbols and value in broker_symbols:
        canonical=broker_symbols[value]
        if canonical not in ALIASES:
            raise ValueError("unregistered canonical instrument")
        return canonical
    for symbol, names in ALIASES.items():
        if key in (symbol.lower(),(symbol[:-4]+"/USDT" if symbol.endswith("USDT") else symbol[:-3]+"/"+symbol[-3:]).lower(),*names):
            return symbol
    raise ValueError("unknown or ambiguous instrument")
def analyze(text):
    """Extract mentions, not trade signals. No downloaded corpora required."""
    s=normalize(text)
    def matches(term):
        return bool(re.search(r"(?<![\w.])"+re.escape(term.casefold())+r"(?![\w.])",s))
    instruments=[k for k,v in ALIASES.items() if any(matches(a) for a in (k,(k[:-4]+"/USDT" if k.endswith("USDT") else k[:-3]+"/"+k[-3:]),*v))]
    families=[k for k,v in FAMILIES.items() if any(matches(a) for a in (k,*v))]
    terms={k:v for k,v in GLOSSARY.items() if matches(k) or matches(v)}
    tokens=TOKENIZER.tokenize(s)
    return {"version":VERSION,"instruments":instruments,"families":families,
      "currencies":sorted({v for k,v in CURRENCIES.items() if matches(k)}),
      "terms":terms,"tokens":tokens,"stems":[STEMMER.stem(t) for t in tokens],
      "execution_authorized":False}
