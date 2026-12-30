"""Bounded in-process diagnostic jobs. No broker execution."""
from concurrent.futures import ThreadPoolExecutor
from threading import RLock, Condition
from uuid import uuid4
from pathlib import Path
import sqlite3,json
from contextlib import closing
from datetime import datetime, timezone
from .execution_diagnostic import run
from .workstation import synthetic_monte_carlo
from .mt5_history_feed import audit_history
from .market_context import daily_plan_from_local_receipt
from .timezone_preferences import DEFAULT_DISPLAY_ZONE, normalize_display_zone
from .internal_intelligence import optimization_needs_check
from .replay import run_bundled_scanner_diagnostic, run_bundled_sniper_diagnostic, run_bundled_guarded_expectancy_diagnostic, run_bundled_top_down_diagnostic, run_bundled_backprop_diagnostic, run_bundled_session_matrix, run_bundled_session_feature_ablation

class TaskStopped(Exception):
    pass

KINDS={"synthetic_execution","historical_audit","scanner_replay","sniper_replay","top_down_analysis","daily_plan","monte_carlo"}
ACTIVE={"queued","running","paused","stopping"}

class TaskManager:
    def __init__(self, history_path=None):
        self.lock = RLock()
        self.condition = Condition(self.lock)
        self.pool = ThreadPoolExecutor(max_workers=1, thread_name_prefix="paper-diagnostic")
        self.jobs = {}
        self.closed = False
        self.history_path=Path(history_path) if history_path else None
        if self.history_path:
            if self.history_path.is_symlink():raise ValueError("redirected diagnostic history")
            self.history_path.parent.mkdir(parents=True,exist_ok=True)
            with closing(sqlite3.connect(self.history_path)) as db, db:
                db.execute("CREATE TABLE IF NOT EXISTS diagnostic_jobs (id TEXT PRIMARY KEY, created_at TEXT NOT NULL, payload TEXT NOT NULL)")
                for key,raw in reversed(db.execute("SELECT id,payload FROM diagnostic_jobs ORDER BY created_at DESC LIMIT 100").fetchall()):
                    j=json.loads(raw)
                    if j.get("id")!=key or j.get("kind") not in KINDS:raise ValueError("invalid diagnostic receipt")
                    if j["state"] in ACTIVE:
                        j.update(state="failed",error="Interrupted by application restart; rerun manually")
                    self.jobs[key]=j

    def _save(self,job):
        if self.history_path:
            raw=json.dumps(job,allow_nan=False)
            with closing(sqlite3.connect(self.history_path)) as db, db:
                db.execute("INSERT OR REPLACE INTO diagnostic_jobs(id,created_at,payload) VALUES(?,?,?)",
                           (job["id"],job["created_at"],raw))
                db.execute("DELETE FROM diagnostic_jobs WHERE id NOT IN (SELECT id FROM diagnostic_jobs ORDER BY created_at DESC LIMIT 100)")

    def start(self, kind, *, display_zone=DEFAULT_DISPLAY_ZONE):
        if kind not in KINDS:
            raise ValueError("Unsupported task")
        zone=normalize_display_zone(display_zone) if kind=="daily_plan" else None
        with self.lock:
            if self.closed or any(j["state"] in ("queued","running","paused","stopping") for j in self.jobs.values()):
                raise ValueError("Task service busy or closed")
            if len(self.jobs) >= 100:
                self.jobs.pop(next(iter(self.jobs)))
            key = uuid4().hex
            self.jobs[key] = {"id":key,"kind":kind,"state":"queued","created_at":datetime.now(timezone.utc).isoformat()}
            if zone is not None:self.jobs[key]["display_zone"]=zone
            try:self._save(self.jobs[key])
            except Exception:
                self.jobs.pop(key,None)
                raise
            self.pool.submit(self._run,key)
            return dict(self.jobs[key])

    def _run(self,key):
        with self.lock:
            self.jobs[key]["state"]="running"
        try:
            kind=self.jobs[key]["kind"]
            if kind == "synthetic_execution":
                result=run()
            elif kind == "monte_carlo":
                result=synthetic_monte_carlo()
            elif kind == "scanner_replay":
                result=run_bundled_scanner_diagnostic()
            elif kind == "sniper_replay":
                result=run_bundled_sniper_diagnostic()
                result["guarded_expectancy"]=run_bundled_guarded_expectancy_diagnostic()
                result["backpropagation"]=run_bundled_backprop_diagnostic()
                result["strategy_session_matrix"]=run_bundled_session_matrix()
                result["session_indicator_ablation"]=run_bundled_session_feature_ablation()
                result["optimization_needs"]=optimization_needs_check(result["strategy_session_matrix"],result["session_indicator_ablation"],
                    selection_bias=result["strategy_session_matrix"].get("selection_bias_diagnostic"))
                from .validation import bundled_selection_bias_audit
                result["historical_selection_bias_audit"]=bundled_selection_bias_audit()
            elif kind=="top_down_analysis":
                result=run_bundled_top_down_diagnostic()
            elif kind=="daily_plan":
                result=daily_plan_from_local_receipt(display_zone=self.jobs[key].get("display_zone",DEFAULT_DISPLAY_ZONE))
            else:
                result=audit_history(lambda **kw: self.checkpoint(key, **kw))
            update = {"state":"completed","result":result}
        except TaskStopped:
            update = {"state":"stopped"}
        except Exception as exc:
            message=type(exc).__name__
            if kind=="historical_audit" and str(exc) in {
                "MT5 history data directory is not configured",
                "No MT5 snapshot manifests in configured data directory",
                "Snapshot symlink refused"}:
                message=str(exc)
            update = {"state":"failed","error":message}
        with self.lock:
            self.jobs[key].update(update,finished_at=datetime.now(timezone.utc).isoformat())
            try:self._save(self.jobs[key])
            except (OSError,sqlite3.Error,ValueError,TypeError):
                self.jobs[key].update(state="failed",error="Diagnostic result could not be saved to persistent history")

    def checkpoint(self,key,**progress):
        with self.condition:
            while self.jobs[key]["state"]=="paused" and not self.closed:
                self.condition.wait()
            if self.closed or self.jobs[key]["state"]=="stopping":
                raise TaskStopped()
            self.jobs[key]["progress"]=progress

    def control(self,key,action):
        with self.condition:
            job=self.jobs.get(key)
            if not job or job["kind"]!="historical_audit":
                raise ValueError("Unsupported task control")
            transitions={("running","pause"):"paused",("paused","resume"):"running",("running","stop"):"stopping",("paused","stop"):"stopping"}
            state=transitions.get((job["state"],action))
            if not state:
                raise ValueError("Invalid task transition")
            job["state"]=state
            self.condition.notify_all()
            self._save(job)
            return dict(job)

    def status(self, *, summary=False, kind=None):
        with self.lock:
            if kind is not None and kind not in KINDS:
                raise ValueError("Unsupported task filter")
            details = {j["id"] for j in list(self.jobs.values()) if j["kind"]==kind}
            latest = set(list(j["id"] for j in self.jobs.values() if j["id"] in details)[-5:])
            return [dict(j) if not summary and (kind is None or j["id"] in latest)
                    else {k:v for k,v in j.items() if k not in ("result","progress")}
                    for j in self.jobs.values()]

    def close(self):
        with self.lock:
            self.closed=True
            self.condition.notify_all()
        self.pool.shutdown(wait=True)
