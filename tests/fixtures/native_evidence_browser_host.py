"""Local fixture host for actual HTTP/browser path; never connects to MT5."""
import os
import sys
from pathlib import Path
import tempfile
from http.server import ThreadingHTTPServer
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from test_native_forward_evidence import receipt,NOW
from ict_smc_quant.native_adaptive_service import install,SCOPE,HEARTBEAT
from ict_smc_quant.broker_manager import BrokerManagerState,make_handler
from ict_smc_quant.telemetry import TelemetryStore
from ict_smc_quant import native_market_snapshot as market
from test_native_market_snapshot import ready, fake_response

if __name__=="__main__":
    with tempfile.TemporaryDirectory() as directory:
        root=Path(directory); common=root/"common"; common.mkdir()
        data=root/"terminal"; (data/"MQL5"/"Scripts").mkdir(parents=True)
        install(common,data,server="MetaQuotes-Demo",login="1234")
        token=(common/SCOPE).read_text().splitlines()[1]
        (common/HEARTBEAT).write_text(f"{token}\n{NOW}\nready\n")
        receipt((common,data))
        market_env=(common,data,token);ready(market_env)
        def poll(_):
            nonce=(common/market.QUEUE).read_text().splitlines()[2]
            fake_response(market_env,nonce,partial=True)
        market.run(common,symbol="XAUUSD",tf="H1",clock=lambda:NOW,sleeper=poll)
        os.environ["ICTSMC_NATIVE_COMMON_DIR"]=str(common)
        state=BrokerManagerState(TelemetryStore(root/"telemetry.sqlite3"))
        with ThreadingHTTPServer(("127.0.0.1",8765),make_handler(state)) as server:
            try:server.serve_forever()
            finally:state.tasks.close()
