"""Loopback-only graphical broker manager and MT4 read-only bridge receiver.

Run locally on the Windows host containing MetaTrader. No order APIs exist.
The browser UI binds only to 127.0.0.1. MT4 must be a demo account and pair
using a one-time-displayed token stored in the OS keychain.
"""
from __future__ import annotations
import json, re, secrets, threading, time, sqlite3
from math import isfinite
from datetime import datetime, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
import os
from datetime import timedelta
from urllib.parse import parse_qs, urlparse

from .broker_connection import (
    BrokerConnectionConfig, MetaTrader5ReadOnlyAdapter, OSKeyringSecretProvider,
    TerminalKind, locate_broker,
)
from .telemetry import TelemetryStore, stable_account_id
from .demo_ledger import DemoLedger, capture_demo_exposure, verify_demo_scope
from .broker_risk_preview import preview as broker_risk_preview, _tick
from .broker_account_risk import capture_account_risk
from .broker_detection import account_detection
from .task_manager import TaskManager
from .workstation import historical_chart, native_chart
from .demo_readiness import readiness
from .temporal import session_schedule
from .timezone_preferences import timezone_view
from .secret_broker import provider_key_broker, FINANCIAL_DATASETS_PROVIDER, APIFY_PROVIDER

UI_PATH = Path(__file__).with_name("broker_manager.html")
PAIRING_REF = "mt4-readonly-bridge-pairing-token"
MT5_MANAGEMENT_PATHS = frozenset("/api/mt5/" + action for action in (
    "reconcile", "account-risk", "order-check", "risk-eligibility",
    "risk-preview", "contract", "connect", "disconnect", "forget",
))
SERVICE = OSKeyringSecretProvider


def latency_status(snapshot: dict | None, now: float | None = None) -> dict:
    if not snapshot:
        return {"state": "not_connected", "heartbeat_age_ms": None, "bridge_rtt_ms": None,
                "terminal_ping_ms": None, "jitter_ms": None}
    now = time.time() if now is None else now
    age = max(0.0, (now - float(snapshot.get("received_epoch", now))) * 1000)
    interval = float(snapshot.get("heartbeat_interval_ms", 5000))
    ping = snapshot.get("terminal_ping_ms")
    bridge = snapshot.get("bridge_rtt_ms")
    jitter = snapshot.get("jitter_ms")
    severe_latency = (ping is not None and float(ping) >= 500) or (bridge is not None and float(bridge) >= 1000)
    elevated_latency = (ping is not None and float(ping) >= 250) or (bridge is not None and float(bridge) >= 500) or (jitter is not None and float(jitter) >= 100)
    state = "stale" if age > interval * 4 else "high_latency" if severe_latency else "lagging" if age > interval * 2 or elevated_latency else "healthy"
    return {"state": state, "heartbeat_age_ms": round(age, 1),
            "bridge_rtt_ms": snapshot.get("bridge_rtt_ms"),
            "terminal_ping_ms": snapshot.get("terminal_ping_ms"),
            "jitter_ms": snapshot.get("jitter_ms")}


