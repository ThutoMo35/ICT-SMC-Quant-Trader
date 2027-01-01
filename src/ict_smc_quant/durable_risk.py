"""Persistent fixture risk reservations using the existing hard governor.

This journal exercises atomic reservation, reconciliation, replay and settlement
without creating a second risk evaluator or any brokerage dispatch capability.
Only fixture account identities are accepted for state-changing operations.
"""
from __future__ import annotations

from dataclasses import asdict, replace
from datetime import datetime, timedelta, timezone
from itertools import takewhile
import json
from math import isfinite
from typing import Any

from .demo_ledger import DemoLedger, _fixture_deal_tickets, _json, _text, _utc, _number
from .reservations import ReservationBook
from .risk_boundary import Limits, Proposal, Snapshot

# Existing paper policy ceilings; a fixture cannot loosen them.
MAX_LIMITS = Limits(.005, .015, .05, 1., 30.)
_ENTRY_DEALS = {"partially_filled", "filled"}

# The first complete observation that can support each applied risk event.
_PROOF_ACTION = {
    "prepared": "reserve", "filled": "fill", "closed": "settle",
    "check_rejected": "release", "broker_rejected": "release", "cancelled": "release",
}

# Which lifecycle receipts can coexist with each projected risk phase when
# adding new exposure. A close without a settlement can hide a realized loss.
_RECONCILED_FOR_RESERVE = {
    None: {"prepared", "check_rejected", "broker_rejected", "cancelled"},
    "reserved": {"prepared", "checking", "check_passed", "broker_accepted"},
    "filled": {"filled"},
    "released": {"check_rejected", "broker_rejected", "cancelled"},
    "settled": {"closed"},
}


def _observed(row):
    stamp = json.loads(row["body"])["observed_at"]
    at = datetime.fromisoformat(stamp)
    if _utc(at) != stamp:
        raise ValueError("invalid lifecycle evidence time")
    return at


def _outcome_at(row, now):
    # An exact retry can read its own result, but never before it was recorded.
    if now < datetime.fromisoformat(row["observed_at"]):
        raise ValueError("risk event clock regressed")
    return json.loads(row["outcome"])


def _one_fixture(account: str) -> str:
    if not isinstance(account, str) or not account.startswith("fixture-") or len(account) <= 8:
        raise PermissionError("durable risk mutations are fixture-only")
    return _text(account)


def _snapshot_dict(s: Snapshot) -> dict:
    v = asdict(s); v["observed_at"] = _utc(s.observed_at); return v


def _snapshot(raw: dict) -> Snapshot:
    return Snapshot(**{**raw, "observed_at": datetime.fromisoformat(raw["observed_at"])})


def _limits(lim: Limits):
    if type(lim) is not Limits:
        raise ValueError("invalid limits")
    for key, cap in vars(MAX_LIMITS).items():
        v = getattr(lim, key)
        if type(v) not in (int, float) or not isfinite(v) or not 0 < v <= cap:
            raise ValueError("fixture limits exceed hard policy")
    return asdict(lim)


