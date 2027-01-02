"""Unauthenticated read-only Binance sandbox preflight, never a trading adapter.

Product-specific hosts, raw receipt hashes and conservative clock/depth checks.
Snapshots are sandbox observations only; never feed the production research,
forecast, portfolio, risk-reservation or order pipelines.
"""
from __future__ import annotations

import argparse
from decimal import Decimal, InvalidOperation, localcontext
from hashlib import sha256
import http.client
import json
import re
import ssl
import time

PRODUCTS = {'spot_testnet': ('testnet.binance.vision', '/api/v3'),
            'usdm_demo': ('demo-fapi.binance.com', '/fapi/v1')}
MAX_BYTES = 8 * 1024 * 1024
MAX_CLOCK_MS = 5000
MAX_DEPTH_AGE_MS = 10000
SYMBOL = r'[A-Z0-9]{5,24}'


class SandboxError(ValueError):
    """Invalid or unavailable sandbox evidence (no raw provider errors)."""


def _fetch(host, path):
    """Only three public GET routes. No redirects, proxies, keys or signing."""
    prefix = next((p for h, p in PRODUCTS.values() if h == host), None)
    if prefix is None:
        raise ValueError('Unrecognized sandbox host')
    allowed = (path == prefix + '/time' or
               (host == 'testnet.binance.vision' and re.fullmatch(re.escape(prefix) + r'/exchangeInfo\?symbol=' + SYMBOL, path)) or
               (host == 'demo-fapi.binance.com' and path == prefix + '/exchangeInfo') or
               re.fullmatch(re.escape(prefix) + r'/depth\?symbol=' + SYMBOL + r'&limit=5', path))
    if not allowed:
        raise ValueError('Unrecognized public sandbox route')
    conn = http.client.HTTPSConnection(host, timeout=8, context=ssl.create_default_context())
    try:
        conn.request('GET', path, headers={'Accept': 'application/json', 'Accept-Encoding': 'identity'})
        response = conn.getresponse()
        headers = {k.lower(): v for k, v in response.getheaders()}
        raw = response.read(MAX_BYTES + 1)
        if len(raw) > MAX_BYTES:
            raise SandboxError('response_too_large')
        return response.status, headers, raw
    finally:
        conn.close()


