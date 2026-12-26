"""Canonical SQLite persistence for market bars and immutable research events.

This is a local persistence layer, not an account database or execution service.
"""
from __future__ import annotations

from dataclasses import asdict
from datetime import datetime, timezone
from hashlib import sha256
import json
import sqlite3
from pathlib import Path
from typing import Iterable

from .contracts import MarketBar
from .research_pipeline import ResearchEvent

SCHEMA_VERSION = 3


def _utc_text(value: datetime) -> str:
    if value.tzinfo is None or value.utcoffset() is None or value.utcoffset().total_seconds() != 0:
        raise ValueError("timestamps must be timezone-aware UTC")
    return value.isoformat(timespec="microseconds")


def _canonical(value: object) -> str:
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False)


def _bar_payload(bar: MarketBar) -> dict[str, object]:
    data = asdict(bar)
    data["timestamp"] = _utc_text(bar.timestamp)
    data["received_at"] = _utc_text(bar.received_at)
    return data


def _bar_digest(bar: MarketBar) -> str:
    return sha256(_canonical(_bar_payload(bar)).encode("utf-8")).hexdigest()


class CanonicalStore:
    """Versioned SQLite store with idempotent bars and append-only events."""

    def __init__(self, database: str | Path = "ict_smc_brain.sqlite3") -> None:
        self.database = str(database)
        self._connection = sqlite3.connect(self.database, timeout=10.0)
        self._connection.row_factory = sqlite3.Row
        self._connection.execute("PRAGMA foreign_keys = ON")
        self._connection.execute("PRAGMA busy_timeout = 10000")
        if self.database != ":memory:":
            self._connection.execute("PRAGMA journal_mode = WAL")
        self.migrate()

    def close(self) -> None:
        self._connection.close()

    def __enter__(self) -> "CanonicalStore":
        return self

    def __exit__(self, *_: object) -> None:
        self.close()

    @property
    def schema_version(self) -> int:
        row = self._connection.execute("PRAGMA user_version").fetchone()
        return int(row[0])

    def migrate(self) -> None:
        """Apply each schema migration atomically and refuse unknown future schemas."""
        version = self.schema_version
        if version > SCHEMA_VERSION:
            raise RuntimeError(f"database schema {version} is newer than supported {SCHEMA_VERSION}")
        migrations = {
            1: """
                CREATE TABLE market_bars (
                    instrument TEXT NOT NULL,
                    venue TEXT NOT NULL,
                    timeframe TEXT NOT NULL,
                    event_time TEXT NOT NULL,
                    received_at TEXT NOT NULL,
                    open REAL NOT NULL, high REAL NOT NULL, low REAL NOT NULL,
                    close REAL NOT NULL, volume REAL NOT NULL,
                    volume_type TEXT NOT NULL, is_closed INTEGER NOT NULL,
                    source_id TEXT, content_sha256 TEXT NOT NULL,
                    PRIMARY KEY (instrument, venue, timeframe, event_time)
                );
                CREATE INDEX idx_market_bars_received
                    ON market_bars (venue, received_at);
            """,
            2: """
                CREATE TABLE research_events (
                    event_id TEXT PRIMARY KEY,
                    event_type TEXT NOT NULL,
                    occurred_at TEXT NOT NULL,
                    instrument TEXT NOT NULL,
                    venue TEXT NOT NULL,
                    timeframe TEXT NOT NULL,
                    source_digest TEXT NOT NULL,
                    pipeline_version TEXT NOT NULL,
                    payload_digest TEXT NOT NULL,
                    recorded_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ','now'))
                );
                CREATE INDEX idx_research_events_market_time
                    ON research_events (instrument, venue, timeframe, occurred_at);
                CREATE TRIGGER research_events_no_update
                    BEFORE UPDATE ON research_events
                    BEGIN SELECT RAISE(ABORT, 'research_events are append-only'); END;
                CREATE TRIGGER research_events_no_delete
                    BEFORE DELETE ON research_events
                    BEGIN SELECT RAISE(ABORT, 'research_events are append-only'); END;
            """,
            3: """
                CREATE TABLE graph_nodes (
                    node_id TEXT PRIMARY KEY,
                    node_type TEXT NOT NULL,
                    external_id TEXT,
                    payload_digest TEXT NOT NULL,
                    provenance_digest TEXT NOT NULL,
                    created_at TEXT NOT NULL
                );
                CREATE INDEX idx_graph_nodes_type ON graph_nodes (node_type);
                CREATE TABLE graph_edges (
                    edge_id TEXT PRIMARY KEY,
                    source_node_id TEXT NOT NULL REFERENCES graph_nodes(node_id),
                    target_node_id TEXT NOT NULL REFERENCES graph_nodes(node_id),
                    relation TEXT NOT NULL,
                    event_id TEXT REFERENCES research_events(event_id),
                    created_at TEXT NOT NULL,
                    UNIQUE (source_node_id, target_node_id, relation, event_id)
                );
                CREATE INDEX idx_graph_edges_source ON graph_edges (source_node_id, relation);
                CREATE INDEX idx_graph_edges_target ON graph_edges (target_node_id, relation);
                CREATE TRIGGER graph_nodes_no_update
                    BEFORE UPDATE ON graph_nodes
                    BEGIN SELECT RAISE(ABORT, 'graph_nodes are immutable'); END;
                CREATE TRIGGER graph_nodes_no_delete
                    BEFORE DELETE ON graph_nodes
                    BEGIN SELECT RAISE(ABORT, 'graph_nodes are immutable'); END;
                CREATE TRIGGER graph_edges_no_update
                    BEFORE UPDATE ON graph_edges
                    BEGIN SELECT RAISE(ABORT, 'graph_edges are immutable'); END;
                CREATE TRIGGER graph_edges_no_delete
                    BEFORE DELETE ON graph_edges
                    BEGIN SELECT RAISE(ABORT, 'graph_edges are immutable'); END;
            """,
        }
        for target in range(version + 1, SCHEMA_VERSION + 1):
            script = "BEGIN IMMEDIATE;\n" + migrations[target] + f"\nPRAGMA user_version = {target};\nCOMMIT;"
            self._connection.executescript(script)

    def append_bars(self, bars: Iterable[MarketBar]) -> int:
        """Insert bars; exact repeats are idempotent and conflicting keys fail closed."""
        rows = list(bars)
        if not rows:
            return 0
        prepared = []
        for bar in rows:
            payload = _bar_payload(bar)
            prepared.append((
                bar.instrument, bar.venue, bar.timeframe, payload["timestamp"],
                payload["received_at"], bar.open, bar.high, bar.low, bar.close,
                bar.volume, bar.volume_type, int(bar.is_closed), bar.source_id,
                _bar_digest(bar),
            ))
        inserted = 0
        with self._connection:
            for row in prepared:
                existing = self._connection.execute(
                    """SELECT content_sha256 FROM market_bars
                       WHERE instrument=? AND venue=? AND timeframe=? AND event_time=?""",
                    row[:4],
                ).fetchone()
                if existing:
                    if existing["content_sha256"] != row[-1]:
                        raise ValueError("conflicting bar for existing instrument/venue/timeframe/event_time")
                    continue
                self._connection.execute(
                    """INSERT INTO market_bars (
                        instrument,venue,timeframe,event_time,received_at,open,high,low,
                        close,volume,volume_type,is_closed,source_id,content_sha256
                    ) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?)""", row,
                )
                inserted += 1
        return inserted

    def append_events(self, events: Iterable[ResearchEvent]) -> int:
        """Append immutable events; repeated identical IDs are idempotent."""
        rows = list(events)
        inserted = 0
        with self._connection:
            for event in rows:
                values = (
                    event.event_id, event.event_type, _utc_text(event.occurred_at),
                    event.instrument, event.venue, event.timeframe, event.source_digest,
                    event.pipeline_version, event.payload_digest,
                )
                existing = self._connection.execute(
                    "SELECT * FROM research_events WHERE event_id=?", (event.event_id,)
                ).fetchone()
                if existing:
                    fields = ("event_id", "event_type", "occurred_at", "instrument",
                              "venue", "timeframe", "source_digest", "pipeline_version",
                              "payload_digest")
                    if tuple(existing[name] for name in fields) != values:
                        raise ValueError("conflicting research event ID")
                    continue
                self._connection.execute(
                    """INSERT INTO research_events (
                        event_id,event_type,occurred_at,instrument,venue,timeframe,
                        source_digest,pipeline_version,payload_digest
                    ) VALUES (?,?,?,?,?,?,?,?,?)""", values,
                )
                inserted += 1
        return inserted

    def add_graph_node(self, node_id: str, node_type: str, payload_digest: str,
                       provenance_digest: str, *, external_id: str | None = None,
                       created_at: datetime | None = None) -> bool:
        """Add a provenance node; exact repeats are idempotent, conflicts fail closed."""
        if not node_id.strip() or not node_type.strip():
            raise ValueError("node_id and node_type are required")
        stamp = _utc_text(created_at or datetime.now(timezone.utc))
        values = (node_id, node_type, external_id, payload_digest, provenance_digest, stamp)
        with self._connection:
            existing = self._connection.execute(
                "SELECT * FROM graph_nodes WHERE node_id=?", (node_id,)
            ).fetchone()
            if existing:
                fields = ("node_id", "node_type", "external_id", "payload_digest", "provenance_digest")
                if tuple(existing[name] for name in fields) != values[:5]:
                    raise ValueError("conflicting graph node ID")
                return False
            self._connection.execute(
                """INSERT INTO graph_nodes
                   (node_id,node_type,external_id,payload_digest,provenance_digest,created_at)
                   VALUES (?,?,?,?,?,?)""", values,
            )
        return True

    def link_graph_nodes(self, source_node_id: str, target_node_id: str,
                         relation: str, *, event_id: str | None = None,
                         created_at: datetime | None = None) -> bool:
        """Add a typed directed edge; endpoints and optional event must exist."""
        if not relation.strip():
            raise ValueError("relation is required")
        stamp = _utc_text(created_at or datetime.now(timezone.utc))
        edge_id = sha256(_canonical((source_node_id, target_node_id, relation, event_id)).encode()).hexdigest()
        values = (edge_id, source_node_id, target_node_id, relation, event_id, stamp)
        with self._connection:
            existing = self._connection.execute(
                "SELECT * FROM graph_edges WHERE edge_id=?", (edge_id,)
            ).fetchone()
            if existing:
                fields = ("edge_id", "source_node_id", "target_node_id", "relation", "event_id")
                if tuple(existing[name] for name in fields) != values[:5]:
                    raise ValueError("conflicting graph edge")
                return False
            self._connection.execute(
                """INSERT INTO graph_edges
                   (edge_id,source_node_id,target_node_id,relation,event_id,created_at)
                   VALUES (?,?,?,?,?,?)""", values,
            )
        return True

    def graph_neighbors(self, node_id: str, *, direction: str = "both") -> tuple[dict[str, object], ...]:
        """Return adjacent nodes and edge metadata; direction is out, in or both."""
        if direction not in {"out", "in", "both"}:
            raise ValueError("direction must be out, in or both")
        if direction == "out":
            sql = """SELECT n.*,e.relation,e.edge_id,e.event_id,'out' AS direction
                     FROM graph_edges e JOIN graph_nodes n ON n.node_id=e.target_node_id
                     WHERE e.source_node_id=? ORDER BY e.relation,n.node_id"""
        elif direction == "in":
            sql = """SELECT n.*,e.relation,e.edge_id,e.event_id,'in' AS direction
                     FROM graph_edges e JOIN graph_nodes n ON n.node_id=e.source_node_id
                     WHERE e.target_node_id=? ORDER BY e.relation,n.node_id"""
        else:
            sql = """SELECT n.*,e.relation,e.edge_id,e.event_id,'out' AS direction
                     FROM graph_edges e JOIN graph_nodes n ON n.node_id=e.target_node_id
                     WHERE e.source_node_id=?
                     UNION ALL
                     SELECT n.*,e.relation,e.edge_id,e.event_id,'in' AS direction
                     FROM graph_edges e JOIN graph_nodes n ON n.node_id=e.source_node_id
                     WHERE e.target_node_id=?
                     ORDER BY relation,node_id"""
        params = (node_id,) if direction != "both" else (node_id, node_id)
        return tuple(dict(row) for row in self._connection.execute(sql, params).fetchall())

    def count_graph_nodes(self) -> int:
        return int(self._connection.execute("SELECT COUNT(*) FROM graph_nodes").fetchone()[0])

    def count_graph_edges(self) -> int:
        return int(self._connection.execute("SELECT COUNT(*) FROM graph_edges").fetchone()[0])

    def count_bars(self) -> int:
        return int(self._connection.execute("SELECT COUNT(*) FROM market_bars").fetchone()[0])

    def count_events(self) -> int:
        return int(self._connection.execute("SELECT COUNT(*) FROM research_events").fetchone()[0])

    def list_events(self, *, instrument: str | None = None) -> tuple[dict[str, object], ...]:
        if instrument is None:
            rows = self._connection.execute(
                "SELECT * FROM research_events ORDER BY occurred_at,event_id"
            ).fetchall()
        else:
            rows = self._connection.execute(
                "SELECT * FROM research_events WHERE instrument=? ORDER BY occurred_at,event_id",
                (instrument,),
            ).fetchall()
        return tuple(dict(row) for row in rows)