class BrokerManagerState:
    def __init__(self, telemetry_store: TelemetryStore | None = None):
        self.lock = threading.RLock()
        self.tasks = TaskManager(os.environ.get("ICTSMC_TASK_HISTORY_DB"))
        self.mt5_lock = threading.RLock()
        self.terminal_inventory_lock = threading.Lock()
        self.mt4_snapshot: dict | None = None
        self.mt4_last_gap_ms: float | None = None
        self.mt5_snapshot: dict | None = None
        self.mt5_last_ping_ms: float | None = None
        self.mt5_adapter = MetaTrader5ReadOnlyAdapter()
        self.mt5_config: BrokerConnectionConfig | None = None
        self.vault = SERVICE()
        self.provider_keys = provider_key_broker()
        self.provider_key_lock = threading.Lock()
        db_path = os.environ.get("ICTSMC_TELEMETRY_DB", str(Path.home() / ".ict_smc_quant" / "telemetry.sqlite3"))
        self.telemetry = telemetry_store or TelemetryStore(db_path)
        self.demo_ledger = DemoLedger(self.telemetry.path)
        self._mt5_history_scope: str | None = None
        self._mt5_history_deals_seen: set[str] = set()
        self._mt5_history_last_sync: dict[str, float] = {}

    def _record_snapshot(self, snapshot: dict | None) -> None:
        if not snapshot:
            return
        latency = latency_status(snapshot)
        inserted = self.telemetry.record_account_snapshot(snapshot, latency)
        if inserted:
            self.telemetry.record_operational_event(
                source=snapshot.get("terminal", "broker"), component="broker_connection",
                event_type="heartbeat", severity=("warning" if latency["state"] != "healthy" else "info"),
                detail="Broker heartbeat state: " + str(latency["state"]),
                metric_name="terminal_ping_ms", metric_value=latency.get("terminal_ping_ms"),
                unit="ms", raw={"latency": latency, "is_demo": snapshot.get("is_demo", False)},
            )

    @staticmethod
    def _mt5_snapshot_scope(config, snapshot, account) -> str:
        """Bind the cached account metadata to the verified terminal identity."""
        if (config is None or config.terminal != TerminalKind.MT5
                or config.account_label != "demo" or not snapshot
                or snapshot.get("terminal") != "MT5" or snapshot.get("is_demo") is not True
                or str(snapshot.get("login")) != str(config.login)
                or str(snapshot.get("server")).casefold() != config.server_name.casefold()
                or str(getattr(account, "login", "")) != str(config.login)
                or str(getattr(account, "server", "")).casefold() != config.server_name.casefold()
                or not isinstance(snapshot.get("currency"), str) or not snapshot["currency"]
                or getattr(account, "currency", None) != snapshot["currency"]):
            raise PermissionError("MT5 snapshot scope unavailable or changed")
        return stable_account_id("MT5", config.server_name, str(config.login))

    def _reject_mt5_history_scope(self) -> None:
        # Invalid scope invalidates the paired observation, never the broker's orders.
        try:
            self.mt5_adapter.disconnect()
        except Exception:
            self.mt5_adapter._connected = False
        finally:
            with self.lock:
                self.mt5_snapshot = None
        self.telemetry.record_operational_event(source="MT5", component="trade_history",
            event_type="history_scope_changed", severity="warning",
            detail="Demo identity or account currency unavailable or changed; history rejected")

    def _sync_mt5_closed_deals(self, mt5) -> None:
        # Serialize local pairing changes with the read, and pin a snapshot
        # before touching broker history. The terminal itself is not atomic.
        with self.mt5_lock:
            self._sync_mt5_closed_deals_locked(mt5)

    def _sync_mt5_closed_deals_locked(self, mt5) -> None:
        if not callable(getattr(mt5, "history_deals_get", None)):
            return
        with self.lock:
            config = self.mt5_config
            snapshot = dict(self.mt5_snapshot) if self.mt5_snapshot else None
        if config is None or snapshot is None:
            return

        def verified_scope():
            try:
                account = verify_demo_scope(mt5, config)
                return self._mt5_snapshot_scope(config, snapshot, account)
            except Exception as exc:
                raise PermissionError("MT5 history scope unverifiable") from exc

        try:
            account_id = verified_scope()
        except PermissionError:
            self._reject_mt5_history_scope()
            return

        # Rate-limit each canonical account separately, using monotonic time.
        # Keep only recent entries so the cache does not grow with pairings.
        now_epoch = time.monotonic()
        self._mt5_history_last_sync = {
            key: value for key, value in self._mt5_history_last_sync.items()
            if now_epoch - value < 30
        }
        if account_id in self._mt5_history_last_sync:
            return
        self._mt5_history_last_sync[account_id] = now_epoch
        now = datetime.now(timezone.utc)
        try:
            try:
                deals = mt5.history_deals_get(now - timedelta(days=30), now)
            finally:
                # A mismatched or unreadable terminal after the history call
                # invalidates the entire batch, even if the read succeeded.
                if verified_scope() != account_id:
                    raise PermissionError("MT5 history scope changed")
        except PermissionError:
            self._mt5_history_last_sync.pop(account_id, None)
            self._reject_mt5_history_scope()
            return
        except Exception as exc:
            self.telemetry.record_operational_event(source="MT5", component="trade_history",
                event_type="history_read_error", severity="warning", detail=type(exc).__name__)
            return
        if deals is None:
            return
        # Same verified history response, including opening deals. No extra
        # terminal call, no reconstruction across different account windows.
        try:
            from .mt5_episode_reconciliation import reconcile_observed_history
            review=reconcile_observed_history(deals,account_id=account_id,start=now-timedelta(days=30),end=now)
            self.telemetry.record_mt5_episode_review(account_id,snapshot["currency"],review)
        except (ValueError,TypeError,KeyError,AttributeError,OverflowError,OSError,ArithmeticError):
            self.telemetry.record_operational_event(source="MT5",component="trade_history",
                event_type="episode_review_unavailable",severity="warning",detail="Observed trade episode review unavailable")
        # A single-scope optimization only. SQLite's account-and-ticket unique
        # event key remains authoritative across switches and restarts.
        if self._mt5_history_scope != account_id:
            self._mt5_history_scope = account_id
            self._mt5_history_deals_seen.clear()
        exits = (getattr(mt5, "DEAL_ENTRY_OUT", 1), getattr(mt5, "DEAL_ENTRY_OUT_BY", 3), getattr(mt5, "DEAL_ENTRY_INOUT", 2))
        seen_in_batch = set()
        for deal in deals:
            if getattr(deal, "entry", None) not in exits:
                continue
            ticket = str(getattr(deal, "ticket", ""))
            if not ticket:
                continue
            if ticket in self._mt5_history_deals_seen:
                seen_in_batch.add(ticket)
                continue
            try:
                deal_time = datetime.fromtimestamp(int(deal.time), timezone.utc).isoformat()
                buy = getattr(mt5, "DEAL_TYPE_BUY", 0)
                trade = {
                    "terminal": "MT5", "server": snapshot["server"], "login": snapshot["login"],
                    "broker_company": snapshot["broker_company"], "currency": snapshot["currency"],
                    "ticket": ticket, "position_id": str(getattr(deal, "position_id", "")),
                    "instrument": str(getattr(deal, "symbol", "unknown")),
                    "direction": "short" if getattr(deal, "type", None) == buy else "long",
                    "closed_at_utc": deal_time, "volume": float(getattr(deal, "volume", 0.0)),
                    "gross_pnl": float(getattr(deal, "profit", 0.0)),
                    "commission": float(getattr(deal, "commission", 0.0)) + float(getattr(deal, "fee", 0.0)),
                    "swap": float(getattr(deal, "swap", 0.0)), "funding": 0.0,
                    "costs_complete": False, "strategy_id": "unattributed", "source": "MT5_HISTORY_DEAL",
                }
                self.telemetry.record_closed_trade(trade)
                self._mt5_history_deals_seen.add(ticket)
                seen_in_batch.add(ticket)
            except (TypeError, ValueError, KeyError, AttributeError, OverflowError, OSError):
                self.telemetry.record_operational_event(source="MT5", component="trade_history",
                    event_type="invalid_deal", severity="warning",
                    detail="Broker history deal failed telemetry validation",
                    event_key="mt5-invalid-deal-" + account_id + "-" + ticket)
        self._mt5_history_deals_seen = seen_in_batch

    def pair_mt4(self) -> str:
        token = secrets.token_urlsafe(32)
        self.vault.store_secret(PAIRING_REF, token)
        return token

    def accept_mt4(self, token: str, payload: dict, received: float) -> None:
        expected = self.vault.get_secret(PAIRING_REF)
        if not secrets.compare_digest(token, expected):
            raise PermissionError("MT4 bridge pairing token rejected")
        if payload.get("is_demo") is not True:
            raise PermissionError("Only MT4 demo accounts are accepted during integration testing")
        required = ("broker_company", "server", "login", "currency", "balance", "equity")
        if any(payload.get(k) in (None, "") for k in required):
            raise ValueError("MT4 heartbeat is missing required account metadata")
        try:
            numeric = [float(payload.get(k, 0)) for k in ("balance", "equity", "free_margin", "terminal_ping_ms", "bridge_rtt_ms")]
            expected_gap = float(payload.get("heartbeat_interval_ms", 5000))
            if not all(isfinite(value) for value in numeric + [expected_gap]):
                raise ValueError("MT4 telemetry contains a non-finite numeric value")
            if any(value < 0 for value in numeric) or not 1000 <= expected_gap <= 30000:
                raise ValueError("MT4 telemetry contains an invalid metric or heartbeat interval")
        except (TypeError, ValueError) as exc:
            raise ValueError("Invalid MT4 telemetry values") from exc
        with self.lock:
            previous = self.mt4_snapshot
            gap = (received - previous["received_epoch"]) * 1000 if previous else None
            jitter = abs(gap - expected_gap) if gap is not None else None
            self.mt4_last_gap_ms = jitter
            self.mt4_snapshot = {
                "terminal": "MT4", "broker_company": str(payload["broker_company"])[:160],
                "server": str(payload["server"])[:160], "login": str(payload["login"])[:80],
                "currency": str(payload["currency"])[:12], "balance": float(payload["balance"]),
                "equity": float(payload["equity"]), "free_margin": float(payload.get("free_margin", 0)),
                "leverage": int(payload.get("leverage", 0)), "is_demo": True,
                "terminal_ping_ms": max(0, int(payload.get("terminal_ping_ms", 0))),
                "bridge_rtt_ms": max(0, int(payload.get("bridge_rtt_ms", 0))),
                "heartbeat_interval_ms": expected_gap, "received_epoch": received,
                "observed_at_utc": datetime.now(timezone.utc).isoformat(),
                "jitter_ms": round(jitter, 1) if jitter is not None else None,
                "trading_allowed": bool(payload.get("trading_allowed", False)),
                "broker_detection":{"platform":"MT4","account_mode":"demo","margin_model":"unverified",
                    "broker_execution_business_model":"unverified","legal_entity":"unverified","execution_authorized":False},
            }

        self._record_snapshot(dict(self.mt4_snapshot))

    def refresh_mt5(self) -> None:
        with self.mt5_lock:
            self._refresh_mt5_locked()

    def _refresh_mt5_locked(self) -> bool:
        if self.mt5_adapter is None or not getattr(self.mt5_adapter, "_connected", False):
            return self.mt5_snapshot is None
        try:
            mt5 = self.mt5_adapter._library()
            terminal = mt5.terminal_info()
            account = mt5.account_info()
            config = self.mt5_config
            if (terminal is None or account is None or not getattr(terminal,"connected",False)
                or config is None or str(account.login)!=config.login
                or str(account.server).casefold()!=config.server_name.casefold()
                or getattr(account,"trade_mode",None)!=getattr(mt5,"ACCOUNT_TRADE_MODE_DEMO",-1)):
                self.mt5_adapter.disconnect()
                with self.lock:
                    self.mt5_snapshot = None
                return True
            with self.lock:
                cached = dict(self.mt5_snapshot) if self.mt5_snapshot else None
            if cached is None:
                return True
            try:
                self._mt5_snapshot_scope(config, cached, account)
            except PermissionError:
                self._reject_mt5_history_scope()
                return True
            ping_us = int(getattr(terminal, "ping_last", 0) or 0)
            ping_ms = round(ping_us / 1000, 1)
            detection = account_detection(mt5,account,terminal)
            with self.lock:
                ping_jitter = abs(ping_ms - self.mt5_last_ping_ms) if self.mt5_last_ping_ms is not None else None
                self.mt5_last_ping_ms = ping_ms
                if self.mt5_snapshot is not None:
                    self.mt5_snapshot.update({
                        "balance": float(account.balance), "equity": float(account.equity),
                        "free_margin": float(account.margin_free),
                        "terminal_ping_ms": ping_ms,
                        "received_epoch": time.time(), "observed_at_utc": datetime.now(timezone.utc).isoformat(),
                        "heartbeat_interval_ms": 5000,
                        "broker_detection": detection,
                        "bridge_rtt_ms": None, "jitter_ms": round(ping_jitter, 1) if ping_jitter is not None else None,
                    })
                    snapshot = dict(self.mt5_snapshot)
                else:
                    snapshot = None
            self._record_snapshot(snapshot)
            self._sync_mt5_closed_deals(mt5)
            return True
        except Exception as exc:
            self.telemetry.record_operational_event(
                source="broker-manager", component="mt5_poll", event_type="poll_error",
                severity="warning", detail=type(exc).__name__,
            )
            return False

    def reconcile_demo(self):
        """Explicit read-only inventory and history snapshot; never dispatch."""
        with self.mt5_lock:
            if self.mt5_config is None or not getattr(self.mt5_adapter, "_connected", False):
                raise ValueError("Read-only demo account not connected")
            try:
                receipt = capture_demo_exposure(self.mt5_adapter._library(), self.mt5_config)
                self.demo_ledger.record(receipt)
                return self.demo_ledger.status(receipt["account_id"])
            except Exception as exc:
                account_id = stable_account_id("mt5", self.mt5_config.server_name, str(self.mt5_config.login))
                if isinstance(exc, PermissionError):
                    try:
                        self.mt5_adapter.disconnect()
                    finally:
                        with self.lock:
                            self.mt5_snapshot = None
                self.demo_ledger.record_failure(account_id)
                raise ValueError("Demo inventory unavailable or inconsistent; no authority granted") from None

    def reconcile_account_risk(self):
        """Read-only account-wide protective-risk evidence, never execution."""
        with self.mt5_lock:
            config=self.mt5_config
            if config is None or not getattr(self.mt5_adapter,"_connected",False):
                raise ValueError("Read-only demo account not connected")
            account_id=stable_account_id("mt5",config.server_name,str(config.login))
            try:
                inventory,risk=capture_account_risk(self.mt5_adapter._library(),config)
                self.demo_ledger.record(inventory)
                self.demo_ledger.record_account_risk(risk)
                return self.demo_ledger.account_risk_status(account_id)
            except Exception as exc:
                if isinstance(exc,PermissionError):
                    try:self.mt5_adapter.disconnect()
                    finally:
                        with self.lock:self.mt5_snapshot=None
                self.demo_ledger.record_failure(account_id)
                raise ValueError("Broker account risk unavailable or inconsistent; no authority granted") from None

    def evaluate_demo_candidate(self, inputs: dict, *, check_only=False):
        """Refresh both scoped receipts and persist an explicitly blocked decision."""
        with self.mt5_lock:
            config=self.mt5_config
            if config is None or not getattr(self.mt5_adapter,"_connected",False):
                raise ValueError("Read-only demo account not connected")
            account_id=stable_account_id("mt5",config.server_name,str(config.login))
            api=self.mt5_adapter._library()
            try:
                inventory,risk=capture_account_risk(api,config)
                self.demo_ledger.record(inventory)
                risk=self.demo_ledger.record_account_risk(risk)
                candidate=broker_risk_preview(api,config,**inputs)
                candidate=self.demo_ledger.record_valuation(candidate)
                # Re-observe inventory and exact quote after valuation to catch
                # changed holdings, transactions or account scope. This read is
                # evidence only, and must not replace the linked receipt.
                observed=capture_demo_exposure(api,config)
                check_time=datetime.now(timezone.utc)
                quote=_tick(api,candidate["symbol"],check_time)
                current_quotes={symbol:list(_tick(api,symbol,check_time)) for symbol in risk["quote_receipts"]}
                current_contracts={}
                for symbol,fields in risk["contract_receipts"].items():
                    info=api.symbol_info(symbol)
                    current_contracts[symbol]={k:getattr(info,k,None) for k in fields}
                info=api.symbol_info(candidate["symbol"])
                current_candidate={k:getattr(info,k,None) for k in candidate["contract_receipt"]}
                verify_demo_scope(api,config)
                decision=self.demo_ledger.evaluate_candidate_risk(account_id,risk["risk_receipt_id"],
                    candidate["valuation_receipt_id"],observed_inventory=observed,current_quote=quote,
                    current_inventory_quotes=current_quotes,current_inventory_contracts=current_contracts,
                    current_candidate_contract=current_candidate,now=datetime.now(timezone.utc))
                result={"decision":decision,"valuation":candidate}
                if check_only:
                    from .broker_order_check import check_demo_candidate
                    receipt=check_demo_candidate(api,config,valuation=candidate,decision=decision,expected_inventory=observed)
                    result["order_check"]=self.demo_ledger.record_order_check(receipt)
                return result
            except Exception as exc:
                if isinstance(exc,PermissionError):
                    try:self.mt5_adapter.disconnect()
                    finally:
                        with self.lock:self.mt5_snapshot=None
                self.demo_ledger.record_failure(account_id)
                raise ValueError("Broker evidence unavailable or inconsistent; no authority granted") from None

    def terminal_inventory(self) -> dict:
        from .terminal_inventory import discover_terminals, project_broker_observations, native_server_hint
        acquired = self.terminal_inventory_lock.acquire(blocking=False)
        try:
            result = (discover_terminals() if acquired else
                      {"status":"busy","terminals":[],"execution_authorized":False,
                       "observed_at":datetime.now(timezone.utc).isoformat()})
            with self.lock:
                mt4 = dict(self.mt4_snapshot) if self.mt4_snapshot else None
                mt5 = dict(self.mt5_snapshot) if self.mt5_snapshot else None
                config = self.mt5_config
                if (not mt5 or not config or not getattr(self.mt5_adapter,"_connected",False)
                        or config.account_label!="demo" or str(mt5.get("login"))!=config.login
                        or str(mt5.get("server")).casefold()!=config.server_name.casefold()):
                    mt5 = None
            result["broker_observations"] = project_broker_observations({"MT4":mt4,"MT5":mt5})
            result["native_server_hint"] = native_server_hint() if acquired else None
            return result
        finally:
            if acquired:
                self.terminal_inventory_lock.release()

    def status(self) -> dict:
        # Status polling must not queue behind a slow native reconciliation.
        # A cached snapshot is observation history, NOT a new broker heartbeat.
        acquired = self.mt5_lock.acquire(blocking=False)
        refresh_state = "busy"
        try:
            if acquired:
                refresh_state = "observed" if self._refresh_mt5_locked() else "unavailable"
            with self.lock:
                mt4 = dict(self.mt4_snapshot) if self.mt4_snapshot else None
                mt5 = dict(self.mt5_snapshot) if self.mt5_snapshot else None
                credential_selected = self.mt5_config is not None
        finally:
            if acquired:
                self.mt5_lock.release()
        mt5_latency = latency_status(mt5)
        if refresh_state != "observed":
            mt5_latency.update(last_observed_state=mt5_latency["state"], state=refresh_state)
        mt5_latency["refresh_state"] = refresh_state
        account_id = stable_account_id("mt5",mt5["server"],mt5["login"]) if mt5 else None
        reconciliation=self.demo_ledger.status(account_id)
        account_risk=self.demo_ledger.account_risk_status(account_id)
        order_check=self.demo_ledger.order_check_status(account_id)
        if mt5_latency["state"] != "healthy":
            reconciliation = {**reconciliation, "fresh": False}
            account_risk = {**account_risk, "fresh": False}
            order_check = {**order_check, "fresh": False}
        now=datetime.now(timezone.utc)
        try:
            timezone_preference=timezone_view(self.telemetry.display_timezone(),now=now)
            session_context=session_schedule(now,timezone_preference["display_zone"])
        except (ValueError,TypeError,OverflowError,sqlite3.Error,OSError):
            timezone_preference=None
            session_context=None
        return {
            "mt4": mt4, "mt4_latency": latency_status(mt4),
            "mt5": mt5, "mt5_latency": mt5_latency,
            "broker_matches": [m.profile.display_name for m in locate_broker(
                (mt4 or {}).get("broker_company", (mt5 or {}).get("broker_company", "")))],
            "execution_mode": "READ_ONLY_DEMO_VALIDATION",
            "session_context": session_context,
            "timezone_preference": timezone_preference,
            "telemetry": self.telemetry.summary(),
            "storage": {"diagnostic_history_persistent": self.tasks.history_path is not None,
                        "telemetry_persistent": True},
            "mt5_credential_selected": credential_selected,
            "demo_readiness": readiness(snapshot=mt5,latency=mt5_latency,credential_selected=credential_selected,
                                       persistent_diagnostics=self.tasks.history_path is not None, reconciliation=reconciliation, account_risk=account_risk, order_check=order_check),
        }


