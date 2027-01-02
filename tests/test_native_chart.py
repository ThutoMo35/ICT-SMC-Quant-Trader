import http.client
import json
from contextlib import contextmanager
from http.server import ThreadingHTTPServer
from threading import Thread

import pytest

from ict_smc_quant.broker_manager import make_handler
from ict_smc_quant import native_market_snapshot as market
from test_native_market_snapshot import env, ready, fake_response, NOW


@contextmanager
def chart_server():
    with ThreadingHTTPServer(("127.0.0.1", 0), make_handler(None)) as server:
        thread = Thread(target=server.serve_forever, daemon=True)
        thread.start()
        conn = http.client.HTTPConnection("127.0.0.1", server.server_port, timeout=5)
        def get(query=""):
            conn.request("GET", "/api/chart" + query)
            response = conn.getresponse()
            return response.status, json.loads(response.read()), response.getheader("Cache-Control")
        try:
            yield get
        finally:
            conn.close()
            server.shutdown()
            thread.join(3)


def capture(env, *, partial=True, mutate=None, tf="H1"):
    ready(env)
    def poll(_):
        nonce = (env[0]/market.QUEUE).read_text().splitlines()[2]
        fake_response(env, nonce, partial=partial, mutate=mutate, tf=tf)
    return market.run(env[0], symbol="XAUUSD", tf=tf, clock=lambda:NOW, sleeper=poll)


def test_actual_native_chart_exact_scope_and_redaction(env, monkeypatch):
    receipt = capture(env)
    monkeypatch.setenv("ICTSMC_NATIVE_COMMON_DIR", str(env[0]))
    before = {p.name:p.read_bytes() for p in env[0].iterdir()}
    with chart_server() as get:
        code, chart, cache = get("?source=native&symbol=XAUUSD&timeframe=H1")
        assert code == 200 and cache == "no-store"
        assert (chart["symbol"],chart["timeframe"],chart["source_type"]) == ("XAUUSD","H1","local_native_unattested")
        assert chart["time_basis"] == "BROKER_SERVER_RAW_UNVERIFIED"
        assert chart["volume_type"] == "MT5_TICK_VOLUME"
        assert chart["total_rows"] == 3 and chart["requested_bars"] == 160
        assert chart["series_status"] == "partial"
        assert chart["digest"] == receipt["receipt_sha256"]
        assert chart["observed_at_utc"] == receipt["local_observed_utc"]
        assert chart["observation_age_seconds"] > 0 and not chart["current_quote_verified"]
        assert chart["server_time_mapping_verified"] is False and chart["strategy_data_eligible"] is False
        assert chart["live"] is False and chart["execution_authorized"] is False
        assert chart["premium_discount"]["status"] == "unavailable"
        assert len(chart["bars"]) == 3 and all(b["volume"] == 5 for b in chart["bars"])
        assert all(b["timestamp"].isdigit() for b in chart["bars"])
        assert not any(k in chart for k in ("login","server","token","bid","ask","snapshot_path"))
        assert "MetaQuotes-Demo" not in json.dumps(chart) and str(env[0]) not in json.dumps(chart)
        assert get("?source=native&symbol=XAUUSD&timeframe=M15")[0] == 404
        assert get("?source=native&symbol=EURUSD&timeframe=H1")[0] == 404
        assert get()[1]["symbol"] == "BTCUSDT"
    assert {p.name:p.read_bytes() for p in env[0].iterdir()} == before


@pytest.mark.parametrize("query",[
    "?source=native", "?source=native&symbol=XAUUSD&timeframe=H1&timeframe=M15",
    "?source=native&symbol=../secret&timeframe=H1", "?source=native&symbol=XAUUSD&timeframe=M5",
    "?source=live", "?source=bundled&symbol=XAUUSD", "?common-dir=evil",
])
def test_invalid_chart_query_does_not_silently_fallback(query):
    with chart_server() as get:
        code, body, _ = get(query)
        assert code == 400 and "bars" not in body


