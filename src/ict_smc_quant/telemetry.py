"""Persistent, append-only broker and system telemetry for self-improvement.

The store is a local research ledger. It records observations and broker-reported
closed trades; it does not submit, modify or close orders. Unknown attribution and
unavailable cost components remain explicitly unknown.
"""
from __future__ import annotations

from dataclasses import asdict
from contextlib import contextmanager
from datetime import datetime, timezone, timedelta
import hashlib
import json
import re
from math import isfinite, fsum
from pathlib import Path
import sqlite3
from typing import Any

from .risk_metrics import ClosedTrade, performance_metrics, validate_starting_equity
from . import paper_attribution as paper
from . import paper_coverage as coverage
from . import paper_entries as entries
from . import pdca


def _known_currency(value: str) -> bool:
    return bool(re.fullmatch(r"[A-Za-z0-9]{1,12}",value)) and value.casefold() not in {"unknown","unverified"}


def _reported_close_time(row) -> datetime:
    value = datetime.fromisoformat(row["closed_at_utc"])
    if value.tzinfo is None:
        raise ValueError("Closing-record timestamp lacks timezone")
    return value.astimezone(timezone.utc)


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


def stable_account_id(terminal: str, server: str, login: str) -> str:
    raw = f"{terminal.casefold()}|{server.casefold()}|{login}".encode()
    return "acct-" + hashlib.sha256(raw).hexdigest()[:24]


