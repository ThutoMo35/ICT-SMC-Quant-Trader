"""Separate BTCUSDT M15 observation and hypothetical outcome ledger; never places orders.

The caller supplies the public candle response and its receipt clock.
Provider identity and that clock are local caller assertions, not an
exchange attestation. Production issuance takes the actual local UTC clock;
fixture mode is isolated and cannot generate prospective receipts. Settlement
requires a confirmed issuance and exactly four completed public candles.
"""
from __future__ import annotations

from collections.abc import Callable
from contextlib import contextmanager
from dataclasses import asdict
from datetime import datetime, timezone
from hashlib import sha256
import inspect
import json
from math import isfinite, log
from pathlib import Path
import re
import sqlite3
import time

from . import contracts, historical_data, scanner
from .historical_data import parse_binance_usdm_klines

PROTOCOL = "issue28-python-m15-issuance-v1"
LIVE_COHORT = "issue28-python-btcusdt-m15-v1"
FIXTURE_COHORT = "issue28-python-btcusdt-m15-fixture-v1"
LIVE_DB = "issue28-python-v1.sqlite3"
FIXTURE_DB = "issue28-python-v1-fixture.sqlite3"
SCANNER_SHA256 = "59d873dadce4fce84df509e770e9e1a80ef55bbe740da2875cccf4cf772eee5c"
PERIOD = 900_000
AVAILABILITY_MS = 1000
MAX_TRANSPORT_AGE_MS = 15_000
APP_ID = 0x49533238
MAX_RECORDS = 10_000


def _canonical(value):
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False, allow_nan=False)


def _digest(value):
    return sha256(_canonical(value).encode("utf-8")).hexdigest()


def observation_digest(body):
    return _digest({k:v for k,v in body.items() if k != "receipt_id"})


def _clock_ms():
    return time.time_ns() // 1_000_000


def _stamp(ms):
    if type(ms) is not int or not 0 < ms < 4_102_444_800_000:
        raise ValueError("invalid UTC millisecond clock")
    seconds, millis = divmod(ms, 1000)
    return datetime.fromtimestamp(seconds, timezone.utc).replace(microsecond=millis*1000)


def _source_sha256(path):
    return sha256(Path(path).read_bytes().replace(b"\r\n",b"\n")).hexdigest()


def _scanner_identity():
    digest = _source_sha256(inspect.getsourcefile(scanner))
    if digest != SCANNER_SHA256:
        raise ValueError("frozen scanner source mismatch")
    return digest


def _int_field(value):
    if type(value) is int:
        return value
    if isinstance(value, str) and re.fullmatch(r"[0-9]{1,16}", value):
        return int(value)
    raise ValueError("non-integral kline field")


