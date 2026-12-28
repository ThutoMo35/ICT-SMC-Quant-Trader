"""Durable demo account reconciliation receipts and order-lifecycle journal.

The broker adapter is read-only. This module never sends, modifies or closes an
order. A receipt is not an atomic broker risk snapshot or execution authority.
"""
from __future__ import annotations

from contextlib import contextmanager
from datetime import datetime, timedelta, timezone
from hashlib import sha256
import json
from math import isfinite
from pathlib import Path
import sqlite3

from .telemetry import stable_account_id

SCHEMA_VERSION = 1
MAX_ROWS = 100_000
MAX_AGE_SECONDS = 30
# A broker outcome is not a fill unless a verified deal confirms it.
TRANSITIONS = {
    "prepared": {"checking"},
    "checking": {"check_passed", "check_rejected", "check_unknown"},
    "check_passed": {"submission_started", "cancelled"},
    "submission_started": {"broker_accepted", "broker_rejected", "submission_unknown"},
    "broker_accepted": {"partially_filled", "filled", "cancelled", "submission_unknown"},
    "partially_filled": {"partially_filled", "filled"},
    "filled": {"partially_closed", "closed"},
    "partially_closed": {"partially_closed", "closed"},
    # Uncertain states require independently observed reconciliation.
    "check_unknown": {"cancelled"},
    "submission_unknown": {"broker_accepted", "broker_rejected", "partially_filled", "filled", "cancelled"},
}
FINAL = frozenset({"check_rejected", "broker_rejected", "cancelled", "closed"})
DEAL_EVENTS = frozenset({"partially_filled", "filled", "partially_closed", "closed"})


def _utc(value: datetime) -> str:
    if not isinstance(value, datetime) or value.utcoffset() != timedelta(0):
        raise ValueError("UTC timestamp required")
    return value.isoformat(timespec="microseconds")


def _number(value, *, minimum=None) -> float:
    if type(value) not in (int, float) or not isfinite(value) or (minimum is not None and value < minimum):
        raise ValueError("invalid broker numeric value")
    return float(value)


def _ticket(value) -> str:
    if type(value) is not int or value <= 0:
        raise ValueError("invalid broker ticket")
    return str(value)


def _integer(value, *, minimum=0) -> int:
    if type(value) is not int or value < minimum:
        raise ValueError("invalid broker integer")
    return value


def _text(value, *, allow_empty=False) -> str:
    if not isinstance(value, str) or len(value) > 100 or (not value and not allow_empty):
        raise ValueError("invalid broker text value")
    return value


def _json(value) -> str:
    return json.dumps(value, sort_keys=True, separators=(",", ":"), allow_nan=False)


def _digest(value) -> str:
    return sha256(_json(value).encode()).hexdigest()


def _rows(raw, normalize):
    if raw is None or not isinstance(raw, (tuple, list)) or len(raw) > MAX_ROWS:
        raise ValueError("broker collection unavailable or exceeds bound")
    rows = sorted((normalize(r) for r in raw), key=lambda r: int(r["ticket"]))
    if len({r["ticket"] for r in rows}) != len(rows):
        raise ValueError("duplicate broker ticket")
    return rows


def _position(p):
    return {"ticket": _ticket(p.ticket), "symbol": _text(p.symbol),
            "type": _integer(p.type), "volume": _number(p.volume, minimum=0),
            "open": _number(p.price_open, minimum=0), "stop": _number(p.sl, minimum=0),
            "target": _number(p.tp, minimum=0)}


def _order(o):
    return {"ticket": _ticket(o.ticket), "symbol": _text(o.symbol),
            "type": _integer(o.type), "state": _integer(o.state),
            "volume": _number(o.volume_current, minimum=0),
            "open": _number(o.price_open, minimum=0), "stop": _number(o.sl, minimum=0),
            "target": _number(o.tp, minimum=0)}