class TelemetryStore:
    """SQLite WAL telemetry store with idempotent event ingestion."""

    def __init__(self, path: str | Path):
        self.path = str(Path(path).expanduser())
        Path(self.path).parent.mkdir(parents=True, exist_ok=True)
        with self._connect() as db:
            db.executescript("""
                PRAGMA journal_mode=WAL;
                PRAGMA foreign_keys=ON;
                CREATE TABLE IF NOT EXISTS display_timezone_preferences (
                    singleton INTEGER PRIMARY KEY CHECK(singleton=1),
                    display_zone TEXT NOT NULL,
                    updated_at_utc TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS account_snapshots (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    event_key TEXT NOT NULL UNIQUE,
                    observed_at_utc TEXT NOT NULL,
                    terminal TEXT NOT NULL,
                    account_id TEXT NOT NULL,
                    broker TEXT NOT NULL,
                    server TEXT NOT NULL,
                    currency TEXT NOT NULL,
                    is_demo INTEGER NOT NULL,
                    balance REAL NOT NULL,
                    equity REAL NOT NULL,
                    free_margin REAL NOT NULL,
                    leverage INTEGER NOT NULL,
                    terminal_ping_ms REAL,
                    bridge_rtt_ms REAL,
                    jitter_ms REAL,
                    heartbeat_age_ms REAL,
                    connection_state TEXT NOT NULL,
                    raw_json TEXT NOT NULL
                );
                CREATE INDEX IF NOT EXISTS idx_snapshots_account_time
                    ON account_snapshots(account_id, observed_at_utc);
                CREATE TABLE IF NOT EXISTS closed_trades (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    event_key TEXT NOT NULL UNIQUE,
                    observed_at_utc TEXT NOT NULL,
                    terminal TEXT NOT NULL,
                    account_id TEXT NOT NULL,
                    broker TEXT NOT NULL,
                    server TEXT NOT NULL,
                    currency TEXT NOT NULL,
                    trade_ticket TEXT NOT NULL,
                    position_id TEXT,
                    instrument TEXT NOT NULL,
                    direction TEXT NOT NULL,
                    opened_at_utc TEXT,
                    closed_at_utc TEXT NOT NULL,
                    volume REAL NOT NULL,
                    gross_pnl REAL NOT NULL,
                    commission_cost REAL NOT NULL,
                    swap_cost REAL NOT NULL,
                    funding_cost REAL NOT NULL,
                    spread_cost REAL,
                    slippage_cost REAL,
                    costs_complete INTEGER NOT NULL,
                    strategy_id TEXT NOT NULL,
                    attribution_status TEXT NOT NULL,
                    source TEXT NOT NULL,
                    raw_json TEXT NOT NULL
                );
                CREATE INDEX IF NOT EXISTS idx_trades_account_time
                    ON closed_trades(account_id, closed_at_utc);
                CREATE INDEX IF NOT EXISTS idx_trades_strategy_time
                    ON closed_trades(strategy_id, closed_at_utc);
                CREATE TABLE IF NOT EXISTS operational_events (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    event_key TEXT NOT NULL UNIQUE,
                    observed_at_utc TEXT NOT NULL,
                    source TEXT NOT NULL,
                    component TEXT NOT NULL,
                    event_type TEXT NOT NULL,
                    severity TEXT NOT NULL,
                    metric_name TEXT,
                    metric_value REAL,
                    unit TEXT,
                    detail TEXT NOT NULL,
                    raw_json TEXT NOT NULL
                );
                CREATE INDEX IF NOT EXISTS idx_ops_component_time
                    ON operational_events(component, observed_at_utc);
                CREATE TABLE IF NOT EXISTS mt5_episode_reviews (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    account_id TEXT NOT NULL,
                    currency TEXT NOT NULL,
                    input_digest TEXT NOT NULL,
                    history_end_utc TEXT NOT NULL,
                    review_json TEXT NOT NULL
                );
                CREATE INDEX IF NOT EXISTS idx_mt5_episode_account
                    ON mt5_episode_reviews(account_id, currency, id);
                CREATE TABLE IF NOT EXISTS paper_decisions (
                    receipt_id TEXT PRIMARY KEY,
                    scope_id TEXT NOT NULL,
                    issued_at_utc TEXT NOT NULL,
                    receipt_json TEXT NOT NULL
                );
                CREATE INDEX IF NOT EXISTS idx_paper_scope ON paper_decisions(scope_id, issued_at_utc);
                CREATE INDEX IF NOT EXISTS idx_paper_setup ON paper_decisions(
                    CASE WHEN json_valid(receipt_json) THEN json_extract(receipt_json,'$.setup_id') END
                );
                CREATE TABLE IF NOT EXISTS paper_outcomes (
                    receipt_id TEXT PRIMARY KEY,
                    decision_receipt_id TEXT NOT NULL UNIQUE REFERENCES paper_decisions(receipt_id),
                    receipt_json TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS paper_entries (
                    receipt_id TEXT PRIMARY KEY,
                    decision_receipt_id TEXT NOT NULL UNIQUE REFERENCES paper_decisions(receipt_id),
                    receipt_json TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS pdca_plans (
                    plan_id TEXT PRIMARY KEY,
                    registered_at_utc TEXT NOT NULL,
                    plan_json TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS pdca_checks (
                    check_id TEXT PRIMARY KEY,
                    plan_id TEXT NOT NULL REFERENCES pdca_plans(plan_id),
                    check_json TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS pdca_actions (
                    act_id TEXT PRIMARY KEY,
                    action_key TEXT NOT NULL UNIQUE,
                    plan_id TEXT NOT NULL REFERENCES pdca_plans(plan_id),
                    check_id TEXT NOT NULL REFERENCES pdca_checks(check_id),
                    act_json TEXT NOT NULL
                );
                CREATE INDEX IF NOT EXISTS idx_pdca_actions_plan ON pdca_actions(plan_id);
                CREATE TABLE IF NOT EXISTS paper_cycles (
                    receipt_id TEXT PRIMARY KEY,
                    attempt_key TEXT NOT NULL UNIQUE,
                    decision_receipt_id TEXT UNIQUE REFERENCES paper_decisions(receipt_id),
                    receipt_json TEXT NOT NULL
                );
            """)

    @contextmanager
    def _connect(self):
        db = sqlite3.connect(self.path, timeout=10)
        try:
            db.row_factory = sqlite3.Row
            db.execute("PRAGMA foreign_keys=ON")
            with db:
                yield db
        finally:
            db.close()

    def display_timezone(self):
        """Preference is fixed by default; only an explicit write changes it."""
        from .timezone_preferences import DEFAULT_DISPLAY_ZONE, normalize_display_zone
        with self._connect() as db:
            row=db.execute("SELECT display_zone,updated_at_utc FROM display_timezone_preferences WHERE singleton=1").fetchone()
        if row is None:
            return {"display_zone":DEFAULT_DISPLAY_ZONE,"source":"default","updated_at_utc":None}
        # A corrupt persisted preference is unavailable, never silently reset.
        zone=normalize_display_zone(row["display_zone"])
        stamp=datetime.fromisoformat(row["updated_at_utc"])
        if stamp.utcoffset()!=timedelta(0):
            raise ValueError("Invalid stored timezone preference timestamp")
        return {"display_zone":zone,"source":"user_selected","updated_at_utc":stamp.isoformat()}

    def set_display_timezone(self,value):
        from .timezone_preferences import normalize_display_zone
        zone=normalize_display_zone(value);stamp=utc_now()
        with self._connect() as db:
            db.execute("""INSERT INTO display_timezone_preferences(singleton,display_zone,updated_at_utc)
                VALUES(1,?,?) ON CONFLICT(singleton) DO UPDATE SET display_zone=excluded.display_zone,
                updated_at_utc=excluded.updated_at_utc""",(zone,stamp))
        return {"display_zone":zone,"source":"user_selected","updated_at_utc":stamp}

    @staticmethod
    def _json(value: Any) -> str:
        return json.dumps(value, sort_keys=True, separators=(",", ":"), default=str)

    def register_pdca_plan(self, plan: dict) -> bool:
        """Persist the exact frozen plan; an identical repeat is idempotent."""
        raw=pdca.verify_plan(plan)
        with self._connect() as db:
            db.execute("BEGIN IMMEDIATE")
            existing=db.execute("SELECT 1 FROM pdca_plans WHERE plan_id=?",(plan["plan_id"],)).fetchone()
            if existing is not None:
                self._pdca_plan(db,plan["plan_id"])
                return False
            stamp=utc_now()
            if (plan["scope"]["evidence_mode"] in {"PROSPECTIVE_PAPER","HYBRID_FORWARD"}
                    and paper._time(stamp)>=paper._time(plan["decision_start"])):
                raise ValueError("prospective PDCA plan must precede its decision window")
            db.execute("INSERT INTO pdca_plans VALUES (?,?,?)",(plan["plan_id"],stamp,raw))
            return True

    @staticmethod
    def _pdca_plan(db, plan_id):
        row=db.execute("SELECT plan_json,registered_at_utc FROM pdca_plans WHERE plan_id=?",(plan_id,)).fetchone()
        if row is None:
            raise ValueError("PDCA plan is not registered")
        plan=json.loads(row["plan_json"])
        if pdca.verify_plan(plan)!=row["plan_json"] or plan["plan_id"]!=plan_id:
            raise ValueError("PDCA plan index integrity failure")
        registered=paper._time(row["registered_at_utc"])
        if (plan["scope"]["evidence_mode"] in {"PROSPECTIVE_PAPER","HYBRID_FORWARD"}
                and registered>=paper._time(plan["decision_start"])):
            raise ValueError("PDCA prospective registration chronology invalid")
        return plan

    def pdca_plan(self, plan_id):
        with self._connect() as db:
            return self._pdca_plan(db,plan_id)

    @staticmethod
    def _family_tables(db, *, create=False):
        names={r[0] for r in db.execute("SELECT name FROM sqlite_schema WHERE type='table' AND name IN ('pdca_trial_families','pdca_trial_members')")}
        if len(names)==1:
            raise ValueError("incomplete PDCA trial-family schema")
        if not names and create:
            db.execute("""CREATE TABLE pdca_trial_families (
                family_id TEXT PRIMARY KEY,
                registered_at_utc TEXT NOT NULL,
                registration_sha256 TEXT NOT NULL,
                family_json TEXT NOT NULL
            )""")
            db.execute("""CREATE TABLE pdca_trial_members (
                pdca_plan_id TEXT PRIMARY KEY REFERENCES pdca_plans(plan_id),
                family_id TEXT NOT NULL REFERENCES pdca_trial_families(family_id),
                trial_id TEXT NOT NULL,
                UNIQUE(family_id,trial_id)
            )""")
            return True
        return bool(names)

    @classmethod
    def _family_members(cls, db, family):
        """Map the existing trial manifest to exact content-addressed PDCA plans."""
        from . import trial_family
        trial_family.verify_plan(family)
        ids={k:pdca.PREFIX+v for k,v in family["trials"].items()}
        ids[family["baseline_id"]]=pdca.PREFIX+family["baseline_config_sha256"]
        if len(set(ids.values()))!=len(ids):
            raise ValueError("duplicate PDCA family member")
        plans={k:cls._pdca_plan(db,v) for k,v in ids.items()}
        base=plans[family["baseline_id"]]
        start=paper._time(base["decision_start"])
        end=paper._time(base["decision_end"])-timedelta(microseconds=1)
        if any(not start.date()<=datetime.fromisoformat(d).date()<=end.date() for d in family["days"]):
            raise ValueError("PDCA family dates outside decision window")
        for k,p in plans.items():
            if (p["scope"]["evidence_mode"] not in {"PAPER_SIMULATION","HISTORICAL_REPLAY"}
                    or any(p["scope"][f]!=base["scope"][f] for f in pdca.COMPARE_SCOPE)
                    or any(p[f]!=base[f] for f in ("training_cutoff","decision_start","decision_end","settle_by"))
                    or (k!=family["baseline_id"] and p["baseline_ref"]!=family["baseline_config_sha256"])):
                raise ValueError("PDCA trial family scope or baseline mismatch")
        return ids,plans

    @classmethod
    def _registered_family(cls, db, family_id):
        row=db.execute("SELECT * FROM pdca_trial_families WHERE family_id=?",(family_id,)).fetchone()
        if row is None:raise ValueError("missing PDCA family registration")
        family=json.loads(row["family_json"])
        ids,plans=cls._family_members(db,family)
        if (family["plan_id"]!=family_id or paper.canonical(family)!=row["family_json"]
                or paper._time(row["registered_at_utc"])<paper._time(family["registered_at"])
                or row["registration_sha256"]!=paper.digest([family_id,row["registered_at_utc"]])):
            raise ValueError("PDCA family registration integrity failure")
        indexed={r["trial_id"]:r["pdca_plan_id"] for r in db.execute(
            "SELECT trial_id,pdca_plan_id FROM pdca_trial_members WHERE family_id=?",(family_id,))}
        if indexed!=ids:raise ValueError("PDCA family membership integrity failure")
        return family,plans,row["registered_at_utc"],row["registration_sha256"]

    def register_pdca_trial_family(self, family):
        """Freeze the complete declared family before any member is evaluated."""
        from . import trial_family
        trial_family.verify_plan(family)
        with self._connect() as db:
            db.execute("BEGIN IMMEDIATE")
            self._family_tables(db,create=True)
            key=family["plan_id"]
            if db.execute("SELECT 1 FROM pdca_trial_families WHERE family_id=?",(key,)).fetchone():
                self._registered_family(db,key)
                return False
            ids,_=self._family_members(db,family)
            stamp=utc_now()
            if paper._time(family["registered_at"])>paper._time(stamp):
                raise ValueError("future PDCA family plan")
            for p in ids.values():
                if db.execute("SELECT 1 FROM pdca_trial_members WHERE pdca_plan_id=?",(p,)).fetchone():
                    raise ValueError("PDCA plan already bound to a family")
                if (db.execute("SELECT 1 FROM pdca_checks WHERE plan_id=? LIMIT 1",(p,)).fetchone()
                        or any(db.execute(f"SELECT 1 FROM {table} WHERE json_extract(receipt_json,'$.cohort_id')=? LIMIT 1",(p,)).fetchone()
                               for table in ("paper_cycles","paper_decisions"))):
                    raise ValueError("PDCA family must register before evaluation")
            db.execute("INSERT INTO pdca_trial_families VALUES (?,?,?,?)",
                       (key,stamp,paper.digest([key,stamp]),paper.canonical(family)))
            db.executemany("INSERT INTO pdca_trial_members VALUES (?,?,?)",((p,key,k) for k,p in ids.items()))
            return True

    @classmethod
    def _family_for_plan(cls,db,plan_id):
        if not cls._family_tables(db):
            if db.execute("SELECT 1 FROM pdca_checks WHERE plan_id=? AND json_extract(check_json,'$.schema')='pdca-check-v2' LIMIT 1",(plan_id,)).fetchone():
                raise ValueError("PDCA family registry missing for historical Check")
            return None
        row=db.execute("SELECT family_id,trial_id FROM pdca_trial_members WHERE pdca_plan_id=?",(plan_id,)).fetchone()
        # A deleted member index must not fall back to an unbound legacy Check.
        raw_id=plan_id[len(pdca.PREFIX):]
        matches=db.execute("""SELECT family_id FROM pdca_trial_families
            WHERE json_extract(family_json,'$.baseline_config_sha256')=?
            OR EXISTS(SELECT 1 FROM json_each(family_json,'$.trials') WHERE value=?) LIMIT 2""",(raw_id,raw_id)).fetchall()
        if row is None:
            if matches:raise ValueError("PDCA family membership index missing")
            return None
        if len(matches)!=1 or matches[0]["family_id"]!=row["family_id"]:
            raise ValueError("PDCA family membership index mismatch")
        family,plans,registered,key=cls._registered_family(db,row["family_id"])
        if row["trial_id"]==family["baseline_id"]:
            raise ValueError("PDCA family baseline is not a review candidate")
        return family,plans,row["trial_id"],registered,key

    @staticmethod
    def _pdca_evidence(db, plan, *, bound=20000):
        """Read the exact cohort with bounded SQLite snapshots and index checks."""
        key=plan["plan_id"]
        cycle_rows=db.execute("""SELECT * FROM paper_cycles
            WHERE json_extract(receipt_json,'$.cohort_id')=? LIMIT ?""",(key,bound+1)).fetchall()
        decision_rows=db.execute("""SELECT d.*,o.receipt_id AS outcome_id,o.receipt_json AS outcome_json,
                e.receipt_id AS entry_id,e.receipt_json AS entry_json
            FROM paper_decisions d LEFT JOIN paper_outcomes o ON o.decision_receipt_id=d.receipt_id
            LEFT JOIN paper_entries e ON e.decision_receipt_id=d.receipt_id
            WHERE json_extract(d.receipt_json,'$.cohort_id')=? LIMIT ?""",(key,bound+1)).fetchall()
        if len(cycle_rows)>bound or len(decision_rows)>bound:
            raise ValueError("PDCA evidence exceeds review bound")
        cycles,decisions,observed_entries,outcomes=[],[],[],[]
        for row in cycle_rows:
            c=json.loads(row["receipt_json"])
            if (coverage.verify(c)!=row["receipt_json"] or c["receipt_id"]!=row["receipt_id"]
                    or coverage.attempt_key(c)!=row["attempt_key"]
                    or c["decision_receipt_id"]!=row["decision_receipt_id"]):
                raise ValueError("PDCA cycle index integrity failure")
            cycles.append(c)
        for row in decision_rows:
            d=json.loads(row["receipt_json"])
            scope={k:d[k] for k in paper.SCOPE_FIELDS}
            scope.update({k:d["policy"][k] for k in ("account_currency","quote_currency")})
            if (paper.verify_decision(d)!=row["receipt_json"] or d["receipt_id"]!=row["receipt_id"]
                    or d["issued_at"]!=row["issued_at_utc"] or paper.digest(scope)!=row["scope_id"]):
                raise ValueError("PDCA decision index integrity failure")
            decisions.append(d)
            entry=TelemetryStore._verified_entry(row,d)
            if entry is not None:
                observed_entries.append(entry)
            if row["outcome_json"] is not None:
                o=json.loads(row["outcome_json"])
                if (paper.verify_outcome(o,d)!=row["outcome_json"]
                        or o["receipt_id"]!=row["outcome_id"]):
                    raise ValueError("PDCA outcome index integrity failure")
                entries.reconcile(d,entry,o)
                outcomes.append(o)
        return cycles,decisions,observed_entries,outcomes

    def _evaluate_pdca_core_check(self, db, plan, *, as_of):
        """Use one transaction snapshot for both Check and Act."""
        baseline_id=pdca.PREFIX+plan["baseline_ref"]
        baseline_plan=None
        if db.execute("SELECT 1 FROM pdca_plans WHERE plan_id=?",(baseline_id,)).fetchone():
            baseline_plan=self._pdca_plan(db,baseline_id)
        evidence=self._pdca_evidence(db,plan)
        base_evidence=None if baseline_plan is None else self._pdca_evidence(db,baseline_plan)
        return pdca.evaluate_check(plan,evidence,as_of=as_of,
                                   baseline_plan=baseline_plan,baseline=base_evidence)

    def _evaluate_pdca_check(self, db, plan, *, as_of):
        binding=self._family_for_plan(db,plan["plan_id"])
        if binding is None:
            return self._evaluate_pdca_core_check(db,plan,as_of=as_of)
        family,plans,own,registered,key=binding
        if paper._time(json.loads(paper.canonical(as_of)))<paper._time(registered):
            raise ValueError("PDCA family Check predates registration")
        # Bound the full family, not an arbitrarily selected subset.
        for table in ("paper_cycles","paper_decisions"):
            count=db.execute(f"""SELECT COUNT(*) FROM {table} p JOIN pdca_trial_members m
                ON json_extract(p.receipt_json,'$.cohort_id')=m.pdca_plan_id WHERE m.family_id=?""",
                (family["plan_id"],)).fetchone()[0]
            if count>20000:raise ValueError("PDCA family evidence exceeds review bound")
        base=plans[family["baseline_id"]]
        base_evidence=self._pdca_evidence(db,base)
        checks={}
        for k,p in plans.items():
            if k!=family["baseline_id"]:
                checks[k]=pdca.evaluate_check(p,self._pdca_evidence(db,p),as_of=as_of,
                    baseline_plan=base,baseline=base_evidence)
        return pdca.attach_family_context(plan,checks[own],family_id=family["plan_id"],
                    registration_sha256=key,trial_id=own,member_checks=checks)

    def check_pdca_plan(self, plan_id, *, as_of):
        """Seal a descriptive Check from registered plan and actual ledger records."""
        with self._connect() as db:
            db.execute("BEGIN IMMEDIATE")
            plan=self._pdca_plan(db,plan_id)
            receipt=self._evaluate_pdca_check(db,plan,as_of=as_of)
            raw=pdca.verify_check(plan,receipt)
            db.execute("INSERT INTO pdca_checks VALUES (?,?,?) ON CONFLICT(check_id) DO NOTHING",
                       (receipt["check_id"],plan_id,raw))
            stored=db.execute("SELECT plan_id,check_json FROM pdca_checks WHERE check_id=?",
                              (receipt["check_id"],)).fetchone()
            if stored["plan_id"]!=plan_id or stored["check_json"]!=raw:
                raise ValueError("conflicting PDCA Check receipt")
            return receipt

    def pdca_checks(self, plan_id, *, bound=1000):
        """Immutable previous Check receipts; never represent new evidence."""
        if type(bound) is not int or not 1<=bound<=20000:
            raise ValueError("invalid PDCA Check report bound")
        with self._connect() as db:
            plan=self._pdca_plan(db,plan_id)
            rows=db.execute("SELECT check_id,check_json FROM pdca_checks WHERE plan_id=? LIMIT ?",
                            (plan_id,bound+1)).fetchall()
            if len(rows)>bound:
                raise ValueError("PDCA Check report exceeds bound")
            receipts=[]
            for row in rows:
                receipt=json.loads(row["check_json"])
                try:
                    raw=pdca.verify_check(plan,receipt)
                except ValueError as exc:
                    raise ValueError("PDCA Check receipt index integrity failure") from exc
                if receipt["check_id"]!=row["check_id"] or raw!=row["check_json"]:
                    raise ValueError("PDCA Check receipt index integrity failure")
                receipts.append(receipt)
            return sorted(receipts,key=lambda r:(r["as_of"],r["check_id"]))

    @staticmethod
    def _stored_pdca_check(db, plan, check_id):
        row=db.execute("SELECT plan_id,check_json FROM pdca_checks WHERE check_id=?",
                       (check_id,)).fetchone()
        if row is None or row["plan_id"]!=plan["plan_id"]:
            raise ValueError("PDCA Act requires a registered Check for this plan")
        receipt=json.loads(row["check_json"])
        if pdca.verify_check(plan,receipt)!=row["check_json"] or receipt["check_id"]!=check_id:
            raise ValueError("PDCA Check receipt index integrity failure")
        return receipt

    @classmethod
    def _stored_pdca_action(cls, db, plan, row):
        try:
            check=cls._stored_pdca_check(db,plan,row["check_id"])
            act=json.loads(row["act_json"])
            if (pdca.verify_action(plan,check,act)!=row["act_json"]
                    or act["act_id"]!=row["act_id"]
                    or act["action_key"]!=row["action_key"]
                    or act["plan_id"]!=row["plan_id"]):
                raise ValueError("PDCA Act receipt index integrity failure")
            return act
        except (ValueError,KeyError,TypeError) as exc:
            raise ValueError("PDCA Act receipt index integrity failure") from exc

    def record_pdca_action(self, plan_id, check_id, *, actor):
        """Recompute evidence at the current UTC time before proposing recovery.

        A previous Check is a historical receipt. Changed evidence/status needs
        a fresh Check; repeated checks of identical evidence share one action.
        Neither this method nor its result can change an active configuration.
        """
        with self._connect() as db:
            db.execute("BEGIN IMMEDIATE")
            plan=self._pdca_plan(db,plan_id)
            check=self._stored_pdca_check(db,plan,check_id)
            now=datetime.now(timezone.utc)
            if paper._time(check["as_of"])>now:
                raise ValueError("PDCA Act refuses future Check")
            current=self._evaluate_pdca_check(db,plan,as_of=now)
            if pdca.check_evidence_key(current)!=pdca.check_evidence_key(check):
                raise ValueError("stale PDCA Check; recompute before Act")
            proposal=pdca.make_action(plan,check,actor=actor,acted_at=now)
            key=proposal["action_key"]
            prior=db.execute("SELECT * FROM pdca_actions WHERE action_key=?",(key,)).fetchone()
            if prior is not None:
                return self._stored_pdca_action(db,plan,prior)
            db.execute("INSERT INTO pdca_actions VALUES (?,?,?,?,?)",
                       (proposal["act_id"],key,plan_id,check_id,
                        pdca.verify_action(plan,check,proposal)))
            return proposal

    def pdca_actions(self, plan_id, *, bound=1000):
        """Durable historical recovery queue, not current qualification."""
        if type(bound) is not int or not 1<=bound<=20000:
            raise ValueError("invalid PDCA Act report bound")
        with self._connect() as db:
            db.execute("BEGIN")
            plan=self._pdca_plan(db,plan_id)
            rows=db.execute("SELECT * FROM pdca_actions WHERE plan_id=? LIMIT ?",
                            (plan_id,bound+1)).fetchall()
            if len(rows)>bound:
                raise ValueError("PDCA Act report exceeds bound")
            receipts=[self._stored_pdca_action(db,plan,row) for row in rows]
            return sorted(receipts,key=lambda r:(r["acted_at"],r["act_id"]))

    def record_paper_decision(self, receipt: dict) -> bool:
        """Claim a setup once per simulation account, series, mode and cohort."""
        raw=paper.verify_decision(receipt)
        receipt=json.loads(raw)
        scope={k:receipt[k] for k in paper.SCOPE_FIELDS}
        scope.update({k:receipt["policy"][k] for k in ("account_currency","quote_currency")})
        with self._connect() as db:
            db.execute("BEGIN IMMEDIATE")
            if pdca.is_pdca(receipt["cohort_id"]):
                pdca.validate_decision(self._pdca_plan(db,receipt["cohort_id"]),receipt)
            # Mirror UnifiedRuntime.seen across restarts and concurrent writers.
            # Timestamps, model changes and different sizing cannot turn the
            # same setup into a second order. Preserve historical duplicates.
            matches=db.execute("""SELECT receipt_id,receipt_json FROM paper_decisions WHERE
                CASE WHEN json_valid(receipt_json) THEN json_extract(receipt_json,'$.setup_id') END = ?""",
                (receipt["setup_id"],))
            for match in matches:
                prior=json.loads(match["receipt_json"])
                if (paper.verify_decision(prior)!=match["receipt_json"]
                        or prior["receipt_id"]!=match["receipt_id"]):
                    raise ValueError("paper setup index integrity failure")
                if all(receipt[k]==prior[k] for k in ("account_scope","instrument","venue",
                       "timeframe","evidence_mode","cohort_id")):
                    return False
            cur=db.execute("INSERT INTO paper_decisions VALUES (?,?,?,?) ON CONFLICT(receipt_id) DO NOTHING",
                           (receipt["receipt_id"],paper.digest(scope),receipt["issued_at"],raw))
            if cur.rowcount==0:
                stored=db.execute("SELECT receipt_json FROM paper_decisions WHERE receipt_id=?",(receipt["receipt_id"],)).fetchone()
                if stored["receipt_json"]!=raw:
                    raise ValueError("conflicting paper decision")
            return cur.rowcount==1

    def _paper_parent(self, db, receipt):
        linked = receipt.get("decision_receipt_id")
        row = db.execute("SELECT receipt_json FROM paper_decisions WHERE receipt_id=?", (linked,)).fetchone()
        if row is None:
            raise ValueError("unknown paper decision")
        decision = json.loads(row["receipt_json"])
        if paper.verify_decision(decision) != row["receipt_json"] or decision["receipt_id"] != linked:
            raise ValueError("paper decision index integrity failure")
        if pdca.is_pdca(decision["cohort_id"]):
            pdca.validate_decision(self._pdca_plan(db, decision["cohort_id"]), decision)
        return decision

    @staticmethod
    def _verified_entry(row, decision):
        if row is None or row["entry_id"] is None:
            return None
        entry = json.loads(row["entry_json"])
        if entries.verify(entry, decision) != row["entry_json"] or entry["receipt_id"] != row["entry_id"]:
            raise ValueError("paper entry index integrity failure")
        return entry

    def record_paper_entry(self, receipt: dict) -> bool:
        """Append exactly one observed fill, expiry or cancellation per decision."""
        with self._connect() as db:
            db.execute("BEGIN IMMEDIATE")
            decision = self._paper_parent(db, receipt)
            raw = entries.verify(receipt, decision)
            parent = decision["receipt_id"]
            prior = db.execute("SELECT receipt_id,receipt_json FROM paper_entries WHERE decision_receipt_id=?",
                               (parent,)).fetchone()
            if prior is not None:
                if prior["receipt_json"] != raw or prior["receipt_id"] != receipt["receipt_id"]:
                    raise ValueError("conflicting paper entry")
                return False
            if db.execute("SELECT 1 FROM paper_outcomes WHERE decision_receipt_id=?", (parent,)).fetchone():
                raise ValueError("paper entry missing before existing settlement")
            db.execute("INSERT INTO paper_entries VALUES (?,?,?)", (receipt["receipt_id"], parent, raw))
            return True

    def record_paper_outcome(self, receipt: dict) -> bool:
        """One immutable settled simulation outcome per recorded decision."""
        with self._connect() as db:
            db.execute("BEGIN IMMEDIATE")
            decision = self._paper_parent(db, receipt)
            raw = paper.verify_outcome(receipt, decision)
            row = db.execute("""SELECT receipt_id AS entry_id,receipt_json AS entry_json
                FROM paper_entries WHERE decision_receipt_id=?""", (decision["receipt_id"],)).fetchone()
            entries.reconcile(decision, self._verified_entry(row, decision), receipt)
            old=db.execute("SELECT receipt_json FROM paper_outcomes WHERE decision_receipt_id=?",
                           (receipt["decision_receipt_id"],)).fetchone()
            if old is not None:
                if old["receipt_json"]!=raw:
                    raise ValueError("conflicting paper outcome")
                return False
            db.execute("INSERT INTO paper_outcomes VALUES (?,?,?)",
                       (receipt["receipt_id"],receipt["decision_receipt_id"],raw))
            return True

    def record_paper_cycle(self,receipt: dict) -> bool:
        """Append completed runtime coverage; exact repeated attempts are idempotent."""
        raw=coverage.verify(receipt);key=coverage.attempt_key(receipt)
        with self._connect() as db:
            db.execute("BEGIN IMMEDIATE")
            if pdca.is_pdca(receipt["cohort_id"]):
                pdca.validate_cycle(self._pdca_plan(db,receipt["cohort_id"]),receipt)
            linked=receipt["decision_receipt_id"]
            if linked is not None:
                row=db.execute("SELECT receipt_json FROM paper_decisions WHERE receipt_id=?",(linked,)).fetchone()
                if row is None:
                    raise ValueError("missing linked paper decision")
                d=json.loads(row["receipt_json"]);paper.verify_decision(d);coverage.verify_link(receipt,d)
            row=db.execute("SELECT receipt_json FROM paper_cycles WHERE attempt_key=?",(key,)).fetchone()
            if row is not None:
                if row["receipt_json"]!=raw:
                    raise ValueError("conflicting paper cycle attempt")
                return False
            db.execute("INSERT INTO paper_cycles VALUES (?,?,?,?)",(receipt["receipt_id"],key,linked,raw))
            return True

    def paper_decision_coverage(self, *, max_attempts=20000) -> dict:
        """Report completed cycles, not opportunity counts or inferred trade outcomes."""
        if type(max_attempts) is not int or not 1<=max_attempts<=20000:
            raise ValueError("invalid cycle report bound")
        with self._connect() as db:
            db.execute("BEGIN")
            rows=db.execute("""SELECT c.*,d.receipt_json AS decision FROM paper_cycles c
                LEFT JOIN paper_decisions d ON d.receipt_id=c.decision_receipt_id
                ORDER BY c.attempt_key LIMIT ?""",(max_attempts+1,)).fetchall()
            uncovered=db.execute("""SELECT COUNT(*) FROM paper_decisions d LEFT JOIN paper_cycles c
                ON d.receipt_id=c.decision_receipt_id WHERE c.receipt_id IS NULL""").fetchone()[0]
            if len(rows)<=max_attempts:
                plans={}
                for row in rows:
                    receipt=json.loads(row["receipt_json"])
                    if not isinstance(receipt,dict):
                        raise ValueError("invalid paper cycle receipt")
                    cohort=receipt.get("cohort_id")
                    if pdca.is_pdca(cohort):
                        if cohort not in plans:
                            plans[cohort]=self._pdca_plan(db,cohort)
                        pdca.validate_cycle(plans[cohort],receipt)
        if len(rows)>max_attempts:
            raise ValueError("paper cycle report exceeds bound")
        verified=[]
        for row in rows:
            r=json.loads(row["receipt_json"]);coverage.verify(r)
            if (r["receipt_id"]!=row["receipt_id"] or coverage.attempt_key(r)!=row["attempt_key"]
                or r["decision_receipt_id"]!=row["decision_receipt_id"]):
                raise ValueError("paper cycle index integrity failure")
            if r["decision_receipt_id"] is not None:
                if row["decision"] is None:
                    raise ValueError("paper cycle link unavailable")
                d=json.loads(row["decision"]);paper.verify_decision(d);coverage.verify_link(r,d)
            verified.append(r)
        result=coverage.summarize(verified)
        result["accepted_decisions_without_cycle_receipt"]=uncovered
        return result

    def paper_performance(self, *, max_decisions=20000) -> dict:
        """Read separate exact-scope scorecards, never an assumed equity curve."""
        if type(max_decisions) is not int or not 1<=max_decisions<=20000:
            raise ValueError("invalid paper report bound")
        with self._connect() as db:
            db.execute("BEGIN")
            rows=db.execute("""SELECT d.receipt_json AS decision,o.receipt_json AS outcome,d.scope_id,
                d.receipt_id AS decision_id,o.receipt_id AS outcome_id,d.issued_at_utc,
                e.receipt_id AS entry_id,e.receipt_json AS entry_json
                FROM paper_decisions d LEFT JOIN paper_outcomes o ON o.decision_receipt_id=d.receipt_id
                LEFT JOIN paper_entries e ON e.decision_receipt_id=d.receipt_id
                ORDER BY d.issued_at_utc,d.receipt_id LIMIT ?""",(max_decisions+1,)).fetchall()
            if len(rows)<=max_decisions:
                plans={}
                for row in rows:
                    decision=json.loads(row["decision"])
                    if not isinstance(decision,dict):
                        raise ValueError("invalid paper decision receipt")
                    cohort=decision.get("cohort_id")
                    if pdca.is_pdca(cohort):
                        if cohort not in plans:
                            plans[cohort]=self._pdca_plan(db,cohort)
                        pdca.validate_decision(plans[cohort],decision)
        if len(rows)>max_decisions:
            raise ValueError("paper report exceeds decision bound; no partial score")
        groups={}
        for row in rows:
            d=json.loads(row["decision"]);paper.verify_decision(d)
            if d["receipt_id"]!=row["decision_id"] or d["issued_at"]!=row["issued_at_utc"]:
                raise ValueError("paper decision index integrity failure")
            scope={k:d[k] for k in paper.SCOPE_FIELDS}
            scope.update({k:d["policy"][k] for k in ("account_currency","quote_currency")})
            if paper.digest(scope)!=row["scope_id"]:
                raise ValueError("paper scope integrity failure")
            group=groups.setdefault(row["scope_id"],{"scope":scope,"scope_id":row["scope_id"],
                "comparison_id":paper.digest({k:v for k,v in scope.items() if k!="evidence_mode"}),
                "decision_count":0,"entries":[],"outcomes":[],"first_decision_utc":d["issued_at"],"last_decision_utc":d["issued_at"]})
            group["last_decision_utc"]=d["issued_at"]
            group["decision_count"]+=1
            entry=self._verified_entry(row,d)
            o=None
            if row["outcome"] is not None:
                o=json.loads(row["outcome"]);paper.verify_outcome(o,d)
                entries.reconcile(d,entry,o)
                if o["receipt_id"]!=row["outcome_id"]:
                    raise ValueError("paper outcome index integrity failure")
                group["outcomes"].append(o)
            # Retain only the comparison fields, not the model and input payloads.
            group["entries"].append((d["issued_at"],d["side"],d["proposal"]["entry"],entry,o))
        reports=[]
        for group in groups.values():
            outcomes=group.pop("outcomes")
            summary=entries.summarize(group.pop("entries"),outcomes)
            # Cash sums and per-episode statistics only: separate episodes may
            # overlap, and account resets/cash flows are not in this ledger.
            values=[o["net_pnl"] for o in outcomes]
            wins=[x for x in values if x>0];losses=[x for x in values if x<0]
            n=len(values)
            try:
                total=fsum(values);gross=fsum(o["gross_pnl"] for o in outcomes)
                cost=fsum(o["reported_round_trip_cost"] for o in outcomes)
                pf=fsum(wins)/abs(fsum(losses)) if losses else None
                if not all(v is None or isfinite(v) for v in (total,gross,cost,pf)):
                    raise ValueError("non-finite paper aggregates")
            except OverflowError as exc:
                raise ValueError("non-finite paper aggregates") from exc
            capped=[o for o in outcomes if "holding_deadline" in o]
            exit_counts={reason:sum(o["exit_reason"]==reason for o in outcomes)
                         for reason in ("stop_exit","target_exit","time_exit")}
            reports.append(dict(group,closed_count=n,entry_summary=summary,
                unresolved_count=summary["unknown_count"]+summary["unsettled_fill_count"],
                exit_reason_counts=exit_counts,capped_closed_count=len(capped),
                delayed_capped_exit_count=sum(o["exit_after_deadline_seconds"]>0 for o in capped),
                max_observed_holding_seconds=max((o["holding_duration_seconds"] for o in capped),default=None),
                max_exit_after_deadline_seconds=max((o["exit_after_deadline_seconds"] for o in capped),default=None),
                first_exit_utc=min((o["simulated_exit_at"] for o in outcomes),default=None),
                last_exit_utc=max((o["simulated_exit_at"] for o in outcomes),default=None),
                wins=len(wins),losses=len(losses),breakeven=n-len(wins)-len(losses),
                net_pnl=total if n else None,gross_pnl=gross if n else None,
                fixed_cost=cost if n else None,win_rate=len(wins)/n if n else None,profit_factor=pf,
                profit_factor_status="FINITE" if losses else ("NO_LOSSES" if wins else
                    ("NO_WINS_OR_LOSSES" if n else "NO_TRADES")),expectancy=total/n if n else None,
                max_drawdown=None,sharpe=None,sortino=None,calmar=None,
                path_metrics_reason="continuous reconciled equity path unavailable"))
        return {"groups":reports,"decision_count":len(rows),"actual_broker_fill_verified":False,
                "execution_authorized":False,"evidence_type":"local_simulation_unattested"}

    def record_account_snapshot(self, snapshot: dict, latency: dict) -> bool:
        terminal = str(snapshot.get("terminal", "unknown"))
        server = str(snapshot.get("server", "unknown"))
        login = str(snapshot.get("login", "unknown"))
        account_id = stable_account_id(terminal, server, login)
        observed = str(snapshot.get("observed_at_utc") or utc_now())
        event_key = hashlib.sha256(
            f"{terminal}|{account_id}|{observed}|{snapshot.get('equity')}".encode()
        ).hexdigest()
        numeric = [snapshot.get(k, 0) for k in ("balance", "equity", "free_margin", "leverage")]
        if not all(isfinite(float(v)) for v in numeric):
            raise ValueError("Account snapshot contains non-finite numeric values")
        safe_snapshot = dict(snapshot)
        safe_snapshot.pop("login", None)
        with self._connect() as db:
            cur = db.execute("""
                INSERT OR IGNORE INTO account_snapshots
                (event_key, observed_at_utc, terminal, account_id, broker, server,
                 currency, is_demo, balance, equity, free_margin, leverage,
                 terminal_ping_ms, bridge_rtt_ms, jitter_ms, heartbeat_age_ms,
                 connection_state, raw_json)
                VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)
            """, (event_key, observed, terminal, account_id,
                  str(snapshot.get("broker_company", "unknown")), server,
                  str(snapshot.get("currency", "unknown")), int(bool(snapshot.get("is_demo"))),
                  float(snapshot.get("balance", 0)), float(snapshot.get("equity", 0)),
                  float(snapshot.get("free_margin", 0)), int(snapshot.get("leverage", 0)),
                  latency.get("terminal_ping_ms"), latency.get("bridge_rtt_ms"),
                  latency.get("jitter_ms"), latency.get("heartbeat_age_ms"),
                  str(latency.get("state", "unknown")), self._json(safe_snapshot)))
            return cur.rowcount == 1

    def record_closed_trade(self, trade: dict) -> bool:
        required = ("terminal", "server", "login", "broker_company", "currency",
                    "ticket", "instrument", "closed_at_utc", "gross_pnl")
        if any(trade.get(k) in (None, "") for k in required):
            raise ValueError("Closed-trade telemetry is missing required fields")
        terminal, server, login = str(trade["terminal"]), str(trade["server"]), str(trade["login"])
        account_id = stable_account_id(terminal, server, login)
        ticket = str(trade["ticket"])
        event_key = hashlib.sha256(f"{terminal}|{account_id}|{ticket}".encode()).hexdigest()
        # Broker-reported commission/swap/fee values are signed P&L components.
        # Convert to cost convention expected by ClosedTrade (costs are subtracted).
        commission_cost = -float(trade.get("commission", 0.0))
        swap_cost = -float(trade.get("swap", 0.0))
        funding_cost = -float(trade.get("funding", 0.0))
        numeric = [trade["gross_pnl"], trade.get("volume", 0.0), commission_cost, swap_cost, funding_cost]
        if not all(isfinite(float(v)) for v in numeric) or float(trade.get("volume", 0.0)) < 0:
            raise ValueError("Closed-trade telemetry contains invalid numeric values")
        spread = trade.get("spread_cost")
        slippage = trade.get("slippage_cost")
        if any(v is not None and not isfinite(float(v)) for v in (spread, slippage)):
            raise ValueError("Closed-trade telemetry contains invalid spread/slippage")
        costs_complete = bool(trade.get("costs_complete", False))
        strategy_id = str(trade.get("strategy_id") or "unattributed")
        attribution = "attributed" if strategy_id != "unattributed" else "unattributed"
        safe_trade = dict(trade)
        safe_trade.pop("login", None)
        with self._connect() as db:
            cur = db.execute("""
                INSERT OR IGNORE INTO closed_trades
                (event_key, observed_at_utc, terminal, account_id, broker, server,
                 currency, trade_ticket, position_id, instrument, direction,
                 opened_at_utc, closed_at_utc, volume, gross_pnl, commission_cost,
                 swap_cost, funding_cost, spread_cost, slippage_cost, costs_complete,
                 strategy_id, attribution_status, source, raw_json)
                VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)
            """, (event_key, utc_now(), terminal, account_id,
                  str(trade["broker_company"]), server, str(trade["currency"]),
                  ticket, str(trade.get("position_id") or ""), str(trade["instrument"]),
                  str(trade.get("direction", "unknown")),
                  trade.get("opened_at_utc"), str(trade["closed_at_utc"]),
                  float(trade.get("volume", 0)), float(trade["gross_pnl"]),
                  commission_cost, swap_cost, funding_cost,
                  float(spread) if spread is not None else None,
                  float(slippage) if slippage is not None else None,
                  int(costs_complete), strategy_id, attribution,
                  str(trade.get("source", terminal)), self._json(safe_trade)))
            return cur.rowcount == 1

    def record_mt5_episode_review(self, account_id: str, currency: str, review: dict) -> bool:
        """Persist immutable, account-scoped evidence when the input changes."""
        if not re.fullmatch(r"acct-[a-f0-9]{24}",account_id) or not _known_currency(currency):
            raise ValueError("Invalid episode review scope")
        digest=review["input_sha256"]
        if not re.fullmatch(r"[a-f0-9]{64}",digest) or review["execution_authorized"] is not False:
            raise ValueError("Invalid episode review")
        raw=json.dumps(review,sort_keys=True,separators=(",",":"),allow_nan=False)
        with self._connect() as db:
            db.execute("BEGIN IMMEDIATE")
            previous=db.execute("SELECT input_digest FROM mt5_episode_reviews WHERE account_id=? AND currency=? ORDER BY id DESC LIMIT 1",(account_id,currency)).fetchone()
            if previous and previous[0]==digest:
                return False
            db.execute("INSERT INTO mt5_episode_reviews(account_id,currency,input_digest,history_end_utc,review_json) VALUES(?,?,?,?,?)",
                       (account_id,currency,digest,review["history_window_end_utc"],raw))
            return True

    @staticmethod
    def _episode_projection(row):
        if row is None:return None
        data=json.loads(row[0])
        keys=("skill_id","rule_version","status","history_window_start_utc","history_window_end_utc","input_sha256",
              "reported_rows","duplicate_deals","invalid_trading_deals","nontrade_records","unmatched_positions",
              "open_episodes","closed_episodes","scored_episodes","incomplete_closed_episodes","metrics",
              "account_history_completeness_verified","strategy_attribution_verified","execution_authorized")
        public={k:data[k] for k in keys}
        if public["metrics"] is not None:
            metric_keys=("episode_count","wins","losses","breakeven","win_rate","net_pnl","gross_pnl",
                         "reported_costs","expectancy","profit_factor","profit_factor_status")
            public["metrics"]={k:public["metrics"][k] for k in metric_keys}
        return public

    def record_spot_epoch_fixture(self, fixture_id: str, observation: dict) -> dict:
        """Append a scoped synthetic reset observation to existing audit events.

        Never write to broker closed trades, actual account snapshots or the
        independently enforced risk ledger. Replay under one writer transaction.
        """
        from . import sandbox_epochs as se
        scope=se.component(fixture_id);normalized=se.normalize(observation)
        with self._connect() as db:
            db.execute("BEGIN IMMEDIATE")
            records=se.read_events(db,scope)
            current=se.replay(scope,records)
            # Exact old observation replay is idempotent even across a reset.
            if any(body["observation"]==normalized for _,body in records):return current
            if len(records)>=se.MAX_OBSERVATIONS:raise ValueError("fixture observation limit exceeded")
            body=se.receipt(scope,current["last_receipt_id"],normalized);ident=paper.digest(body)
            result=se.replay(scope,[*records,(ident,body)])
            db.execute("""INSERT INTO operational_events
                (event_key,observed_at_utc,source,component,event_type,severity,detail,raw_json)
                VALUES(?,?,?,?,?,?,?,?)""",(ident,normalized["observed_at_utc"],se.SOURCE,scope,se.EVENT,
                "warning" if result["status"]=="continuity_unknown" else "info",
                "Synthetic sandbox epoch reconciliation only",paper.canonical(body)))
            return result

    def spot_epoch_fixture_review(self, fixture_id: str) -> dict:
        from . import sandbox_epochs as se
        scope=se.component(fixture_id)
        with self._connect() as db:
            db.execute("BEGIN")
            return se.replay(scope,se.read_events(db,scope))

    def record_operational_event(self, *, source: str, component: str,
                                 event_type: str, severity: str = "info",
                                 detail: str = "", metric_name: str | None = None,
                                 metric_value: float | None = None,
                                 unit: str | None = None,
                                 event_key: str | None = None,
                                 observed_at_utc: str | None = None,
                                 raw: dict | None = None) -> bool:
        observed = observed_at_utc or utc_now()
        key = event_key or hashlib.sha256(
            f"{source}|{component}|{event_type}|{observed}|{detail}".encode()
        ).hexdigest()
        with self._connect() as db:
            cur = db.execute("""
                INSERT OR IGNORE INTO operational_events
                (event_key, observed_at_utc, source, component, event_type,
                 severity, metric_name, metric_value, unit, detail, raw_json)
                VALUES (?,?,?,?,?,?,?,?,?,?,?)
            """, (key, observed, source, component, event_type, severity,
                  metric_name, metric_value, unit, detail, self._json(raw or {})))
            return cur.rowcount == 1

    def closed_trades(self, *, account_id: str | None = None,
                      strategy_id: str | None = None,
                      since_utc: str | None = None) -> list[ClosedTrade]:
        clauses, args = [], []
        if account_id:
            clauses.append("account_id=?"); args.append(account_id)
        if strategy_id:
            clauses.append("strategy_id=?"); args.append(strategy_id)
        if since_utc:
            clauses.append("closed_at_utc>=?"); args.append(since_utc)
        where = (" WHERE " + " AND ".join(clauses)) if clauses else ""
        with self._connect() as db:
            rows = db.execute("SELECT * FROM closed_trades" + where +
                              " ORDER BY closed_at_utc, id", args).fetchall()
        return self._rows_to_trades(rows)

    @staticmethod
    def _rows_to_trades(rows):
        return [ClosedTrade(
            pnl_gross=row["gross_pnl"], commission=row["commission_cost"],
            swap=row["swap_cost"], funding=row["funding_cost"],
            spread_cost=row["spread_cost"] or 0.0,
            slippage=row["slippage_cost"] or 0.0,
            strategy_id=row["strategy_id"], account_id=row["account_id"],
        ) for row in rows]

    def summary(self) -> dict:
        with self._connect() as db:
            trade_count = db.execute("SELECT COUNT(*) FROM closed_trades").fetchone()[0]
            account_count = db.execute("SELECT COUNT(*) FROM (SELECT account_id FROM account_snapshots UNION SELECT account_id FROM closed_trades)").fetchone()[0]
            snapshot_count = db.execute("SELECT COUNT(*) FROM account_snapshots").fetchone()[0]
            ops_count = db.execute("SELECT COUNT(*) FROM operational_events").fetchone()[0]
            unattrib = db.execute("SELECT COUNT(*) FROM closed_trades WHERE attribution_status='unattributed'").fetchone()[0]
            unknown_costs = db.execute("SELECT COUNT(*) FROM closed_trades WHERE costs_complete=0").fetchone()[0]
            latest = db.execute("SELECT observed_at_utc, terminal, connection_state FROM account_snapshots ORDER BY id DESC LIMIT 1").fetchone()
        result = {
            "account_count": account_count, "account_snapshots": snapshot_count,
            "closed_trades": trade_count, "unattributed_trades": unattrib,
            "trades_with_incomplete_costs": unknown_costs,
            "net_pnl_status": "PARTIAL_COSTS_NOT_FINAL" if unknown_costs else ("COMPLETE_REPORTED_COMPONENTS" if trade_count else "NO_TRADE_DATA"),
            "operational_events": ops_count,
            "latest_snapshot": dict(latest) if latest else None,
            "latest_account_id": self.latest_account_id(),
            "data_status": "NO_BROKER_DATA_YET" if snapshot_count == 0 and trade_count == 0 else "OBSERVED_DATA",
        }
        return result

    def account_options(self) -> dict:
        """Bounded, identity-redacted account choices from persisted telemetry.

        Includes accounts with closing-deal records but no account snapshot.
        Currency differences remain visible; no broker login/server is exposed.
        """
        with self._connect() as db:
            db.execute("BEGIN")
            count = db.execute("SELECT COUNT(*) FROM (SELECT account_id FROM account_snapshots "
                               "UNION SELECT account_id FROM closed_trades)").fetchone()[0]
            rows = db.execute("""
                WITH observations AS (
                    SELECT account_id, observed_at_utc, 0 AS closed_record FROM account_snapshots
                    UNION ALL
                    SELECT account_id, observed_at_utc, 1 AS closed_record FROM closed_trades
                )
                SELECT account_id, SUM(closed_record) AS closed_records, MAX(observed_at_utc) AS last_observed_at
                FROM observations GROUP BY account_id
                ORDER BY MAX(observed_at_utc) DESC, account_id LIMIT 100
                """).fetchall()
            accounts = []
            for row in rows:
                account_id = row["account_id"]
                currencies = db.execute(
                    "SELECT currency FROM account_snapshots WHERE account_id=? "
                    "UNION SELECT currency FROM closed_trades WHERE account_id=? ORDER BY currency",
                    (account_id, account_id),
                ).fetchall()
                currency_values = {str(r[0]) for r in currencies}
                platforms = db.execute(
                    "SELECT terminal FROM account_snapshots WHERE account_id=? "
                    "UNION SELECT terminal FROM closed_trades WHERE account_id=?",
                    (account_id, account_id),
                ).fetchall()
                platform_values = {str(r[0]).upper() for r in platforms}
                try:
                    observed = datetime.fromisoformat(row["last_observed_at"])
                    last_observed = observed.astimezone(timezone.utc).isoformat() if observed.tzinfo else None
                except (TypeError, ValueError, OverflowError):
                    last_observed = None
                accounts.append({"account_id": account_id,
                                 "currencies": sorted({v if _known_currency(v) else "UNKNOWN" for v in currency_values}),
                                 "platforms": sorted({v if v in ("MT4","MT5") else "UNKNOWN" for v in platform_values}),
                                 "closed_records": row["closed_records"],
                                 "last_observed_utc": last_observed})
        return {"account_count": count, "accounts": accounts}

    def performance_for_account(self, account_id: str, starting_equity: float,
                                strategy_id: str | None = None) -> dict:
        validate_starting_equity(starting_equity)
        if not isinstance(account_id, str) or not account_id.strip():
            raise ValueError("account_id is required")
        with self._connect() as db:
            # All counts, currencies and trade values come from one read snapshot.
            db.execute("BEGIN")
            rows = db.execute(
                "SELECT currency FROM closed_trades WHERE account_id=? "
                "UNION SELECT currency FROM account_snapshots WHERE account_id=?",
                (account_id, account_id),
            ).fetchall()
            if not rows:
                raise LookupError("Account telemetry not found")
            query = "SELECT * FROM closed_trades WHERE account_id=?"
            args = [account_id]
            if strategy_id:
                query += " AND strategy_id=?"
                args.append(strategy_id)
            scoped = db.execute(query + " ORDER BY closed_at_utc, id", args).fetchall()
            episode=None
            # Reconstructed episodes are an account-level observed subset,
            # never evidence of an existing strategy-tag selection.
            if strategy_id is None and len(rows)==1:
                episode=self._episode_projection(db.execute(
                    "SELECT review_json FROM mt5_episode_reviews WHERE account_id=? AND currency=? ORDER BY id DESC LIMIT 1",
                    (account_id,str(rows[0][0]))).fetchone())
        currencies = {str(row[0]) for row in rows}
        if len(currencies) > 1:
            raise ValueError("Account history contains multiple currencies; refusing mixed-currency metrics")
        currency = next(iter(currencies), None)
        if not currency or not _known_currency(currency):
            raise ValueError("Account currency unavailable")
        # Preserve time direction even if existing imported records used an
        # offset rather than UTC. Do not compute a drawdown from ambiguous time.
        timed = sorted(((_reported_close_time(row), row) for row in scoped),
                       key=lambda item: (item[0], item[1]["id"]))
        scoped = [row for _, row in timed]
        trades = self._rows_to_trades(scoped)
        incomplete = sum(not row["costs_complete"] for row in scoped)
        return {
            "account_id": account_id,
            "strategy_id": strategy_id or "all",
            "currency": currency,
            "starting_equity": float(starting_equity),
            "starting_equity_source": "CALLER_SUPPLIED_UNVERIFIED",
            "evidence_basis": "PERSISTED_BROKER_CLOSED_RECORDS",
            "episode_review": episode,
            "history_first_close_utc": timed[0][0].isoformat() if timed else None,
            "history_last_close_utc": timed[-1][0].isoformat() if timed else None,
            "unattributed_closed_records": sum(row["attribution_status"] == "unattributed" for row in scoped),
            "reported_tag_closed_records": sum(row["attribution_status"] == "attributed" for row in scoped),
            "strategy_attribution_verified": False,
            "execution_authorized": False,
            "performance": asdict(performance_metrics(trades, starting_equity)),
            "trades_with_incomplete_costs": incomplete,
            "net_pnl_status": "PARTIAL_COSTS_NOT_FINAL" if incomplete else ("COMPLETE_REPORTED_COMPONENTS" if trades else "NO_TRADE_DATA"),
        }

    def latest_account_id(self) -> str | None:
        with self._connect() as db:
            row = db.execute("SELECT account_id FROM account_snapshots ORDER BY id DESC LIMIT 1").fetchone()
            return str(row[0]) if row else None