class DurableFixtureRiskBook(DemoLedger):
    """Append-only events plus deterministic projection of ReservationBook.

    An exclusive SQLite writer lock covers replay, governor decision and append.
    Accepted holds remain held after worker/host restart, unknown submissions,
    and partial fills. No fixture event is treated as actual broker evidence.
    """
    def __init__(self, path):
        super().__init__(path)
        with self._transaction() as db:
            db.execute("""CREATE TABLE IF NOT EXISTS fixture_risk_events(
                account_id TEXT NOT NULL, seq INTEGER NOT NULL, event_id TEXT NOT NULL,
                action TEXT NOT NULL, observed_at TEXT NOT NULL, request TEXT NOT NULL,
                outcome TEXT NOT NULL, PRIMARY KEY(account_id,seq), UNIQUE(account_id,event_id))""")

    @classmethod
    def _events(cls, db, account):
        # Older fixture journals could assign one deal to several intents.
        # Never project that balance or return a cached settlement from it.
        _fixture_deal_tickets(db, account)
        rows = db.execute("SELECT * FROM fixture_risk_events WHERE account_id=? ORDER BY seq", (account,)).fetchall()
        # Older journals could have freed a hold using a future cancellation
        # or close. Check the time of each supporting transition before
        # replaying the journal or returning an idempotent result.
        required, budgets, entry_costs = {}, {}, {}
        for row in rows:
            if row["action"] in _PROOF_ACTION.values() and json.loads(row["outcome"])["status"] == "applied":
                params = json.loads(row["request"])["params"]
                intent = params["intent"]
                required[intent, row["action"]] = datetime.fromisoformat(row["observed_at"]), params
                if row["action"] == "reserve":
                    budgets[intent] = params["proposal"]["cost_and_gap_reserve"]
        if required:
            deals = {}
            for event in db.execute("""SELECT intent_id,state,body FROM demo_lifecycle_events
                                       WHERE account_id=? ORDER BY intent_id,seq""", (account,)):
                intent = event["intent_id"]
                key = (intent, _PROOF_ACTION.get(event["state"]))
                if (intent, "fill") in required and event["state"] in _ENTRY_DEALS:
                    deals.setdefault(intent, []).append(event)
                if key not in required:
                    continue
                deadline, params = required[key]
                if _observed(event) > deadline:
                    continue
                if event["state"] == "filled":
                    _, cost = cls._deal_price(deals.pop(intent), _ENTRY_DEALS)
                    # Older price-only fills can replay the observed cost only
                    # when their original buffer covered it. Never rewrite history.
                    if "entry_cost" in params:
                        if _number(params["entry_cost"], minimum=0) != cost:
                            raise ValueError("risk journal entry cost mismatch")
                    elif intent not in budgets or cost > budgets[intent]:
                        raise ValueError("legacy fill understated entry cost")
                    entry_costs[intent] = cost
                del required[key]
                if not required:
                    break
            if required:
                raise ValueError("risk journal lacks timely lifecycle evidence")
        return rows, entry_costs

    @staticmethod
    def _find_lifecycle(db, account, intent):
        return db.execute("SELECT * FROM demo_lifecycle_events WHERE account_id=? AND intent_id=? ORDER BY seq", (account,intent)).fetchall()

    @staticmethod
    def _latest_lifecycles(db, account):
        return db.execute("""SELECT d.* FROM demo_lifecycle_events d WHERE d.account_id=?
            AND d.seq=(SELECT MAX(e.seq) FROM demo_lifecycle_events e
                       WHERE e.account_id=d.account_id AND e.intent_id=d.intent_id)""",
                          (account,))

    @staticmethod
    def _append(db, account, rows, event_id, action, now, request, outcome):
        db.execute("INSERT INTO fixture_risk_events VALUES(?,?,?,?,?,?,?)",
                   (account, len(rows)+1, event_id, action, _utc(now), _json(request), _json(outcome)))

    @staticmethod
    def _prior(rows, event_id, action, request, now):
        for row in rows:
            if row["event_id"] == event_id:
                if row["action"] != action or row["request"] != _json(request):
                    raise ValueError("conflicting risk idempotency key")
                return _outcome_at(row, now)
        return None

    @staticmethod
    def _apply(book, action, params, now):
        if action == "reserve":
            return list(book.reserve(params["intent"], Proposal(**params["proposal"]), now,
                                     series=tuple(params["series"])))
        if action == "refresh":
            # The fixture observation must match all projected cash/exposure state.
            observed = _snapshot(params["snapshot"])
            book._account_source = lambda: observed
            book.reconcile(now)
            return []
        if action == "rollover":
            return book.rollover_day(_snapshot(params["snapshot"]),now)
        if action == "fill":
            return list(book.fill(params["intent"], now, params["price"], entry_cost=params["entry_cost"]))
        if action == "release":
            # No broker side effect. Terminal fixture evidence has already been validated.
            book._advance(now)
            book.transition(params["intent"], "cancelled")
            return []
        if action == "settle":
            return book.settle(params["intent"], now, params["price"], params["cost"])
        if action == "halt":
            book._advance(now)
            book.halt()
            return []
        raise ValueError("unknown persisted risk event")

    def _replay(self, rows, entry_costs):
        if not rows:
            raise ValueError("fixture baseline not established")
        first = rows[0]
        seed = json.loads(first["request"])
        if first["action"] != "seed" or first["seq"] != 1 or seed.get("mode") != "FIXTURE_ONLY":
            raise ValueError("invalid risk baseline")
        book = ReservationBook(_snapshot(seed["snapshot"]), Limits(**seed["limits"]))
        day = book.snapshot.observed_at.date()
        intents = {}
        for seq, row in enumerate(rows[1:], 2):
            if row["seq"] != seq:
                raise ValueError("non-contiguous persisted risk journal")
            req, result = json.loads(row["request"]), json.loads(row["outcome"])
            if result["status"] == "denied":
                if result.get("halted"):
                    book._advance(datetime.fromisoformat(row["observed_at"]));book.halt()
                continue
            action, params, now = row["action"], req["params"], datetime.fromisoformat(row["observed_at"])
            if action == "fill":
                params = dict(params, entry_cost=entry_costs[params["intent"]])
            actual = self._apply(book, action, params, now)
            if actual != result["result"]:
                raise ValueError("risk journal replay mismatch")
            if action == "rollover":
                day=now.date()
            elif action == "reserve":
                intents[params["intent"]] = "reserved"
            elif action == "fill":
                intents[params["intent"]] = "filled"
            elif action in ("release","settle"):
                intents[params["intent"]] = "released" if action == "release" else "settled"
        return book, day, intents

    def seed(self, snapshot: Snapshot, limits: Limits, *, event_id="baseline"):
        """Only a fresh flat *fixture* can establish a baseline. Never reset it."""
        if type(snapshot) is not Snapshot:
            raise ValueError("invalid snapshot")
        account = _one_fixture(snapshot.account)
        stamp = snapshot.observed_at
        _utc(stamp)
        _text(event_id)
        eq = _number(snapshot.equity, minimum=0)
        if (eq <= 0 or snapshot.daily_start_equity != eq or snapshot.peak_equity != eq
                or snapshot.reserved_loss != 0 or snapshot.gross_notional != 0
                or snapshot.free_margin != eq or snapshot.healthy is not True or snapshot.kill_switch is not False):
            raise ValueError("unknown fixture history or non-flat baseline")
        # Strict type checks also reject booleans, NaN and malformed numbers.
        for v in (snapshot.daily_start_equity,snapshot.peak_equity,snapshot.reserved_loss,snapshot.gross_notional,snapshot.free_margin):
            _number(v, minimum=0)
        req = {"mode":"FIXTURE_ONLY","snapshot":_snapshot_dict(snapshot),"limits":_limits(limits)}
        out = {"status":"seeded","fixture_only":True,"broker_execution_authorized":False}
        with self._transaction() as db:
            rows, _ = self._events(db,account)
            prior = self._prior(rows,event_id,"seed",req,stamp)
            if prior is not None:
                return prior
            if rows:
                raise ValueError("fixture baseline already exists; cannot reset risk history")
            self._append(db,account,rows,event_id,"seed",stamp,req,out)
        return out

    def _run(self, account, event_id, action, now, params, decision=None):
        account = _one_fixture(account)
        _text(event_id)
        _utc(now)
        req = {"mode":"FIXTURE_ONLY","params":params}
        with self._transaction() as db:
            rows, entry_costs = self._events(db,account)
            prior = self._prior(rows,event_id,action,req,now)
            if prior is not None:
                return prior
            book, day, intents = self._replay(rows, entry_costs)
            if now < datetime.fromisoformat(rows[-1]["observed_at"]):
                raise ValueError("risk event clock regressed")
            reason = None
            if action in ("reserve","fill","refresh") and now.date()!=day:
                reason = "day_baseline_unverified"
            if reason is None and decision:
                reason = decision(db,book,intents)
            if reason:
                out = {"status":"denied","reasons":[reason],"fixture_only":True,"broker_execution_authorized":False}
            else:
                try:
                    result = self._apply(book,action,params,now)
                except (ValueError, RuntimeError):
                    if action == "rollover":
                        out={"status":"denied","reasons":["day_boundary_unverified"],
                             "fixture_only":True,"broker_execution_authorized":False}
                        self._append(db,account,rows,event_id,action,now,req,out)
                        return out
                    if action != "refresh":
                        raise
                    out = {"status":"denied","reasons":["fixture_reconciliation_failed"],"halted":True,"fixture_only":True,"broker_execution_authorized":False}
                    self._append(db,account,rows,event_id,action,now,req,out)
                    return out
                if action in ("reserve","fill") and result:
                    out = {"status":"denied","reasons":result,"fixture_only":True,"broker_execution_authorized":False}
                    # A failed fill cannot free the prior risk hold on replay.
                    if action == "fill":
                        out["hold_retained"] = True
                        out["halted"] = True
                else:
                    out = {"status":"applied","result":result,"fixture_only":True,"broker_execution_authorized":False}
            self._append(db,account,rows,event_id,action,now,req,out)
            return out

    def reserve(self, event_id, intent, proposal: Proposal, *, series, now):
        if type(proposal) is not Proposal:
            raise ValueError("invalid risk proposal")
        account = _one_fixture(proposal.account)
        _text(intent)
        if (not isinstance(series,tuple) or len(series)!=2 or
            not all(isinstance(x,str) and x.strip() for x in series)):
            raise ValueError("exact series identity required")
        # Journal cannot persist invalid non-finite numerics.
        for key,value in asdict(proposal).items():
            if key not in ("account","side"):
                _number(value,minimum=0)
        def gate(db,book,intents):
            rows=self._find_lifecycle(db,account,intent)
            if not rows or rows[-1]["state"]!="prepared" or _observed(rows[-1])>now:
                return "fixture_intent_not_prepared"
            evidence=json.loads(rows[0]["body"])["evidence"]
            if evidence.get("requested_volume")!=proposal.quantity:
                return "intent_quantity_mismatch"
            # The lifecycle journal can receive evidence without a risk hold.
            # Check both directions under the same writer lock as the append.
            latest = {row["intent_id"]: row for row in self._latest_lifecycles(db, account)}
            if not intents.keys() <= latest.keys():
                return "unresolved_lifecycle"
            for key, row in latest.items():
                phase = intents.get(key)
                if _observed(row) > now:
                    if phase is not None:
                        return "unresolved_lifecycle"
                    # An independent trace may be preloaded. Only its observed
                    # prefix can establish exposure or prove a cancellation.
                    history = self._find_lifecycle(db, account, key)
                    row = next((r for r in reversed(history) if _observed(r) <= now), None)
                    if row is None:
                        continue
                if row["state"] not in _RECONCILED_FOR_RESERVE[phase]:
                    return "unresolved_lifecycle"
            return None
        params={"intent":intent,"proposal":asdict(proposal),"series":list(series)}
        return self._run(account,event_id,"reserve",now,params,gate)

    def refresh(self, account,event_id, observed: Snapshot,now):
        if type(observed) is not Snapshot or observed.account!=account:
            raise ValueError("fixture account mismatch")
        return self._run(account,event_id,"refresh",now,{"snapshot":_snapshot_dict(observed)})

    def rollover_day(self,account,event_id,observed: Snapshot,now):
        """Journal an exact UTC boundary; only flat, reconciled fixture accounts.

        No broker call, fabricated midnight mark, or loss-history reset.
        Under the writer lock, reject unmatched lifecycle exposure as well as
        active reservations. Prepared intents alone are not exposure.
        """
        _one_fixture(account)
        if type(observed) is not Snapshot or observed.account!=account:
            raise ValueError("fixture account mismatch")
        # Strict JSON numeric validation, including bool/NaN, before persistence.
        for v in (observed.equity,observed.daily_start_equity,observed.peak_equity,
                  observed.reserved_loss,observed.gross_notional,observed.free_margin):
            _number(v,minimum=0)
        def gate(db,book,intents):
            # Latest exact intent state under the same writer transaction.
            for row in self._latest_lifecycles(db, account):
                phase=intents.get(row["intent_id"])
                state=row["state"]
                at=_observed(row)
                if (at>now or phase in ("reserved","filled")
                        or state not in ("prepared","check_rejected","broker_rejected","cancelled","closed")
                        or (state=="closed" and phase!="settled")):
                    return "unresolved_boundary_lifecycle"
            return None
        return self._run(account,event_id,"rollover",now,{"snapshot":_snapshot_dict(observed)},gate)

    @staticmethod
    def _deal_price(rows, state_set):
        selected=[json.loads(r["body"])["evidence"] for r in rows if r["state"] in state_set]
        if not selected:
            raise ValueError("verified fixture deal prices missing")
        qty=sum(_number(s["volume"],minimum=0) for s in selected)
        if qty<=0:
            raise ValueError("invalid deal quantities")
        price=sum(_number(s["volume"],minimum=0)*_number(s["price"],minimum=0) for s in selected)/qty
        if not isfinite(price) or price<=0:
            raise ValueError("invalid deal price")
        return price, sum(_number(s["cost"],minimum=0) for s in selected)

    def reconcile_fixture(self, account, event_id,intent,now):
        """Apply only complete terminal fixture evidence. Unknown/partial holds stay reserved."""
        account=_one_fixture(account)
        _utc(now)
        with self._transaction() as db:
            risk, entry_costs = self._events(db,account)
            _, _, intents = self._replay(risk, entry_costs)
            for old in risk:
                if old["event_id"]==event_id:
                    params=json.loads(old["request"]).get("params",{})
                    if old["action"] not in ("fill","release","settle") or params.get("intent")!=intent:
                        raise ValueError("conflicting risk idempotency key")
                    return _outcome_at(old, now)
            if now < datetime.fromisoformat(risk[-1]["observed_at"]):
                raise ValueError("risk event clock regressed")
            rows=self._find_lifecycle(db,account,intent)
            if not rows or intent not in intents:
                return {"status":"denied","reasons":["reservation_or_lifecycle_missing"],"broker_execution_authorized":False}
            # Keep the full revision for the writer-lock recheck. Only the
            # observed prefix may determine a phase, weighted price or cost.
            last_id=rows[-1]["event_id"]
            rows = list(takewhile(lambda row: _observed(row) <= now, rows))
            state = rows[-1]["state"] if rows else None
            phase=intents[intent]
            if phase=="reserved" and state in {"check_rejected","broker_rejected","cancelled"}:
                action="release";params={"intent":intent}
            elif phase=="reserved" and state in {"filled","partially_closed","closed"}:
                price,entry_cost=self._deal_price(rows,_ENTRY_DEALS)
                action="fill";params={"intent":intent,"price":price,"entry_cost":entry_cost}
            elif phase=="filled" and state=="closed":
                price,exit_cost=self._deal_price(rows,{"partially_closed","closed"})
                _,entry_cost=self._deal_price(rows,_ENTRY_DEALS)
                action="settle";params={"intent":intent,"price":price,"cost":entry_cost+exit_cost}
            else:
                return {"status":"hold_retained","reason":"fixture lifecycle not complete","broker_execution_authorized":False}
        # Recheck proof and current risk projection under the same writer lock as append.
        def gate(db,book,intents):
            current=self._find_lifecycle(db,account,intent)
            if not current or current[-1]["event_id"]!=last_id or intents.get(intent)!=phase:
                return "lifecycle_or_risk_revision_changed"
            return None
        return self._run(account,event_id,action,now,params,gate)

    def halt(self,account,event_id,now):
        return self._run(account,event_id,"halt",now,{})

    def status_fixture(self,account):
        account=_one_fixture(account)
        with self._transaction() as db:
            rows, entry_costs = self._events(db,account)
            book, day, intents = self._replay(rows, entry_costs)
        return {"fixture_only":True,"broker_execution_authorized":False,
                "risk_day_utc":day.isoformat(),"journal_events":len(rows),
                "snapshot":_snapshot_dict(book.snapshot),"intents":intents}