def _deal(d):
    # Broker may report cash/fee entries without a symbol or position identifier.
    return {"ticket": _ticket(d.ticket), "order": str(_integer(d.order)),
            "position_id": str(_integer(d.position_id)), "symbol": _text(d.symbol, allow_empty=True),
            "entry": _integer(d.entry), "type": _integer(d.type), "time_msc": _integer(d.time_msc, minimum=1),
            "volume": _number(d.volume, minimum=0), "price": _number(d.price, minimum=0),
            "profit": _number(d.profit), "commission": _number(d.commission),
            "swap": _number(d.swap), "fee": _number(d.fee)}


def verify_demo_scope(api, config):
    """The exact already-paired terminal identity is authoritative."""
    if getattr(config, "account_label", None) != "demo":
        raise PermissionError("explicit demo pairing required")
    demo_mode = getattr(api, "ACCOUNT_TRADE_MODE_DEMO", None)
    if type(demo_mode) is not int:
        raise PermissionError("terminal demo constant unavailable")
    terminal, account = api.terminal_info(), api.account_info()
    if (terminal is None or getattr(terminal, "connected", None) is not True
            or account is None or str(account.login) != str(config.login)
            or str(account.server).casefold() != config.server_name.casefold()
            or type(getattr(account, "trade_mode", None)) is not int
            or account.trade_mode != demo_mode):
        raise PermissionError("demo account identity or mode changed")
    return account


def capture_demo_exposure(api, config, *, clock=lambda: datetime.now(timezone.utc)) -> dict:
    """Observe only an explicitly paired demo account; refuse ambiguous reads.

    Repeated inventory reads and identity checks reduce torn observations, but
    the terminal is not an atomic account snapshot. No order method is called.
    """
    def scope():
        return verify_demo_scope(api, config)

    def read(fn, normalize, *args):
        scope()
        try:
            return _rows(fn(*args), normalize)
        finally:
            scope()

    start = clock()
    _utc(start)
    before = scope()
    balance_before, currency_before = _number(before.balance), _text(before.currency)
    history_start = start - timedelta(hours=24)
    positions = read(api.positions_get, _position)
    orders = read(api.orders_get, _order)
    deals = read(api.history_deals_get, _deal, history_start, start)
    low_ms, high_ms = int(history_start.timestamp()*1000), int(start.timestamp()*1000)
    if any(not low_ms <= d["time_msc"] <= high_ms for d in deals):
        raise ValueError("broker deal outside requested observation window")
    # Stable position/order fields only; floating PnL is not part of comparison.
    if (positions != read(api.positions_get, _position) or orders != read(api.orders_get, _order)
            or deals != read(api.history_deals_get, _deal, history_start, start)):
        raise ValueError("broker exposure changed during observation")
    after = scope()
    end = clock()
    if not 0 <= (end - start).total_seconds() <= 10:
        raise ValueError("broker observation elapsed time invalid")
    if balance_before != _number(after.balance):
        raise ValueError("account balance changed during observation")
    if currency_before != after.currency:
        raise ValueError("account currency changed during observation")
    return {"schema": SCHEMA_VERSION, "source": "MT5_READ_ONLY", "account_mode": "demo",
            "account_id": stable_account_id("mt5", after.server, str(after.login)),
            "currency": _text(after.currency), "observed_at": _utc(end),
            "history_start": _utc(history_start), "history_end": _utc(start),
            "balance": _number(after.balance), "equity": _number(after.equity),
            "free_margin": _number(after.margin_free),
            "positions": positions, "orders": orders, "deals": deals,
            "atomic_snapshot": False, "risk_authorized": False}