def _latest_expected(now_ms):
    # Candle is eligible only after close + 1ms + assumed 1000ms availability.
    return ((now_ms-AVAILABILITY_MS)//PERIOD-1)*PERIOD


def _check_fresh(received, now, latest):
    _stamp(now)
    if not received <= now <= received+MAX_TRANSPORT_AGE_MS:
        raise ValueError("stale or future transport receipt")
    if latest != _latest_expected(now):
        raise ValueError("latest eligible completed candle unavailable")


def _candidate_summary(c):
    return {"setup_id":c.setup_id,"setup_type":c.setup_type,"direction":c.direction,
            "evidence_score":c.evidence_score,"detected_at":c.detected_at.isoformat()}


def _input(envelope, now, *, scan_latest=True):
    if (not isinstance(envelope,dict) or set(envelope)!={"symbol","venue","interval","received_ms","rows"}
            or envelope["symbol"]!="BTCUSDT" or envelope["venue"]!="BINANCE_FUTURES_USDM"
            or envelope["interval"]!="15m"):
        raise ValueError("wrong or malformed public candle envelope")
    received=envelope["received_ms"]
    _stamp(received);_stamp(now)
    if not received<=now<=received+MAX_TRANSPORT_AGE_MS:
        raise ValueError("stale or future transport receipt")
    rows=envelope["rows"]
    if not isinstance(rows,list) or len(rows)!=100:
        raise ValueError("exact 100-row public response required")
    previous=None
    for row in rows:
        if not isinstance(row,list) or len(row)!=12:
            raise ValueError("invalid kline row width")
        for value in row:
            if (type(value) not in (str,int,float) or
                    (isinstance(value,str) and len(value)>80) or
                    (type(value) is int and abs(value)>2**63-1) or
                    (type(value) is float and not isfinite(value))):
                raise ValueError("invalid kline scalar")
        first,close,count=(_int_field(row[i]) for i in (0,6,8))
        _stamp(first);_stamp(close)
        if (first%PERIOD or close!=first+PERIOD-1 or count<0 or
                first>received//PERIOD*PERIOD or (previous is not None and first!=previous+PERIOD)):
            raise ValueError("unaligned, future, duplicate or non-contiguous raw candle")
        try:
            if any(not isfinite(float(v)) or float(v)<=0 for v in row[1:5]):
                raise ValueError("nonpositive or invalid price")
        except (TypeError,ValueError,OverflowError):
            raise ValueError("nonpositive or invalid price") from None
        previous=first
    batch=parse_binance_usdm_klines(rows,symbol="BTCUSDT",interval="15m",
                                   retrieved_at=_stamp(received),require_contiguous=True)
    latest=int(batch.bars[-1].timestamp.timestamp()*1000)
    _check_fresh(received,now,latest)
    if not 98<=len(batch.bars)<=100:
        raise ValueError("insufficient closed input rows")
    closed_rows=[[str(v) for v in row] for row in rows[:len(batch.bars)]]
    c=([c for c in scanner.scan_bars(batch.bars) if c.detected_at==batch.bars[-1].timestamp]
       if scan_latest else [])
    c.sort(key=lambda x:(-x.evidence_score,x.setup_type,x.direction,x.setup_id))
    return received,latest,closed_rows,batch.content_sha256,_digest(envelope),[_candidate_summary(x) for x in c]


def _validate_observation(row):
    try:
        body=json.loads(row["body"])
        if (body["receipt_id"]!=observation_digest(body) or body["receipt_id"]!=row["id"]
                or body["latest_open_ms"]!=row["candle"] or body["observed_ms"]!=row["observed"]
                or body["entry_open_ms"]!=row["entry"] or body["protocol"]!=PROTOCOL
                or body["order_authority"] is not False or type(body["actual_fills"]) is not int or body["actual_fills"]!=0
                or body["closed_rows_sha256"]!=_digest(body["closed_rows"])
                or body["evidence_score_is_probability"] is not False
                or body["decision"] not in ("no_signal","prior_candidate_pending","candidate_prepared")
                or (row["entry"] is not None) != (body["decision"]=="candidate_prepared")
                or (body["selected"] is None) != (body["decision"]=="no_signal")
                or (row["entry"] is not None and row["entry"]!=(row["observed"]//PERIOD+1)*PERIOD)
                or body["exit_close_ms"]!=(row["entry"]+4*PERIOD-1 if row["entry"] is not None else None)):
            raise ValueError("observation integrity mismatch")
        return body
    except (ValueError,KeyError,TypeError,IndexError):
        raise ValueError("observation integrity mismatch") from None


def _validate_confirmation(row, body):
    try:
        ack=json.loads(row["body"])
        expected="missed_clock_regression" if ack["commit_seen_ms"]<body["observed_ms"] else (
            "confirmed" if ack["commit_seen_ms"]<body["entry_open_ms"] else "missed_commit_deadline")
        if (ack["confirmation_id"]!=_digest({k:v for k,v in ack.items() if k!="confirmation_id"})
                or ack["observation_id"]!=body["receipt_id"] or ack["status"]!=expected
                or row["observation_id"]!=body["receipt_id"] or row["status"]!=expected
                or ack["order_authority"] is not False):
            raise ValueError("confirmation integrity mismatch")
        _stamp(ack["commit_seen_ms"])
        return ack
    except (ValueError,KeyError,TypeError,IndexError):
        raise ValueError("confirmation integrity mismatch") from None


def _versions():
    return {"parser":_source_sha256(inspect.getsourcefile(historical_data)),
            "contracts":_source_sha256(inspect.getsourcefile(contracts)),
            "issuance":_source_sha256(__file__)}


def _check_overlap(rows, evidence):
    incoming={r[0]:r for r in rows}
    for rec in evidence:
        for stored in (rec["observation"],rec.get("outcome")):
            if stored is not None and any(r[0] in incoming and incoming[r[0]]!=r for r in stored["closed_rows"]):
                raise ValueError("conflicting overlapping closed candle")


def _score_four(body, rows):
    entry=body["entry_open_ms"]
    indexed={_int_field(r[0]):r for r in rows}
    four=[indexed.get(entry+i*PERIOD) for i in range(4)]
    if any(r is None for r in four):
        raise ValueError("missing exact four completed entry/exit candles")
    if any(_int_field(r[6])!=entry+(i+1)*PERIOD-1 for i,r in enumerate(four)):
        raise ValueError("invalid settlement candle close")
    p0,p1=float(four[0][1]),float(four[-1][4])
    if not all(isfinite(v) and v>0 for v in (p0,p1)):
        raise ValueError("invalid settlement prices")
    direction=body["selected"]["direction"]
    if direction not in ("bullish","bearish"):
        raise ValueError("invalid settlement direction")
    gross=(1 if direction=="bullish" else -1)*(log(p1)-log(p0))*10000
    if not isfinite(gross):
        raise ValueError("nonfinite settlement score")
    return {"scored_rows":four,"entry_price":p0,"exit_price":p1,"gross_log_bps":gross,
            "net_log_bps":{str(cost):gross-cost for cost in (0,6,12)}}


def _no_score():
    return {"scored_rows":[],"entry_price":None,"exit_price":None,
            "gross_log_bps":None,"net_log_bps":None}


def _validate_outcome(row, body, ack):
    try:
        out=json.loads(row["body"])
        if (out["outcome_id"]!=_digest({k:v for k,v in out.items() if k!="outcome_id"})
                or out["observation_id"]!=body["receipt_id"]
                or row["observation_id"]!=body["receipt_id"]
                or out["status"]!=row["status"] or out["protocol"]!=PROTOCOL
                or out["cohort"]!=body["cohort"] or out["prospective"] is not body["prospective"]
                or out["entry_open_ms"]!=body["entry_open_ms"] or out["exit_close_ms"]!=body["exit_close_ms"]
                or out["order_authority"] is not False or type(out["actual_fills"]) is not int or out["actual_fills"]!=0
                or out["closed_rows_sha256"]!=_digest(out["closed_rows"])
                or out["supporting_source_sha256"]!=body["supporting_source_sha256"]
                or body["entry_open_ms"] is None):
            raise ValueError("outcome integrity mismatch")
        received,reviewed,latest=out["caller_received_ms"],out["reviewed_ms"],out["latest_open_ms"]
        _stamp(received);_check_fresh(received,reviewed,latest)
        rows=out["closed_rows"]
        stamps=[_int_field(r[0]) for r in rows]
        if (not 98<=len(rows)<=100 or stamps[-1]!=latest
                or any(b-a!=PERIOD for a,b in zip(stamps,stamps[1:]))
                or any(_int_field(r[6])!=t+PERIOD-1 for t,r in zip(stamps,rows))
                or reviewed<body["observed_ms"]):
            raise ValueError("outcome integrity mismatch")
        _check_overlap(rows,[{"observation":body}])
        if out["status"]=="missed_unconfirmed":
            if ack is not None or out["confirmation_id"] is not None or reviewed<body["entry_open_ms"]:
                raise ValueError("outcome integrity mismatch")
            expected=_no_score()
        else:
            if (ack is None or ack["status"]!="confirmed" or out["confirmation_id"]!=ack["confirmation_id"]
                    or ack["commit_seen_ms"]>=body["entry_open_ms"]
                    or received<body["exit_close_ms"]+1+AVAILABILITY_MS
                    or latest<body["entry_open_ms"]+3*PERIOD):
                raise ValueError("outcome integrity mismatch")
            if out["status"]=="scored":
                expected=_score_four(body,rows)
            elif out["status"]=="missed_outcome_window" and stamps[0]>body["entry_open_ms"]:
                expected=_no_score()
            else:
                raise ValueError("outcome integrity mismatch")
        if any(out[k]!=v for k,v in expected.items()):
            raise ValueError("outcome integrity mismatch")
        return out
    except (ValueError,KeyError,TypeError,IndexError,OverflowError):
        raise ValueError("outcome integrity mismatch") from None


class Issue28Ledger:
    """Dedicated append-only local SQLite ledger; no link to other cohorts."""
    def __init__(self,path,*,fixture=False,read_only=False):
        if type(fixture) is not bool or type(read_only) is not bool:
            raise ValueError("invalid fixture or read-only mode")
        self.fixture=fixture
        self.read_only=read_only
        self.cohort=FIXTURE_COHORT if fixture else LIVE_COHORT
        path=Path(path).expanduser().absolute()
        if (path.name!=(FIXTURE_DB if fixture else LIVE_DB) or path.resolve()!=path
                or not path.parent.is_dir()):
            raise ValueError("dedicated issue28 database path required")
        self.path=path
        if read_only:
            if not path.is_file():
                raise ValueError("existing issue28 database required")
            with self._transaction(read_only=True) as db:
                app=db.execute("PRAGMA application_id").fetchone()[0]
                schema=db.execute("PRAGMA user_version").fetchone()[0]
                objects={r[0] for r in db.execute("SELECT name FROM sqlite_master WHERE name NOT LIKE 'sqlite_%'")}
                tables={"cohort","observations","confirmations","outcomes"}
                triggers={f"{table}_no_{op}" for table in tables for op in ("update","delete")}
                if (app!=APP_ID or schema!=1 or not (tables|triggers)<=objects
                        or [r[0] for r in db.execute("SELECT name FROM cohort")]!=[self.cohort]):
                    raise ValueError("unrecognized or damaged issue28 read-only cohort")
            return
        with self._transaction() as db:
            app=db.execute("PRAGMA application_id").fetchone()[0]
            objects={r[0] for r in db.execute("SELECT name FROM sqlite_master WHERE name NOT LIKE 'sqlite_%'")}
            if app==0 and not objects:
                db.execute(f"PRAGMA application_id={APP_ID}")
                db.execute("CREATE TABLE cohort (name TEXT PRIMARY KEY)")
                db.execute("INSERT INTO cohort VALUES (?)",(self.cohort,))
                db.execute("CREATE TABLE observations (id TEXT PRIMARY KEY,candle INTEGER UNIQUE NOT NULL,observed INTEGER NOT NULL,entry INTEGER,body TEXT NOT NULL)")
                db.execute("CREATE TABLE confirmations (observation_id TEXT PRIMARY KEY REFERENCES observations(id),status TEXT NOT NULL,body TEXT NOT NULL)")
                for table in ("cohort","observations","confirmations"):
                    for operation in ("UPDATE","DELETE"):
                        db.execute(f"CREATE TRIGGER {table}_no_{operation.lower()} BEFORE {operation} ON {table} BEGIN SELECT RAISE(ABORT,'immutable issue28 receipt'); END")
            elif app!=APP_ID or not {"cohort","observations","confirmations"}<=objects:
                raise ValueError("unrecognized database; dedicated cohort only")
            if [r[0] for r in db.execute("SELECT name FROM cohort")]!=[self.cohort]:
                raise ValueError("unrecognized database cohort")
            schema=db.execute("PRAGMA user_version").fetchone()[0]
            if schema==0 and "outcomes" not in objects:
                # F84 had no scoring table; migrate once in this transaction.
                # A missing table after this marker must never be recreated.
                db.execute("CREATE TABLE outcomes (observation_id TEXT PRIMARY KEY REFERENCES observations(id),status TEXT NOT NULL,body TEXT NOT NULL)")
                for operation in ("UPDATE","DELETE"):
                    db.execute(f"CREATE TRIGGER outcomes_no_{operation.lower()} BEFORE {operation} ON outcomes BEGIN SELECT RAISE(ABORT,'immutable issue28 receipt'); END")
                db.execute("PRAGMA user_version=1")
            elif schema!=1 or not {"outcomes","outcomes_no_update","outcomes_no_delete"}<=objects:
                raise ValueError("unrecognized or damaged issue28 settlement schema")

    @contextmanager
    def _transaction(self, *, read_only=False):
        if self.read_only and not read_only:
            raise ValueError("read-only issue28 ledger cannot write")
        db=sqlite3.connect(self.path.as_uri()+"?mode=ro" if read_only else self.path,
                           uri=read_only,timeout=5,isolation_level=None)
        try:
            db.row_factory=sqlite3.Row
            db.execute("PRAGMA synchronous=FULL")
            db.execute("PRAGMA foreign_keys=ON")
            if read_only:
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

    def _records(self,db):
        rows=db.execute("SELECT * FROM observations ORDER BY candle LIMIT ?",(MAX_RECORDS+1,)).fetchall()
        if len(rows)>MAX_RECORDS:
            raise ValueError("issue28 observation limit reached")
        result=[]
        for row in rows:
            body=_validate_observation(row)
            if body["cohort"]!=self.cohort or body["prospective"] is not (not self.fixture):
                raise ValueError("observation integrity cohort mismatch")
            confirmation=db.execute("SELECT * FROM confirmations WHERE observation_id=?",(row["id"],)).fetchone()
            ack=_validate_confirmation(confirmation,body) if confirmation is not None else None
            if body["entry_open_ms"] is None and ack is not None:
                raise ValueError("confirmation integrity for noncandidate")
            status=ack["status"] if ack else ("unconfirmed" if body["entry_open_ms"] is not None else body["decision"])
            record={"status":status,"observation":body,"confirmation":ack,"order_authority":False}
            outcome=db.execute("SELECT * FROM outcomes WHERE observation_id=?",(row["id"],)).fetchone()
            if outcome is not None:
                out=_validate_outcome(outcome,body,ack)
                record.update(status=out["status"],outcome=out)
            result.append(record)
        return result

    def records(self):
        with self._transaction(read_only=True) as db:
            return self._records(db)

    def observe(self,envelope):
        if self.fixture:
            raise ValueError("fixture ledger cannot use real observation clock")
        return self._observe(envelope,_clock_ms)

    def _observe_fixture(self,envelope,clock:Callable[[],int]):
        if not self.fixture:
            raise ValueError("fixture clock prohibited for prospective ledger")
        return self._observe(envelope,clock)

    def _observe(self,envelope,clock):
        scanner_hash=_scanner_identity()
        versions = _versions()
        config=asdict(scanner.ScannerConfig())
        started=clock()
        received,latest,rows,raw_rows_sha,envelope_sha,candidates=_input(envelope,started)
        with self._transaction() as db:
            observed=clock()
            if observed<started:
                raise ValueError("observation clock regressed")
            _check_fresh(received,observed,latest)
            prior=self._records(db)
            if prior:
                old=prior[-1]["observation"]
                if old["supporting_source_sha256"]!=versions or old["scanner_config"]!=config:
                    raise ValueError("issue28 cohort source version changed")
                _check_overlap(rows,prior)
                if any(x.get("outcome",{}).get("reviewed_ms",0)>observed for x in prior):
                    raise ValueError("observation clock predates recorded outcome")
                if latest<old["latest_open_ms"] or observed<old["observed_ms"]:
                    raise ValueError("out-of-order observation")
                if latest==old["latest_open_ms"]:
                    return {"status":"duplicate_candle","receipt_id":old["receipt_id"],"order_authority":False}
            if len(prior)>=MAX_RECORDS:
                raise ValueError("issue28 observation limit reached")
            selected=candidates[0] if candidates else None
            pending=any(x["status"] in ("confirmed","unconfirmed") for x in prior)
            decision="no_signal" if selected is None else "prior_candidate_pending" if pending else "candidate_prepared"
            entry=(observed//PERIOD+1)*PERIOD if decision=="candidate_prepared" else None
            body={"protocol":PROTOCOL,"cohort":self.cohort,"prospective":not self.fixture,
                  "source":"BINANCE_USDM_REST_KLINES","symbol":"BTCUSDT","venue":"BINANCE_FUTURES_USDM","interval":"15m",
                  "provider_receipt_attested":False,"caller_received_ms":received,"observed_ms":observed,
                  "assumed_availability":"close_plus_1ms_plus_1000ms","latest_open_ms":latest,
                  "envelope_sha256":envelope_sha,"raw_rows_sha256":raw_rows_sha,"closed_rows":rows,
                  "closed_rows_sha256":_digest(rows),"scanner_sha256":scanner_hash,"rule_version":"deterministic-v1",
                  "scanner_config":config,"supporting_source_sha256":versions,
                  "candidates":candidates,"selected":selected,"evidence_score_is_probability":False,
                  "decision":decision,"entry_open_ms":entry,
                  "exit_close_ms":entry+4*PERIOD-1 if entry is not None else None,
                  "cost_bps":[0,6,12],"order_authority":False,"actual_fills":0}
            body["receipt_id"]=observation_digest(body)
            db.execute("INSERT INTO observations VALUES (?,?,?,?,?)",
                       (body["receipt_id"],latest,observed,entry,_canonical(body)))
        # The plan and exact entry boundary are already durable. The only
        # confirmation timestamp is sampled in this process AFTER its commit.
        # A crash here leaves an unconfirmed observation that cannot be
        # scored or replaced on restart. Settlement is a separate milestone.
        if entry is None:
            return {"status":decision,"observation":body,"confirmation":None,"order_authority":False}
        commit_seen=clock()
        _stamp(commit_seen)
        status="missed_clock_regression" if commit_seen<observed else (
            "confirmed" if commit_seen<entry else "missed_commit_deadline")
        ack={"observation_id":body["receipt_id"],"status":status,"commit_seen_ms":commit_seen,
             "order_authority":False}
        ack["confirmation_id"]=_digest(ack)
        with self._transaction() as db:
            already=db.execute("SELECT * FROM outcomes WHERE observation_id=?",(body["receipt_id"],)).fetchone()
            if already is not None:
                out=_validate_outcome(already,body,None)
                return {"status":out["status"],"observation":body,"confirmation":None,
                        "outcome":out,"order_authority":False}
            db.execute("INSERT INTO confirmations VALUES (?,?,?)",
                       (body["receipt_id"],status,_canonical(ack)))
        return {"status":status,"observation":body,"confirmation":ack,"order_authority":False}


    def settle(self,envelope):
        """Record a terminal hypothetical outcome from a fresh public response."""
        if self.fixture:
            raise ValueError("fixture ledger cannot use real settlement clock")
        return self._settle(envelope,_clock_ms)

    def _settle_fixture(self,envelope,clock:Callable[[],int]):
        if not self.fixture:
            raise ValueError("fixture clock prohibited for prospective ledger")
        return self._settle(envelope,clock)

    def _settle(self,envelope,clock):
        _scanner_identity()
        versions=_versions()
        started=clock()
        received,latest,rows,raw_rows_sha,envelope_sha,_=_input(envelope,started,scan_latest=False)
        with self._transaction() as db:
            reviewed=clock()
            if reviewed<started:
                raise ValueError("settlement clock regressed")
            _check_fresh(received,reviewed,latest)
            prior=self._records(db)
            _check_overlap(rows,prior)
            if (any(x["observation"]["observed_ms"]>reviewed for x in prior)
                    or any(x.get("outcome",{}).get("reviewed_ms",0)>reviewed for x in prior)):
                raise ValueError("settlement clock regressed against recorded evidence")
            pending=[x for x in prior if x["status"] in ("confirmed","unconfirmed")]
            if not pending:
                return {"status":"no_pending_candidate","order_authority":False}
            if len(pending)!=1:
                raise ValueError("multiple unresolved candidates")
            record=pending[0]
            body,ack=record["observation"],record["confirmation"]
            if body["supporting_source_sha256"]!=versions:
                raise ValueError("issue28 cohort source version changed")
            entry=body["entry_open_ms"]
            if ack is None:
                if reviewed<entry:
                    return {"status":"not_due","order_authority":False}
                status="missed_unconfirmed"
                scores=_no_score()
            elif received<body["exit_close_ms"]+1+AVAILABILITY_MS or latest<entry+3*PERIOD:
                return {"status":"not_due","order_authority":False}
            elif _int_field(rows[0][0])>entry:
                status="missed_outcome_window"
                scores=_no_score()
            else:
                status="scored"
                scores=_score_four(body,rows)
            out={"protocol":PROTOCOL,"cohort":self.cohort,"prospective":not self.fixture,
                 "observation_id":body["receipt_id"],"confirmation_id":ack["confirmation_id"] if ack else None,
                 "status":status,"entry_open_ms":entry,"exit_close_ms":body["exit_close_ms"],
                 "caller_received_ms":received,"reviewed_ms":reviewed,"latest_open_ms":latest,
                 "envelope_sha256":envelope_sha,"raw_rows_sha256":raw_rows_sha,
                 "closed_rows":rows,"closed_rows_sha256":_digest(rows),
                 "supporting_source_sha256":versions,"provider_receipt_attested":False,
                 "order_authority":False,"actual_fills":0,**scores}
            out["outcome_id"]=_digest(out)
            db.execute("INSERT INTO outcomes VALUES (?,?,?)",(body["receipt_id"],status,_canonical(out)))
        return {**record,"status":status,"outcome":out}