def _unique(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise SandboxError('duplicate_json_key')
        result[key] = value
    return result


def _invalid_constant(_):
    raise SandboxError('nonfinite_json')


def _positive_int(x):
    if type(x) is not int or not 0 < x < 2**63:
        raise SandboxError('invalid_integer')
    return x


def _header_int(x):
    if type(x) is str and re.fullmatch(r'[0-9]{1,10}', x):
        return int(x)
    return None


def _decimal(x, *, zero=False):
    # Bounded decimal strings avoid non-finite, underflow and giant exponent values.
    if type(x) is not str or not re.fullmatch(r'[0-9]{1,20}(?:\.[0-9]{1,20})?', x):
        raise SandboxError('invalid_decimal')
    value = Decimal(x)
    if value < 0 or (not zero and value == 0):
        raise SandboxError('invalid_decimal')
    return value


def _symbol_info(data, product, symbol):
    rows = data['symbols']
    if type(rows) is not list or not 1 <= len(rows) <= 10000:
        raise SandboxError('invalid_symbol_list')
    matches = [r for r in rows if type(r) is dict and r.get('symbol') == symbol]
    if len(matches) != 1:
        raise SandboxError('symbol_scope_mismatch')
    row = matches[0]
    base, quote = row['baseAsset'], row['quoteAsset']
    if (not all(type(a) is str and re.fullmatch(r'[A-Z0-9]{1,20}', a) for a in (base, quote))
            or base + quote != symbol or row['status'] != 'TRADING'):
        raise SandboxError('symbol_unavailable_or_mismatch')
    if product == 'spot_testnet' and row.get('isSpotTradingAllowed') is not True:
        raise SandboxError('not_spot_symbol')
    if product == 'usdm_demo' and (row.get('contractType') != 'PERPETUAL' or row.get('marginAsset') != quote
                                    or quote not in ('USDT', 'USDC')):
        raise SandboxError('not_linear_perpetual')
    filters = row['filters']
    if type(filters) is not list or len(filters) > 100:
        raise SandboxError('invalid_filters')
    types = {}
    for f in filters:
        kind = f['filterType']
        if type(kind) is not str or kind in types:
            raise SandboxError('duplicate_or_invalid_filter')
        types[kind] = f
    price, lot = types['PRICE_FILTER'], types['LOT_SIZE']
    tick, min_price, max_price = (_decimal(price[k], zero=k != 'tickSize') for k in ('tickSize','minPrice','maxPrice'))
    step, min_qty, max_qty = (_decimal(lot[k]) for k in ('stepSize','minQty','maxQty'))
    if (max_price != 0 and min_price > max_price) or min_qty > max_qty:
        raise SandboxError('inverted_filter_range')
    notionals = []
    if 'MIN_NOTIONAL' in types:
        notionals.append(_decimal(types['MIN_NOTIONAL']['notional' if product == 'usdm_demo' else 'minNotional']))
    if 'NOTIONAL' in types and product == 'spot_testnet':
        notionals.append(_decimal(types['NOTIONAL']['minNotional']))
        if _decimal(types['NOTIONAL']['maxNotional']) < notionals[-1]:
            raise SandboxError('inverted_notional_range')
    if not notionals:
        raise SandboxError('missing_min_notional')
    rate_limits = data['rateLimits']
    if type(rate_limits) is not list or len(rate_limits) > 50:
        raise SandboxError('invalid_rate_limits')
    minute = [r for r in rate_limits if r.get('rateLimitType') == 'REQUEST_WEIGHT'
              and r.get('interval') == 'MINUTE' and type(r.get('intervalNum')) is int and r['intervalNum'] == 1]
    if len(minute) != 1:
        raise SandboxError('missing_minute_weight_limit')
    return {'base_asset': base, 'quote_asset': quote, 'tick_size': str(tick), 'step_size': str(step),
            'min_price': str(min_price), 'max_price': str(max_price), 'min_qty': str(min_qty),
            'max_qty': str(max_qty), 'min_notional': str(max(notionals)),
            'minute_weight_limit': _positive_int(minute[0]['limit'])}


def _levels(rows, *, bid):
    if type(rows) is not list or not 1 <= len(rows) <= 5:
        raise SandboxError('empty_or_oversized_depth')
    result = []
    for row in rows:
        if type(row) is not list or len(row) != 2:
            raise SandboxError('invalid_depth_level')
        price, qty = map(_decimal, row)
        if result and (price >= result[-1][0] if bid else price <= result[-1][0]):
            raise SandboxError('unsorted_or_duplicate_depth')
        result.append((price, qty))
    return result


def probe(product, symbol, *, fetch=None, clock_ms=None):
    """One bounded three-request diagnostic. No account/transaction authority."""
    if type(product) is not str or product not in PRODUCTS or type(symbol) is not str or not re.fullmatch(SYMBOL, symbol):
        raise ValueError('Explicit sandbox product and exact symbol required')
    host, prefix = PRODUCTS[product]
    fetch = _fetch if fetch is None else fetch
    clock_ms = (lambda: time.time_ns() // 1_000_000) if clock_ms is None else clock_ms
    result = dict(product=product, symbol=symbol, environment='sandbox', host=host,
                  status='sandbox_preflight_blocked', account_verified=False, order_authority=False,
                  order_submitted=False, production_market_evidence=False, quote_freshness='unverified',
                  receipts=[], transport='public_https_get', observed_transport=fetch is _fetch,
                  filter_scope='metadata_only_not_order_eligibility', ledger_continuity_verified=False)
    stage = 'time'
    def read(path):
        started = _positive_int(clock_ms())
        try:
            status, headers, raw = fetch(host, path)
        except (OSError, http.client.HTTPException, ssl.SSLError):
            result['receipts'].append(dict(path=path, started_ms=started, received_ms=clock_ms(),
                                          http_status=None, body_bytes=None, body_sha256=None,
                                          used_weight_1m=None, retry_after_seconds=None))
            raise
        received = _positive_int(clock_ms())
        if type(raw) is not bytes or len(raw) > MAX_BYTES:
            raise SandboxError('invalid_response_body')
        if type(status) is not int or not 100 <= status <= 599:
            raise SandboxError('invalid_http_status')
        result['receipts'].append(dict(path=path, started_ms=started, received_ms=received,
                                      http_status=status, body_bytes=len(raw), body_sha256=sha256(raw).hexdigest(),
                                      used_weight_1m=_header_int(headers.get('x-mbx-used-weight-1m')),
                                      retry_after_seconds=_header_int(headers.get('retry-after'))))
        if status != 200:
            raise SandboxError('rate_limited' if status in (418,429) else 'http_unavailable')
        if not 0 <= received - started <= MAX_CLOCK_MS:
            raise SandboxError('request_time_uncertain')
        data = json.loads(raw, object_pairs_hook=_unique, parse_constant=_invalid_constant)
        if type(data) is not dict or 'code' in data:
            raise SandboxError('unexpected_response')
        return data, started, received
    try:
        data, start, end = read(prefix+'/time')
        server = _positive_int(data['serverTime'])
        if not start - MAX_CLOCK_MS <= server <= end + MAX_CLOCK_MS:
            raise SandboxError('clock_offset_excessive')
        result['server_time_ms'] = server
        result['clock_offset_bounds_ms'] = [server-end, server-start]
        stage = 'exchange_info'
        path = prefix+'/exchangeInfo'+ ('?symbol='+symbol if product=='spot_testnet' else '')
        data, _, _ = read(path)
        filters = _symbol_info(data, product, symbol)
        result['filters'] = filters
        used = result['receipts'][-1]['used_weight_1m']
        # Reserve a conservative weight allowance for one small depth request.
        if used is not None and used + 10 >= filters['minute_weight_limit']:
            raise SandboxError('weight_budget_exhausted')
        stage = 'depth'
        data, start, end = read(prefix+'/depth?symbol='+symbol+'&limit=5')
        if data.get('symbol',symbol) != symbol:
            raise SandboxError('depth_scope_mismatch')
        update_id = _positive_int(data['lastUpdateId'])
        bids, asks = _levels(data['bids'],bid=True), _levels(data['asks'],bid=False)
        if asks[0][0] <= bids[0][0]:
            raise SandboxError('crossed_or_locked_depth')
        if product == 'usdm_demo':
            t, e = _positive_int(data['T']), _positive_int(data['E'])
            low, high = result['clock_offset_bounds_ms']
            # Require freshness across uncertainty in the sampled server offset.
            if not end+high-MAX_DEPTH_AGE_MS <= t <= e <= end+low+1000:
                raise SandboxError('depth_timestamp_unverified')
            result.update(depth_transaction_ms=t, depth_event_ms=e, quote_freshness='provider_timestamp_fresh')
        else:
            # Spot REST depth has sequence, not the exchange transaction clock.
            result['quote_freshness'] = 'timestamp_unavailable'
        with localcontext() as ctx:
            ctx.prec = 50
            spread = str(asks[0][0]-bids[0][0])
        result.update(status='sandbox_preflight_observed', last_update_id=update_id,
                      bids=[[str(p),str(q)] for p,q in bids], asks=[[str(p),str(q)] for p,q in asks],
                      spread=spread)
    except SandboxError as exc:
        result.update(failed_stage=stage, reason=str(exc))
    except (OSError, http.client.HTTPException, ssl.SSLError):
        result.update(failed_stage=stage, reason='transport_unavailable')
    except (KeyError, TypeError, ValueError, AttributeError, InvalidOperation, RecursionError):
        result.update(failed_stage=stage, reason='malformed_provider_response')
    return result


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--product', choices=PRODUCTS, required=True)
    p.add_argument('--symbol', required=True)
    a=p.parse_args()
    report = probe(a.product,a.symbol)
    print(json.dumps(report,allow_nan=False,indent=2))
    return 0 if report['status'] == 'sandbox_preflight_observed' else 1


if __name__=='__main__':
    raise SystemExit(main())