class DemoLedger:
    """Account-scoped immutable audit events in the existing local SQLite DB.

    Lifecycle events are *fixture-only* until real order lifecycle authorization
    is commissioned. This ledger is deliberately incapable of dispatch.
    """
    def __init__(self, path):
        self.path = str(Path(path))
        with self._transaction() as db:
            db.executescript("""
                CREATE TABLE IF NOT EXISTS demo_exposure_receipts (
                    receipt_id TEXT PRIMARY KEY,
                    account_id TEXT NOT NULL,
                    observed_at TEXT NOT NULL,
                    body TEXT NOT NULL,
                    UNIQUE(account_id, observed_at)
                );
                CREATE TABLE IF NOT EXISTS demo_exposure_failures (
                    account_id TEXT NOT NULL,
                    observed_at TEXT NOT NULL,
                    reason TEXT NOT NULL,
                    PRIMARY KEY(account_id, observed_at)
                );
                CREATE TABLE IF NOT EXISTS demo_valuation_receipts (
                    receipt_id TEXT PRIMARY KEY,
                    account_id TEXT NOT NULL,
                    observed_at TEXT NOT NULL,
                    inventory_receipt_id TEXT,
                    body TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS demo_lifecycle_events (
                    event_id TEXT PRIMARY KEY,
                    account_id TEXT NOT NULL,
                    intent_id TEXT NOT NULL,
                    seq INTEGER NOT NULL,
                    state TEXT NOT NULL,
                    body TEXT NOT NULL,
                    UNIQUE(account_id,intent_id,seq)
                );
                CREATE INDEX IF NOT EXISTS demo_receipts_account_time
                    ON demo_exposure_receipts(account_id,observed_at);
            """)

    @contextmanager
    def _transaction(self):
        db = sqlite3.connect(self.path, timeout=10, isolation_level=None)
        try:
            db.row_factory = sqlite3.Row
            db.execute("BEGIN IMMEDIATE")
            yield db
            db.commit()
        except BaseException:
            db.rollback()
            raise
        finally:
            db.close()

    def record(self, receipt: dict) -> str:
        if (receipt.get("schema") != SCHEMA_VERSION or receipt.get("source") != "MT5_READ_ONLY"
                or receipt.get("account_mode") != "demo" or receipt.get("risk_authorized") is not False
                or receipt.get("atomic_snapshot") is not False):
            raise ValueError("unverified receipt type")
        account_id = _text(receipt["account_id"])
        stamp = _utc(datetime.fromisoformat(receipt["observed_at"]))
        if stamp != receipt["observed_at"]:
            raise ValueError("noncanonical observation time")
        for name in ("balance", "equity", "free_margin"):
            _number(receipt[name])
        for name in ("positions", "orders", "deals"):
            items = receipt[name]
            if not isinstance(items, list) or len(items) > MAX_ROWS:
                raise ValueError("invalid receipt inventory")
        digest = _digest(receipt)
        with self._transaction() as db:
            if db.execute("SELECT 1 FROM demo_exposure_receipts WHERE receipt_id=?", (digest,)).fetchone():
                return digest
            latest = db.execute("SELECT observed_at FROM demo_exposure_receipts WHERE account_id=? ORDER BY observed_at DESC LIMIT 1", (account_id,)).fetchone()
            if latest and stamp <= latest["observed_at"]:
                raise ValueError("out-of-order or conflicting broker observation")
            db.execute("INSERT INTO demo_exposure_receipts VALUES(?,?,?,?)", (digest, account_id, stamp, _json(receipt)))
        return digest

    def record_failure(self, account_id: str, *, now=None, reason="broker_inventory_unavailable_or_inconsistent") -> None:
        if reason not in {"broker_inventory_unavailable_or_inconsistent","session_changed"}:
            raise ValueError("invalid observation invalidation reason")
        stamp = _utc(now or datetime.now(timezone.utc))
        with self._transaction() as db:
            db.execute("INSERT OR IGNORE INTO demo_exposure_failures VALUES(?,?,?)",
                       (_text(account_id), stamp, reason))

    def status(self, account_id: str | None, *, now=None) -> dict:
        current = now or datetime.now(timezone.utc)
        _utc(current)
        with self._transaction() as db:
            row = db.execute("SELECT receipt_id, observed_at, body FROM demo_exposure_receipts WHERE account_id=? ORDER BY observed_at DESC LIMIT 1", (account_id,)).fetchone()
            failure = db.execute("SELECT observed_at, reason FROM demo_exposure_failures WHERE account_id=? ORDER BY observed_at DESC LIMIT 1", (account_id,)).fetchone()
        if failure and (row is None or failure["observed_at"] >= row["observed_at"]):
            return {"status":"not_observed_this_session" if failure["reason"]=="session_changed" else "observation_failed","fresh":False,"broker_risk_ledger_reconciled":False}
        if row is None:
            return {"status": "not_observed", "fresh": False, "broker_risk_ledger_reconciled": False}
        body = json.loads(row["body"])
        age = (current - datetime.fromisoformat(body["observed_at"])).total_seconds()
        fresh = 0 <= age <= MAX_AGE_SECONDS
        return {"status": "observed" if fresh else "stale", "fresh": fresh,
                "receipt_id": row["receipt_id"], "observed_at": body["observed_at"],
                "positions": len(body["positions"]), "orders": len(body["orders"]),
                "deals_24h": len(body["deals"]), "currency": body["currency"],
                "broker_risk_ledger_reconciled": False,
                "reason": "Broker inventory observed, not atomic; verified daily baseline, valuation, risk reservations and broker lifecycle still required."}

    def record_valuation(self, valuation: dict) -> dict:
        """Store a read-only valuation and link only an already observed fresh inventory."""
        if (valuation.get("mode") != "READ_ONLY_DEMO_VALUATION"
                or valuation.get("execution_authorized") is not False
                or valuation.get("broker_risk_authorized") is not False
                or valuation.get("costs_included") is not False):
            raise ValueError("valuation is not read-only broker evidence")
        account_id = _text(valuation["account_id"])
        if not account_id.startswith("acct-"):
            raise ValueError("invalid broker account scope")
        stamp = _utc(datetime.fromisoformat(valuation["observed_at"]))
        if stamp != valuation["observed_at"]:
            raise ValueError("noncanonical valuation time")
        with self._transaction() as db:
            inv = db.execute("SELECT receipt_id,observed_at FROM demo_exposure_receipts WHERE account_id=? AND observed_at<=? ORDER BY observed_at DESC LIMIT 1", (account_id,stamp)).fetchone()
            failure = db.execute("SELECT observed_at FROM demo_exposure_failures WHERE account_id=? AND observed_at<=? ORDER BY observed_at DESC LIMIT 1", (account_id,stamp)).fetchone()
            linked = None
            if inv and (failure is None or failure["observed_at"] < inv["observed_at"]):
                age=(datetime.fromisoformat(stamp)-datetime.fromisoformat(inv["observed_at"])).total_seconds()
                if 0<=age<=MAX_AGE_SECONDS:linked=inv["receipt_id"]
            result=dict(valuation,inventory_receipt_id=linked)
            if linked is None:result["blockers"]=[*valuation["blockers"],"fresh_inventory_receipt_missing"]
            digest=_digest(result)
            db.execute("INSERT OR IGNORE INTO demo_valuation_receipts VALUES(?,?,?,?,?)",(digest,account_id,stamp,linked,_json(result)))
        return dict(result,valuation_receipt_id=digest)

    def fixture_event(self, account_id: str, intent_id: str, event_id: str, state: str,
                      *, expected_seq: int, observed_at: datetime, evidence: dict) -> dict:
        """Test-only lifecycle append with immutable idempotence and CAS sequence.

        The fixture account namespace cannot collide with a real broker account.
        No function in this class can submit anything to a terminal.
        """
        if not account_id.startswith("fixture-"):
            raise PermissionError("lifecycle transition is fixture-only")
        for value in (account_id, intent_id, event_id):
            _text(value)
        if type(expected_seq) is not int or expected_seq < 0 or not isinstance(evidence, dict):
            raise ValueError("invalid event input")
        stamp = _utc(observed_at)
        if state == "prepared" and _number(evidence.get("requested_volume"), minimum=0) <= 0:
            raise ValueError("fixture requires positive requested volume")
        if state in DEAL_EVENTS:
            if not str(evidence.get("deal_ticket", "")).isdigit() or _number(evidence.get("volume"), minimum=0) <= 0:
                raise ValueError("fill/close requires deal evidence")
        body = {"schema": SCHEMA_VERSION, "mode": "FIXTURE_ONLY", "observed_at": stamp,
                "evidence": evidence, "state": state}
        serialized = _json(body)
        with self._transaction() as db:
            old = db.execute("SELECT * FROM demo_lifecycle_events WHERE event_id=?", (event_id,)).fetchone()
            if old:
                if (old["account_id"], old["intent_id"], old["seq"], old["body"]) != (account_id, intent_id, expected_seq + 1, serialized):
                    raise ValueError("conflicting idempotency key")
                return dict(old)
            latest = db.execute("SELECT * FROM demo_lifecycle_events WHERE account_id=? AND intent_id=? ORDER BY seq DESC LIMIT 1", (account_id, intent_id)).fetchone()
            actual_seq = latest["seq"] if latest else 0
            prior = latest["state"] if latest else None
            if actual_seq != expected_seq:
                raise ValueError("stale lifecycle revision")
            if (prior is None and state != "prepared") or (prior is not None and state not in TRANSITIONS.get(prior, set())):
                raise ValueError("illegal lifecycle transition")
            if latest and stamp < json.loads(latest["body"])["observed_at"]:
                raise ValueError("out-of-order lifecycle evidence")
            if state in DEAL_EVENTS:
                rows = db.execute("SELECT body FROM demo_lifecycle_events WHERE account_id=? AND intent_id=? ORDER BY seq", (account_id, intent_id)).fetchall()
                prior_events = [json.loads(row["body"]) for row in rows]
                amount = _number(evidence["volume"], minimum=0)
                from decimal import Decimal
                requested = Decimal(str(prior_events[0]["evidence"]["requested_volume"]))
                fills = sum((Decimal(str(e["evidence"]["volume"])) for e in prior_events if e["state"] in {"partially_filled", "filled"}), Decimal(0))
                closes = sum((Decimal(str(e["evidence"]["volume"])) for e in prior_events if e["state"] in {"partially_closed", "closed"}), Decimal(0))
                if any(str(e["evidence"].get("deal_ticket")) == str(evidence["deal_ticket"]) for e in prior_events):
                    raise ValueError("deal already recorded")
                if state in {"partially_filled", "filled"}:
                    total = fills + Decimal(str(amount))
                    if total > requested or (state == "filled" and total != requested) or (state == "partially_filled" and total >= requested):
                        raise ValueError("fill volume inconsistent")
                else:
                    total = closes + Decimal(str(amount))
                    if total > fills or (state == "closed" and total != fills) or (state == "partially_closed" and total >= fills):
                        raise ValueError("close volume inconsistent")
            if prior == "submission_unknown" and not evidence.get("reconciled_receipt"):
                raise ValueError("unknown submission requires reconciliation evidence")
            db.execute("INSERT INTO demo_lifecycle_events VALUES(?,?,?,?,?,?)", (event_id, account_id, intent_id, actual_seq + 1, state, serialized))
            return {"event_id": event_id, "account_id": account_id, "intent_id": intent_id,
                    "seq": actual_seq + 1, "state": state, "body": serialized}

    def fixture_state(self, account_id: str, intent_id: str) -> dict | None:
        with self._transaction() as db:
            row = db.execute("SELECT * FROM demo_lifecycle_events WHERE account_id=? AND intent_id=? ORDER BY seq DESC LIMIT 1", (account_id, intent_id)).fetchone()
        return dict(row) if row else None
