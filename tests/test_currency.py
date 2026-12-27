from datetime import datetime, timedelta, timezone
from decimal import Decimal
import pytest
from ict_smc_quant.currency import FXRate, convert, detect_pair

NOW = datetime(2026, 12, 26, tzinfo=timezone.utc)
AGE = timedelta(hours=1)

def rate(a,b,v, observed=NOW, available=NOW):
    return FXRate(a,b,Decimal(v),observed,available,"fixture")

def test_pair_detection():
    assert detect_pair("EUR/USD", {"EUR","USD"}) == ("EUR","USD")
    with pytest.raises(ValueError):
        detect_pair("UNKNOWN", {"EUR","USD"})

def test_direct_inverse_cross():
    rates=[rate("EUR","USD","1.25"),rate("USD","BWP","12")]
    assert convert(Decimal("10"),"EUR","BWP",rates,NOW,AGE)==Decimal("150")
    assert convert(Decimal("15"),"BWP","USD",rates,NOW,AGE)==Decimal("1.25")
    assert convert(Decimal("10"),"EUR","USD",rates,NOW,AGE)==Decimal("12.5")

@pytest.mark.parametrize("r",[
    rate("USD","BWP","12",NOW-2*AGE,NOW-2*AGE),
    rate("USD","BWP","12",NOW,NOW+AGE),
    rate("USD","BWP","0"),
    rate("USD","BWP","NaN"),
])
def test_invalid_or_unavailable(r):
    with pytest.raises(ValueError):
        convert(Decimal("1"),"USD","BWP",[r],NOW,AGE)

def test_conflicting_quotes():
    with pytest.raises(ValueError):
        convert(Decimal("1"),"USD","BWP",
                [rate("USD","BWP","12"),rate("USD","BWP","13")],NOW,AGE)

def test_identity_and_signed_amount():
    assert convert(Decimal("-10"),"BWP","BWP",[],NOW,AGE)==Decimal("-10")
    assert convert(Decimal("-10"),"USD","BWP",[rate("USD","BWP","12")],NOW,AGE)==Decimal("-120")
