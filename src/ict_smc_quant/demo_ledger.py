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


def _fixture_deal_ticket(value) -> str:
    """Compare numeric ticket identities without rounding large JSON integers."""
    if type(value) is int:
        return _ticket(value)
    if type(value) is str and value.isascii() and value.isdigit():
        ticket = value.lstrip("0")
        if ticket:
            return ticket
    raise ValueError("invalid fixture deal ticket")


def _fixture_deal_tickets(db, account_id):
    """Validate one account's immutable history under the current writer lock."""
    tickets = set()
    rows = db.execute("SELECT state,body FROM demo_lifecycle_events WHERE account_id=?", (account_id,))
    for row in rows:
        if row["state"] in DEAL_EVENTS:
            ticket = _fixture_deal_ticket(json.loads(row["body"])["evidence"].get("deal_ticket"))
            if ticket in tickets:
                raise ValueError("duplicate deal ticket in fixture history")
            tickets.add(ticket)
    return tickets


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
                CREATE TABLE IF NOT EXISTS demo_account_risk_receipts (
                    receipt_id TEXT PRIMARY KEY,
                    account_id TEXT NOT NULL,
                    observed_at TEXT NOT NULL,
                    policy_day TEXT NOT NULL,
                    inventory_receipt_id TEXT NOT NULL,
                    body TEXT NOT NULL,
                    UNIQUE(account_id, observed_at)
                );
                CREATE INDEX IF NOT EXISTS demo_risk_account_day
                    ON demo_account_risk_receipts(account_id,policy_day,observed_at);
                CREATE TABLE IF NOT EXISTS demo_account_risk_integrity (
                    receipt_id TEXT PRIMARY KEY,
                    stored_body_digest TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS demo_risk_eligibility_receipts (
                    receipt_id TEXT PRIMARY KEY,
                    account_id TEXT NOT NULL,
                    observed_at TEXT NOT NULL,
                    account_risk_receipt_id TEXT NOT NULL,
                    valuation_receipt_id TEXT NOT NULL,
                    body TEXT NOT NULL
                );
                CREATE INDEX IF NOT EXISTS eligibility_account_time ON demo_risk_eligibility_receipts(account_id,observed_at);
                CREATE TABLE IF NOT EXISTS demo_order_check_receipts (
                    receipt_id TEXT PRIMARY KEY,
                    account_id TEXT NOT NULL,
                    observed_at TEXT NOT NULL,
                    eligibility_receipt_id TEXT NOT NULL,
                    valuation_receipt_id TEXT NOT NULL,
                    body TEXT NOT NULL
                );
                CREATE INDEX IF NOT EXISTS demo_order_check_account_time
                    ON demo_order_check_receipts(account_id,observed_at);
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
    def _transaction(self, *, read_only=False):
        db = sqlite3.connect(self.path, timeout=10, isolation_level=None)
        try:
            db.row_factory = sqlite3.Row
            if read_only:
                # Status projection must observe a consistent committed snapshot,
                # not contend for the writer lock held by broker diagnostics.
                db.execute("PRAGMA query_only=ON")
                db.execute("BEGIN")
            else:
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
        with self._transaction(read_only=True) as db:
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

    def record_account_risk(self, risk: dict) -> dict:
        """Bind scoped account-level evidence to the exact immutable inventory.

        Daily opening/peak are observed lower-confidence diagnostics, never
        authoritative baseline or broker risk authorization.
        """
        if (risk.get("mode")!="READ_ONLY_DEMO_ACCOUNT_RISK" or risk.get("schema")!=1
                or risk.get("execution_authorized") is not False
                or risk.get("broker_risk_ledger_reconciled") is not False
                or risk.get("gross_values_include_costs") is not False):
            raise ValueError("not read-only account risk evidence")
        account=_text(risk["account_id"]);stamp=_utc(datetime.fromisoformat(risk["observed_at"]))
        if not account.startswith("acct-") or stamp!=risk["observed_at"]:
            raise ValueError("invalid broker risk account or clock")
        # Recompute policy day rather than accepting untrusted metadata.
        from .broker_account_risk import policy_day
        day,day_start=policy_day(datetime.fromisoformat(stamp))
        if day!=risk["policy_day"] or _utc(day_start)!=risk["policy_day_start_utc"]:
            raise ValueError("policy-day metadata inconsistent")
        eq=_number(risk["equity"]);currency=_text(risk["currency"])
        with self._transaction() as db:
            row=db.execute("SELECT * FROM demo_exposure_receipts WHERE receipt_id=?", (risk["inventory_receipt_id"],)).fetchone()
            latest=db.execute("SELECT receipt_id FROM demo_exposure_receipts WHERE account_id=? ORDER BY observed_at DESC LIMIT 1",(account,)).fetchone()
            failure=db.execute("SELECT observed_at FROM demo_exposure_failures WHERE account_id=? ORDER BY observed_at DESC LIMIT 1",(account,)).fetchone()
            if (not row or row["account_id"]!=account or latest is None
                or latest["receipt_id"]!=row["receipt_id"] or (failure and failure["observed_at"]>=row["observed_at"])
                or not 0<=(datetime.fromisoformat(stamp)-datetime.fromisoformat(row["observed_at"])).total_seconds()<=10):
                raise ValueError("fresh exact inventory receipt missing or invalidated")
            inventory=json.loads(row["body"])
            if _digest(inventory)!=row["receipt_id"]:
                raise ValueError("linked inventory receipt digest mismatch")
            if (inventory["currency"] != currency or inventory["balance"]!=risk["balance"]
                or len(inventory["positions"])!=risk["position_count"] or len(inventory["orders"])!=risk["order_count"]):
                raise ValueError("risk values contradict linked inventory")
            # Idempotence uses the unaugmented immutable observation digest.
            source_id=_digest(risk)
            old=db.execute("SELECT body FROM demo_account_risk_receipts WHERE receipt_id=?",(source_id,)).fetchone()
            if old:return dict(json.loads(old["body"]),risk_receipt_id=source_id)
            recent=db.execute("SELECT observed_at,body FROM demo_account_risk_receipts WHERE account_id=? ORDER BY observed_at DESC LIMIT 1",(account,)).fetchone()
            if recent and stamp<=recent["observed_at"]:
                raise ValueError("out-of-order broker risk observation")
            rows=db.execute("""SELECT r.body, i.stored_body_digest FROM demo_account_risk_receipts r
                LEFT JOIN demo_account_risk_integrity i USING(receipt_id)
                WHERE r.account_id=? AND r.policy_day=? ORDER BY r.observed_at LIMIT 5001""",(account,day)).fetchall()
            history=[json.loads(r["body"]) for r in rows]
            tracked=history+[risk]
            compatible=(len(rows)<=5000 and all(r["currency"]==currency for r in tracked)
                        and all(row["stored_body_digest"]==_digest(v) for row,v in zip(rows,history)))
            cashflow=any(r["day_deal_classification"]["nontrade_deals"] or r["day_deal_classification"]["unknown_deals"] for r in tracked)
            valid_history=compatible and not cashflow and all(_number(r["equity"])>0 for r in tracked)
            openings=[r for r in tracked if r.get("opening_observation_candidate") is True]
            anchor=openings[0] if openings and valid_history else None
            # Ensure first eligible opening is really a flat boundary observation,
            # not a caller's claim about a later non-flat account.
            if anchor and (not 0<=(datetime.fromisoformat(anchor["observed_at"])-day_start).total_seconds()<=5
                or anchor["position_count"] or anchor["order_count"] or anchor["equity"]!=anchor["balance"]
                or anchor["margin_used"]!=0 or anchor["free_margin"]!=anchor["equity"]
                or any(anchor["day_deal_classification"][k] for k in ("trade_deals","nontrade_deals","unknown_deals"))):
                anchor=None
            opening=anchor["equity"] if anchor else None
            peak=max(r["equity"] for r in tracked) if valid_history else None
            loss=max(0.,1-eq/opening) if opening and opening>0 else None
            drawdown=max(0.,1-eq/peak) if peak and peak>0 else None
            blockers=list(risk["blockers"])
            if opening is None:blockers.append("policy_day_opening_observation_missing_or_invalidated")
            if not compatible:blockers.append("prior_account_risk_receipt_integrity_unverified")
            if cashflow:blockers.append("cashflow_invalidates_observed_baseline")
            if loss is not None and loss>=.015:blockers.append("observed_daily_loss_exceeds_paper_ceiling")
            if drawdown is not None and drawdown>=.05:blockers.append("observed_drawdown_exceeds_paper_ceiling")
            result=dict(risk,opening_equity_observed=opening,opening_observed_at=anchor["observed_at"] if anchor else None,
                        observed_policy_day_peak_equity=peak,observed_daily_loss_fraction=loss,
                        observed_drawdown_lower_bound_fraction=drawdown,
                        official_baseline_verified=False,blockers=list(dict.fromkeys(blockers)))
            db.execute("INSERT INTO demo_account_risk_receipts VALUES(?,?,?,?,?,?)",(source_id,account,stamp,day,row["receipt_id"],_json(result)))
            db.execute("INSERT INTO demo_account_risk_integrity VALUES(?,?)",(source_id,_digest(result)))
        return dict(result,risk_receipt_id=source_id)

    def account_risk_status(self, account_id: str | None, *, now=None) -> dict:
        current=now or datetime.now(timezone.utc);_utc(current)
        from .broker_account_risk import MAX_RISK_AGE
        with self._transaction(read_only=True) as db:
            row=db.execute("""SELECT r.*, i.stored_body_digest FROM demo_account_risk_receipts r LEFT JOIN demo_account_risk_integrity i USING(receipt_id) WHERE r.account_id=? ORDER BY r.observed_at DESC LIMIT 1""",(account_id,)).fetchone()
            latest=db.execute("SELECT receipt_id,observed_at FROM demo_exposure_receipts WHERE account_id=? ORDER BY observed_at DESC LIMIT 1",(account_id,)).fetchone()
            failure=db.execute("SELECT observed_at FROM demo_exposure_failures WHERE account_id=? ORDER BY observed_at DESC LIMIT 1",(account_id,)).fetchone()
        if row is None:return {"status":"not_observed","fresh":False,"execution_authorized":False}
        value=json.loads(row["body"])
        if row["stored_body_digest"]!=_digest(value):
            return {"status":"integrity_unverified","fresh":False,"execution_authorized":False}
        age=(current-datetime.fromisoformat(row["observed_at"])).total_seconds()
        fresh=(0<=age<=MAX_RISK_AGE and latest is not None and latest["receipt_id"]==row["inventory_receipt_id"]
               and (failure is None or failure["observed_at"]<latest["observed_at"]))
        return dict(value,risk_receipt_id=row["receipt_id"],fresh=fresh,status="observed" if fresh else "stale")

    def record_order_check(self, receipt: dict) -> dict:
        """Append an explicitly non-authorizing check observation, bound to exact receipts."""
        if (receipt.get("schema")!=1 or receipt.get("mode")!="READ_ONLY_DEMO_ORDER_CHECK"
            or any(receipt.get(k) is not False for k in ("broker_risk_authorized","execution_authorized","order_submitted","fill_verified"))
            or receipt.get("check_status") not in ("check_unknown","check_invalidated","check_echo_mismatch","check_rejected","check_passed")
            or receipt.get("broker_check_passed") is not (receipt.get("check_status")=="check_passed")):
            raise ValueError("invalid check-only receipt")
        account=_text(receipt["account_id"]);stamp=_utc(datetime.fromisoformat(receipt["observed_at"]))
        if not account.startswith("acct-") or stamp!=receipt["observed_at"]:raise ValueError("invalid check scope")
        d=receipt["eligibility_receipt_id"];v=receipt["valuation_receipt_id"]
        with self._transaction() as db:
            a=db.execute("SELECT * FROM demo_risk_eligibility_receipts WHERE receipt_id=? AND account_id=?",(d,account)).fetchone()
            b=db.execute("SELECT * FROM demo_valuation_receipts WHERE receipt_id=? AND account_id=?",(v,account)).fetchone()
            if (not a or not b or a["valuation_receipt_id"]!=v or
                b["inventory_receipt_id"]!=receipt["inventory_receipt_id"] or
                _digest(json.loads(a["body"]))!=d or _digest(json.loads(b["body"]))!=v):
                raise ValueError("bound check receipt evidence missing or modified")
            candidate=json.loads(b["body"]); req=receipt.get("request")
            if (not isinstance(req,dict) or req.get("symbol")!=candidate.get("symbol") or req.get("volume")!=candidate.get("volume")
                or req.get("sl")!=candidate.get("stop") or req.get("tp")!=candidate.get("target")
                or type(req.get("action")) is not int or req["action"]!=1
                or type(req.get("type")) is not int or req["type"]!=(0 if candidate.get("side")=="buy" else 1)
                or receipt.get("quote_time_ms")!=candidate.get("quote_time_ms")
                or (receipt["broker_check_passed"] and (type(receipt.get("check_retcode")) is not int or receipt["check_retcode"]!=0
                    or receipt.get("request_echo_matches") is not True or receipt.get("observations_stable") is not True))):
                raise ValueError("check receipt contradicts linked candidate or broker evidence")
            if not 0<=(datetime.fromisoformat(stamp)-datetime.fromisoformat(a["observed_at"])).total_seconds()<=30:
                raise ValueError("check receipt outside diagnostic window")
            identity=_digest(receipt)
            db.execute("INSERT OR IGNORE INTO demo_order_check_receipts VALUES(?,?,?,?,?,?)",
                       (identity,account,stamp,d,v,_json(receipt)))
        return dict(receipt,order_check_receipt_id=identity)

    def order_check_status(self, account_id: str | None, *, now=None) -> dict:
        """Historical receipt only. Do not infer current tradeability from it."""
        current=now or datetime.now(timezone.utc);_utc(current)
        with self._transaction(read_only=True) as db:
            row=db.execute("SELECT * FROM demo_order_check_receipts WHERE account_id=? ORDER BY observed_at DESC LIMIT 1",(account_id,)).fetchone()
            failure=db.execute("SELECT observed_at FROM demo_exposure_failures WHERE account_id=? ORDER BY observed_at DESC LIMIT 1",(account_id,)).fetchone()
            latest=db.execute("SELECT receipt_id FROM demo_exposure_receipts WHERE account_id=? ORDER BY observed_at DESC LIMIT 1",(account_id,)).fetchone()
            if row is not None:
                val=db.execute("SELECT body FROM demo_valuation_receipts WHERE receipt_id=? AND account_id=?",(row["valuation_receipt_id"],account_id)).fetchone()
                dec=db.execute("SELECT body FROM demo_risk_eligibility_receipts WHERE receipt_id=? AND account_id=?",(row["eligibility_receipt_id"],account_id)).fetchone()
            else:val=dec=None
        if row is None:return {"status":"not_observed","fresh":False,"execution_authorized":False}
        body=json.loads(row["body"])
        if (_digest(body)!=row["receipt_id"] or not val or not dec
            or _digest(json.loads(val["body"]))!=row["valuation_receipt_id"]
            or _digest(json.loads(dec["body"]))!=row["eligibility_receipt_id"]):
            return {"status":"receipt_integrity_failed","fresh":False,"execution_authorized":False}
        age=(current-datetime.fromisoformat(row["observed_at"])).total_seconds()
        fresh=0<=age<=5 and latest is not None and latest["receipt_id"]==body["inventory_receipt_id"] and (not failure or failure["observed_at"]<row["observed_at"])
        return {"status":body["check_status"],"fresh":fresh,"last_observed_at":row["observed_at"],
                "check_retcode":body["check_retcode"],"order_check_receipt_id":row["receipt_id"],
                "execution_authorized":False,"order_submitted":False,"fill_verified":False}

    def evaluate_candidate_risk(self, account_id: str, account_risk_receipt_id: str,
                                valuation_receipt_id: str, *, observed_inventory: dict,
                                current_quote: tuple, current_inventory_quotes: dict, current_inventory_contracts: dict,
                                current_candidate_contract: dict, now: datetime) -> dict:
        """Persist a denied/diagnostic decision against immutable same-account inputs.

        The terminal is read-only. Even internally consistent gross evidence cannot
        authorize a reservation because authoritative history and costs are absent.
        """
        from .broker_account_risk import MAX_RISK_AGE, policy_day, _day_deals
        from .broker_eligibility import risk_projection
        _utc(now);stamp=_utc(now)
        if not isinstance(account_id,str) or not account_id.startswith("acct-"):
            raise PermissionError("broker account scope required")
        for key in (account_risk_receipt_id,valuation_receipt_id):
            if not isinstance(key,str) or len(key)!=64 or any(c not in "0123456789abcdef" for c in key):
                raise ValueError("invalid evidence receipt ID")
        reasons=[];projection=None
        with self._transaction() as db:
            risk=db.execute("""SELECT r.*,i.stored_body_digest FROM demo_account_risk_receipts r
                LEFT JOIN demo_account_risk_integrity i USING(receipt_id) WHERE r.receipt_id=? AND r.account_id=?""",
                (account_risk_receipt_id,account_id)).fetchone()
            val=db.execute("SELECT * FROM demo_valuation_receipts WHERE receipt_id=? AND account_id=?",
                           (valuation_receipt_id,account_id)).fetchone()
            latest=db.execute("SELECT * FROM demo_exposure_receipts WHERE account_id=? ORDER BY observed_at DESC LIMIT 1",(account_id,)).fetchone()
            latest_risk=db.execute("SELECT receipt_id FROM demo_account_risk_receipts WHERE account_id=? ORDER BY observed_at DESC LIMIT 1",(account_id,)).fetchone()
            failure=db.execute("SELECT observed_at FROM demo_exposure_failures WHERE account_id=? ORDER BY observed_at DESC LIMIT 1",(account_id,)).fetchone()
            if not risk or not val or not latest:reasons.append("scoped_evidence_missing")
            if not reasons:
                body=json.loads(risk["body"]);candidate=json.loads(val["body"]);inventory=json.loads(latest["body"])
                if (_digest(body)!=risk["stored_body_digest"] or _digest(candidate)!=valuation_receipt_id
                    or _digest(inventory)!=latest["receipt_id"]):
                    reasons.append("receipt_integrity_unverified")
                if latest_risk is None or latest_risk["receipt_id"]!=account_risk_receipt_id:
                    reasons.append("newer_account_risk_receipt_exists")
                if risk["inventory_receipt_id"]!=latest["receipt_id"] or val["inventory_receipt_id"]!=latest["receipt_id"]:
                    reasons.append("same_inventory_receipt_required")
                if failure and failure["observed_at"]>=latest["observed_at"]:
                    reasons.append("inventory_invalidated")
                if any(not 0<=(now-datetime.fromisoformat(r["observed_at"])).total_seconds()<=MAX_RISK_AGE for r in (risk,val)):
                    reasons.append("risk_or_valuation_receipt_stale")
                if body.get("currency")!=candidate.get("currency") or candidate.get("currency")!=inventory.get("currency"):
                    reasons.append("account_currency_mismatch")
                day,start=policy_day(now)
                if body.get("policy_day")!=day:reasons.append("policy_day_changed")
                if (observed_inventory.get("account_mode")!="demo" or observed_inventory.get("source")!="MT5_READ_ONLY"
                    or any(observed_inventory.get(k)!=inventory.get(k) for k in ("account_id","currency","balance","positions","orders"))
                    or not 0<=(now-datetime.fromisoformat(observed_inventory["observed_at"])).total_seconds()<=MAX_RISK_AGE
                    or _day_deals(observed_inventory,start)!=_day_deals(inventory,start)):
                    reasons.append("current_broker_inventory_not_confirmed")
                if (not isinstance(body.get("quote_receipts"),dict) or body["quote_receipts"]!=current_inventory_quotes
                    or any(type(q[0]) is not int or not 0<=(now-datetime.fromtimestamp(q[0]/1000,timezone.utc)).total_seconds()<=MAX_RISK_AGE for q in current_inventory_quotes.values())):
                    reasons.append("account_risk_quotes_changed_or_unverified")
                if (not isinstance(body.get("contract_receipts"),dict) or body["contract_receipts"]!=current_inventory_contracts
                    or not isinstance(candidate.get("contract_receipt"),dict) or candidate["contract_receipt"]!=current_candidate_contract):
                    reasons.append("broker_contract_evidence_changed_or_unverified")
                if (tuple(current_quote)!=(candidate.get("quote_time_ms"),candidate.get("bid"),candidate.get("ask")) or
                    type(candidate.get("quote_time_ms")) is not int or
                    not 0<=(now-datetime.fromtimestamp(candidate["quote_time_ms"]/1000,timezone.utc)).total_seconds()<=MAX_RISK_AGE):
                    reasons.append("candidate_quote_changed_or_stale")
                if not reasons:
                    # Use the least favorable current equity/margin, never silently
                    # substitute unknown data with zero.
                    candidate=dict(candidate,equity_observed=min(candidate["equity_observed"],observed_inventory["equity"]),
                                   free_margin=min(candidate["free_margin"],observed_inventory["free_margin"]))
                    projection,projected_reasons=risk_projection(body,candidate)
                    reasons.extend(projected_reasons)
            reasons.append("execution_disabled")
            result={"schema":1,"mode":"READ_ONLY_RISK_ELIGIBILITY","account_id":account_id,
                    "observed_at":stamp,"account_risk_receipt_id":account_risk_receipt_id,
                    "valuation_receipt_id":valuation_receipt_id,"projection":projection,
                    "status":"blocked","blockers":list(dict.fromkeys(reasons)),
                    "persistent_risk_reservation_created":False,"execution_authorized":False}
            digest=_digest(result)
            db.execute("INSERT OR IGNORE INTO demo_risk_eligibility_receipts VALUES(?,?,?,?,?,?)",
                       (digest,account_id,stamp,account_risk_receipt_id,valuation_receipt_id,_json(result)))
        return dict(result,eligibility_receipt_id=digest)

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
        if state in DEAL_EVENTS and _number(evidence.get("volume"), minimum=0) <= 0:
            raise ValueError("fill/close requires deal evidence")
        body = {"schema": SCHEMA_VERSION, "mode": "FIXTURE_ONLY", "observed_at": stamp,
                "evidence": evidence, "state": state}
        serialized = _json(body)
        with self._transaction() as db:
            old = db.execute("SELECT * FROM demo_lifecycle_events WHERE event_id=?", (event_id,)).fetchone()
            if state in DEAL_EVENTS:
                # A different intent or lifecycle phase cannot claim this deal.
                # Keep the original body for the exact event retry check below.
                ticket = _fixture_deal_ticket(json.loads(serialized)["evidence"].get("deal_ticket"))
                tickets = _fixture_deal_tickets(db, account_id)
                if not old and ticket in tickets:
                    raise ValueError("deal already recorded")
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