def test_tampered_archive_does_not_show_bundled_or_native_chart(env,monkeypatch):
    capture(env)
    monkeypatch.setenv("ICTSMC_NATIVE_COMMON_DIR",str(env[0]))
    reply=next(env[0].glob("ICTSMC_native_market_*.reply"))
    reply.write_bytes(reply.read_bytes()+b"\n")
    with chart_server() as get:
        code, body, _ = get("?source=native&symbol=XAUUSD&timeframe=H1")
        assert code == 503 and "bars" not in body


def test_unconfigured_source_does_not_fallback(monkeypatch,tmp_path):
    monkeypatch.setenv("ICTSMC_NATIVE_COMMON_DIR",str(tmp_path/"missing"))
    with chart_server() as get:
        code,body,_ = get("?source=native&symbol=XAUUSD&timeframe=H1")
        assert code == 503 and "bars" not in body and str(tmp_path) not in json.dumps(body)


def test_full_daily_chart_is_bounded(env,monkeypatch):
    receipt=capture(env,partial=False,tf="D1")
    monkeypatch.setenv("ICTSMC_NATIVE_COMMON_DIR",str(env[0]))
    with chart_server() as get:
        code,body,_=get("?source=native&symbol=XAUUSD&timeframe=D1")
        assert code==200 and body["digest"]==receipt["receipt_sha256"]
        assert body["total_rows"]==320 and len(body["bars"])==192
        assert body["series_status"]=="requested_count_observed"


def test_conflicting_same_second_receipts_rejected(env,monkeypatch):
    capture(env)
    capture(env,mutate=lambda out:out.__setitem__(12,out[12].replace("|100|101|99|100.5|","|100|102|99|100.6|")))
    monkeypatch.setenv("ICTSMC_NATIVE_COMMON_DIR",str(env[0]))
    with chart_server() as get:
        code,body,_=get("?source=native&symbol=XAUUSD&timeframe=H1")
        assert code==503 and "bars" not in body


def test_other_scope_archive_not_exposed(env,monkeypatch):
    capture(env)
    scope=env[0]/market.service.SCOPE
    rows=scope.read_text().splitlines()
    rows[-1]="5678"
    scope.write_text("\n".join(rows)+"\n")
    monkeypatch.setenv("ICTSMC_NATIVE_COMMON_DIR",str(env[0]))
    with chart_server() as get:
        code,body,_=get("?source=native&symbol=XAUUSD&timeframe=H1")
        assert code==404 and "bars" not in body


def test_newest_observation_selected_without_merging_old_bars(env,monkeypatch):
    old=capture(env,partial=False)
    common,_,token=env
    later=NOW+60
    (common/market.service.HEARTBEAT).write_text(f"{token}\n{later}\nready\n")
    (common/market.HEARTBEAT).write_text(f"{market.VERSION}\n{token}\n{later}\nready\n")
    def modify(out):
        out[6:9]=[str(later),str(later),str(later+7200)]
        q=out[10].split("|");q[2]=str((later+7200)*1000);out[10]="|".join(q)
        out[12]=out[12].replace("|100|101|99|100.5|","|100|102|99|100.6|")
    def poll(_):
        nonce=(common/market.QUEUE).read_text().splitlines()[2]
        fake_response(env,nonce,partial=True,mutate=modify)
    latest=market.run(common,symbol="XAUUSD",tf="H1",clock=lambda:later,sleeper=poll)
    monkeypatch.setenv("ICTSMC_NATIVE_COMMON_DIR",str(common))
    with chart_server() as get:
        code,body,_=get("?source=native&symbol=XAUUSD&timeframe=H1")
        assert code==200 and body["digest"]==latest["receipt_sha256"]!=old["receipt_sha256"]
        assert body["total_rows"]==3 and body["bars"][0]["close"]==100.6