def make_handler(state: BrokerManagerState):
    class Handler(BaseHTTPRequestHandler):
        server_version = "ICTSMC-BrokerManager/0.1"
        def _json(self, code: int, data: dict):
            try:
                raw = json.dumps(data, allow_nan=False).encode()
            except (ValueError, TypeError, OverflowError):
                code = 503
                raw = b'{"error":"Response contains unavailable or invalid numeric data"}'
            self.send_response(code)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Content-Length", str(len(raw)))
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(raw)

        def _local_host(self):
            host = self.headers.get("Host", "")
            return self.client_address[0] in ("127.0.0.1","::1") and host in ("127.0.0.1", "localhost", "[::1]", *[f"{h}:{self.server.server_port}" for h in ("127.0.0.1","localhost","[::1]")])

        def do_GET(self):
            if not self._local_host():
                return self._json(403, {"error": "Loopback host only"})
            path = urlparse(self.path).path
            if path == "/":
                body = UI_PATH.read_bytes()
                self.send_response(200)
                self.send_header("Content-Type", "text/html; charset=utf-8")
                self.send_header("Content-Security-Policy", "default-src 'self'; style-src 'self' 'unsafe-inline'; script-src 'self' 'unsafe-inline'; connect-src 'self'; object-src 'none'; base-uri 'none'; frame-ancestors 'none'")
                self.send_header("X-Content-Type-Options", "nosniff")
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)
            elif path == "/api/chart":
                try:
                    query=parse_qs(urlparse(self.path).query,keep_blank_values=True,
                                   strict_parsing=True,max_num_fields=3)
                except ValueError:
                    return self._json(400,{"error":"Invalid chart query"})
                if not query or query=={"source":["bundled"]}:
                    try:
                        return self._json(200,historical_chart())
                    except (ValueError,OSError):
                        return self._json(503,{"error":"Bundled historical chart unavailable"})
                if (set(query)!={"source","symbol","timeframe"} or query["source"]!=["native"]
                    or any(len(v)!=1 for v in query.values())
                    or not re.fullmatch(r"[A-Za-z0-9._#:+-]{1,80}",query["symbol"][0])
                    or query["timeframe"][0] not in {"D1","H4","H1","M30","M15","M1"}):
                    return self._json(400,{"error":"Exact native symbol and timeframe required"})
                try:
                    return self._json(200,native_chart(query["symbol"][0],query["timeframe"][0]))
                except LookupError:
                    return self._json(404,{"error":"Selected native series unavailable"})
                except (ImportError,OSError,ValueError,TypeError,OverflowError,AttributeError):
                    return self._json(503,{"error":"Native market archive unavailable or invalid"})
            elif path == "/api/tasks":
                query = parse_qs(urlparse(self.path).query)
                try:
                    self._json(200, {"tasks": state.tasks.status(summary=query.get("summary")==["1"],
                        kind=query.get("kind",[None])[0])})
                except ValueError as exc:
                    self._json(400, {"error":str(exc)})
            elif path == "/api/terminals":
                if urlparse(self.path).query:
                    return self._json(400, {"error":"Terminal inventory accepts no parameters"})
                self._json(200, state.terminal_inventory())
            elif path == "/api/provider-keys":
                if urlparse(self.path).query:
                    return self._json(400, {"error": "Provider key status accepts no query"})
                if not state.provider_key_lock.acquire(blocking=False):
                    return self._json(409, {"error": "Credential operation in progress"})
                try:
                    response = (200, {"providers": state.provider_keys.key_status(),
                                      "execution_authorized": False})
                finally:
                    state.provider_key_lock.release()
                # The credential snapshot is complete. A client can see the
                # response as soon as writing begins, so release before writing.
                return self._json(*response)
            elif path == "/api/timezone":
                if urlparse(self.path).query:
                    return self._json(400, {"error":"Timezone preference accepts no query parameters"})
                try:
                    return self._json(200,timezone_view(state.telemetry.display_timezone()))
                except (ValueError,TypeError,OverflowError,sqlite3.Error,OSError):
                    return self._json(503,{"error":"Saved display timezone unavailable; no automatic change"})
            elif path == "/api/status":
                self._json(200, state.status())
            elif path == "/api/native-evidence":
                from .native_evidence_status import native_evidence_summary
                self._json(200, native_evidence_summary())
            elif path == "/api/validation-evidence":
                from .validation_status import validation_summary
                try:
                    self._json(200, validation_summary())
                except (OSError, ValueError, TypeError):
                    self._json(503, {"error":"Packaged validation evidence unavailable"})
            elif path == "/api/telemetry/summary":
                self._json(200, state.telemetry.summary())
            elif path == "/api/telemetry/accounts":
                self._json(200, state.telemetry.account_options())
            elif path == "/api/telemetry/paper-coverage":
                if urlparse(self.path).query:
                    return self._json(400, {"error":"Paper coverage accepts no query parameters"})
                try:
                    result=state.telemetry.paper_decision_coverage()
                    if len(result["groups"])>256:
                        raise ValueError("paper coverage exceeds display bound")
                except (ValueError,TypeError,OverflowError,sqlite3.Error,OSError):
                    return self._json(503,{"error":"Paper coverage unavailable or exceeds report bound"})
                self._json(200,result)
            elif path == "/api/telemetry/paper-performance":
                if urlparse(self.path).query:
                    return self._json(400, {"error":"Paper performance accepts no query parameters"})
                try:
                    result=state.telemetry.paper_performance()
                    if len(result["groups"])>256:
                        raise ValueError("paper scorecard exceeds display bound")
                except (ValueError,TypeError,OverflowError,sqlite3.Error,OSError):
                    return self._json(503,{"error":"Paper evidence unavailable or exceeds report bound"})
                self._json(200,result)
            elif path == "/api/telemetry/performance":
                query = parse_qs(urlparse(self.path).query, keep_blank_values=True)
                if set(query) - {"account_id", "starting_equity", "strategy_id"} or any(len(v)!=1 for v in query.values()):
                    return self._json(400, {"error": "Unambiguous performance query required"})
                account_id = query.get("account_id", [""])[0]
                equity_text = query.get("starting_equity", [""])[0]
                if not account_id or not equity_text:
                    return self._json(400, {"error": "account_id and starting_equity query parameters are required"})
                try:
                    result = state.telemetry.performance_for_account(
                        account_id, float(equity_text), query.get("strategy_id", [None])[0]
                    )
                except LookupError:
                    return self._json(404, {"error": "Account telemetry not found"})
                except (TypeError, ValueError, OverflowError) as exc:
                    return self._json(400, {"error": str(exc)})
                self._json(200, result)
            else:
                self._json(404, {"error": "Not found"})

        def _reject_post(self, message: str):
            # Closing a socket with a small POST body still pending can cause
            # TCP reset instead of delivering the denial (notably on Windows).
            # Never decode, log, authenticate or dispatch a rejected body.
            # Only discard explicitly framed bounded bytes, for a total
            # bounded interval; malformed/oversized/ambiguous framing is closed.
            self.close_connection = True
            lengths = self.headers.get_all("Content-Length", [])
            if (len(lengths) == 1 and
                    re.fullmatch(r"[0-9]{1,5}", lengths[0]) and
                    self.headers.get("Transfer-Encoding") is None):
                remaining = int(lengths[0])
                if 0 < remaining <= 16384:
                    previous = self.connection.gettimeout()
                    deadline = time.monotonic() + 0.25
                    try:
                        while remaining:
                            budget = deadline - time.monotonic()
                            if budget <= 0:
                                break
                            self.connection.settimeout(budget)
                            chunk = self.rfile.read1(remaining)
                            if not chunk:
                                break
                            remaining -= len(chunk)
                    except OSError:
                        pass  # best-effort transport cleanup, denial unchanged
                    finally:
                        self.connection.settimeout(previous)
            return self._json(403, {"error": message})

        def do_POST(self):
            if not self._local_host():
                return self._reject_post("Loopback host only")
            origin = self.headers.get("Origin")
            path = urlparse(self.path).path
            # Only the paired MT4 bridge may omit Origin; it authenticates separately.
            if path != "/api/mt4/heartbeat" and origin != "http://" + self.headers.get("Host", ""):
                return self._reject_post("Same-origin management request required")
            if path == "/api/mt4/heartbeat" and origin is not None and origin != "http://" + self.headers.get("Host", ""):
                return self._reject_post("Cross-origin request rejected")
            acquired_mt5 = False
            try:
                length = int(self.headers.get("Content-Length", "0"))
                if length <= 0 or length > 16384:
                    return self._json(413, {"error": "Invalid request size"})
                payload = json.loads(self.rfile.read(length))
                if path in MT5_MANAGEMENT_PATHS:
                    # Do not queue a second broker operation after the caller has
                    # timed out or another browser/tab is already working.
                    acquired_mt5 = state.mt5_lock.acquire(blocking=False)
                    if not acquired_mt5:
                        return self._json(409, {"code": "broker_busy",
                            "error": "Broker operation in progress; check status before requesting another.",
                            "execution_authorized": False})
                if path == "/api/provider-keys":
                    # This route accepts only an explicit operator action and
                    # known provider ID. No arbitrary destination or tool invocation.
                    if urlparse(self.path).query or not isinstance(payload, dict):
                        return self._json(400, {"error": "Invalid provider key request"})
                    action = payload.get("action")
                    expected = ({"action", "provider", "api_key"} if action == "save"
                                else {"action", "provider", "approved"} if action == "discover"
                                else {"action", "provider", "approved", "run_id"} if action == "import_calendar"
                                else {"action", "provider"})
                    if action not in ("save", "forget", "discover", "import_calendar") or set(payload) != expected:
                        return self._json(400, {"error": "Invalid provider key request"})
                    if action == "import_calendar":
                        if payload["provider"] != APIFY_PROVIDER or payload["approved"] is not True:
                            return self._json(403, {"error": "Explicit Apify completed-run import approval required"})
                        root = os.environ.get("ICT_SMC_DATA_DIR")
                        if not root or not Path(root).is_dir() or Path(root).is_symlink():
                            return self._json(503, {"error": "Configured system data directory unavailable"})
                        if not state.provider_key_lock.acquire(blocking=False):
                            return self._json(409, {"error": "Credential operation in progress"})
                        try:
                            from .apify_calendar import read_completed_run, store_snapshot
                            receipt = read_completed_run(state.provider_keys, payload["run_id"], approved=True)
                            store_snapshot(receipt, root)
                            response = (200, {"providers": state.provider_keys.key_status(),
                                "calendar_import": {"status": "supplemental_imported",
                                    "events": len(receipt["events"]), "calendar_verified": False},
                                "execution_authorized": False})
                        except Exception:
                            response = (503, {"error": "Completed Apify calendar import unavailable"})
                        finally:
                            state.provider_key_lock.release()
                        return self._json(*response)
                    if action == "discover":
                        if payload["provider"] != FINANCIAL_DATASETS_PROVIDER or payload["approved"] is not True:
                            return self._json(403, {"error": "Explicit known-provider discovery approval required"})
                        if not state.provider_key_lock.acquire(blocking=False):
                            return self._json(409, {"error": "Credential operation in progress"})
                        try:
                            import asyncio
                            from .mcp_gateway import discover_financial_datasets
                            result = asyncio.run(asyncio.wait_for(
                                discover_financial_datasets(state.provider_keys, approved=True), timeout=12
                            ))
                            if result.get("execution_authorized") is not False:
                                raise ValueError("Unexpected discovery authority")
                            response = (200, {"providers": state.provider_keys.key_status(),
                                "discovery": {"status": "discovery_ready", "tools_advertised": len(result["tools"])},
                                "execution_authorized": False})
                        except Exception:
                            response = (503, {"error": "Provider discovery unavailable; check key and provider"})
                        finally:
                            state.provider_key_lock.release()
                        return self._json(*response)
                    if not state.provider_key_lock.acquire(blocking=False):
                        return self._json(409, {"error": "Credential operation in progress"})
                    try:
                        if action == "save":
                            state.provider_keys.save_key(payload["provider"], payload["api_key"])
                        else:
                            state.provider_keys.forget_key(payload["provider"])
                        response = (200, {"providers": state.provider_keys.key_status(),
                                          "execution_authorized": False})
                    except ValueError:
                        response = (400, {"error": "Unknown provider or invalid API key"})
                    except Exception:
                        response = (503, {"error": "Native OS keychain unavailable"})
                    finally:
                        state.provider_key_lock.release()
                    return self._json(*response)
                if path == "/api/timezone":
                    if urlparse(self.path).query or not isinstance(payload,dict) or set(payload)!={"display_zone"}:
                        return self._json(400,{"error":"Explicit display_zone required"})
                    try:
                        return self._json(200,timezone_view(state.telemetry.set_display_timezone(payload["display_zone"])))
                    except (sqlite3.Error,OSError,OverflowError):
                        return self._json(503,{"error":"Timezone preference could not be saved"})
                if path == "/api/tasks":
                    if payload.get("action") in ("pause","resume","stop"):
                        return self._json(200, state.tasks.control(payload.get("id"),payload["action"]))
                    kind=payload.get("kind")
                    if kind=="daily_plan":
                        return self._json(202,state.tasks.start(kind,display_zone=state.telemetry.display_timezone()["display_zone"]))
                    return self._json(202, state.tasks.start(kind))
                if path == "/api/mt4/pair":
                    token = state.pair_mt4()
                    return self._json(200, {"pairing_token": token,
                        "instructions": "Copy once into the MT4 EA PairingToken input. It is stored in the OS keychain."})
                if path == "/api/mt4/heartbeat":
                    token = self.headers.get("Authorization", "").removeprefix("Bearer ").strip()
                    state.accept_mt4(token, payload, time.time())
                    return self._json(200, {"accepted": True, "mode": "READ_ONLY"})
                if path == "/api/mt5/reconcile":
                    if payload != {}:
                        return self._json(400, {"error":"Read-only reconciliation accepts no account or order input"})
                    return self._json(200, {"reconciliation":state.reconcile_demo()})
                if path == "/api/mt5/account-risk":
                    if payload != {}:
                        return self._json(400,{"error":"Read-only account risk accepts no order or account input"})
                    return self._json(200,{"account_risk":state.reconcile_account_risk()})
                if path == "/api/mt5/order-check":
                    if not isinstance(payload,dict) or set(payload)!={"symbol","side","volume","stop","target"}:
                        return self._json(400,{"error":"Exact check-only symbol, side, volume, stop and target required"})
                    return self._json(200,state.evaluate_demo_candidate(payload,check_only=True))
                if path == "/api/mt5/risk-eligibility":
                    if not isinstance(payload,dict) or set(payload)!={"symbol","side","volume","stop","target"}:
                        return self._json(400,{"error":"Exact symbol, side, volume, stop and target required"})
                    return self._json(200,state.evaluate_demo_candidate(payload))
                if path == "/api/mt5/risk-preview":
                    if not isinstance(payload,dict) or set(payload)!={"symbol","side","volume","stop","target"}:
                        return self._json(400,{"error":"Exact symbol, side, volume, stop and target required"})
                    with state.mt5_lock:
                        if state.mt5_config is None or not getattr(state.mt5_adapter,"_connected",False):
                            return self._json(400,{"error":"Read-only demo account not connected"})
                        try:
                            valuation=broker_risk_preview(state.mt5_adapter._library(),state.mt5_config,**payload)
                            valuation=state.demo_ledger.record_valuation(valuation)
                        except PermissionError:
                            state.mt5_adapter.disconnect()
                            with state.lock:state.mt5_snapshot=None
                            return self._json(403,{"error":"Demo account identity changed; valuation refused"})
                        except (ValueError,AttributeError,TypeError,OverflowError,OSError):
                            return self._json(400,{"error":"Broker contract, quote or protective valuation failed; no authority granted"})
                        return self._json(200,{"valuation":valuation})
                if path == "/api/mt5/contract":
                    with state.mt5_lock:
                        if state.mt5_config is None:
                            return self._json(400,{"error":"Read-only demo account not connected"})
                        result=state.mt5_adapter.inspect_symbol(payload.get("symbol"),state.mt5_config)
                        return self._json(200,{"contract":result})
                if path == "/api/mt5/connect":
                    if payload.get("environment") != "demo":
                        return self._json(403, {"error": "Only explicitly selected demo accounts may be paired in this milestone"})
                    fields = ("broker_name", "server_name", "login", "password")
                    if any(not str(payload.get(k, "")).strip() for k in fields):
                        return self._json(400, {"error": "Broker, exact server, login and password are required"})
                    import hashlib
                    ref = "broker-credential-" + hashlib.sha256(
                        f"mt5|{payload['server_name']}|{payload['login']}".encode()).hexdigest()[:24]
                    config = BrokerConnectionConfig(TerminalKind.MT5, str(payload["broker_name"]),
                        str(payload["server_name"]), str(payload["login"]), ref,
                        str(payload.get("terminal_path") or "") or None, "demo")
                    class TransientSecret:
                        def get_secret(self, credential_ref):
                            return str(payload["password"])
                    with state.mt5_lock:
                        state.mt5_adapter.disconnect()
                        with state.lock:
                            state.mt5_snapshot = None
                            state.mt5_config = None
                        result = state.mt5_adapter.connect_read_only(config, TransientSecret())
                        try:
                            state.demo_ledger.record_failure(stable_account_id("mt5",result.server_name,result.login),reason="session_changed")
                            state.vault.store_secret(ref, str(payload["password"]))
                        except Exception:
                            state.mt5_adapter.disconnect()
                            raise
                        with state.lock:
                            state.mt5_config = config
                            state.mt5_snapshot = {
                                "terminal": "MT5", "broker_company": result.broker_name,
                                "server": result.server_name, "login": result.login,
                                "currency": result.currency, "balance": result.balance,
                                "equity": result.equity, "free_margin": result.margin_free,
                                "leverage": result.leverage, "is_demo": True,
                                "trading_allowed": result.trading_allowed,
                                "account_mode": result.account_mode,
                                "broker_detection":getattr(result,"broker_detection",None),
                                "terminal_ping_ms": None, "bridge_rtt_ms": None,
                                "heartbeat_interval_ms": 5000, "received_epoch": time.time(),
                                "jitter_ms": None,
                                "observed_at_utc": result.observed_at_utc,
                            }
                        state._record_snapshot(dict(state.mt5_snapshot))
                        return self._json(200, {"connected": True, "mode": "READ_ONLY_DEMO",
                            "account": state.mt5_snapshot})
                if path in ("/api/mt5/disconnect","/api/mt5/forget"):
                    if path.endswith("/forget"):
                        with state.mt5_lock:
                            if state.mt5_config is None:
                                raise ValueError("No selected MT5 account")
                            state.vault.delete_secret(state.mt5_config.credential_ref)
                            state.mt5_adapter.disconnect()
                            with state.lock:
                                state.mt5_config = None
                                state.mt5_snapshot = None
                        return self._json(200, {"forgotten": True})
                    with state.mt5_lock:
                        state.mt5_adapter.disconnect()
                        with state.lock:
                            state.mt5_snapshot = None
                    return self._json(200, {"disconnected": True})
                return self._json(404, {"error": "Not found"})
            except PermissionError as exc:
                return self._json(403, {"error": str(exc)})
            except Exception as exc:
                return self._json(400, {"error": str(exc)})
            finally:
                if acquired_mt5:
                    state.mt5_lock.release()

        def log_message(self, fmt, *args):
            # Avoid logging request bodies, tokens, credentials or account identifiers.
            return
    return Handler


def serve(host: str = "127.0.0.1", port: int = 8765):
    if host not in ("127.0.0.1", "localhost"):
        raise ValueError("Broker manager must bind to loopback only")
    state = BrokerManagerState()
    server = ThreadingHTTPServer((host, port), make_handler(state))
    print(f"Local broker manager: http://127.0.0.1:{server.server_port}")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()
        state.tasks.close()


if __name__ == "__main__":
    serve()
