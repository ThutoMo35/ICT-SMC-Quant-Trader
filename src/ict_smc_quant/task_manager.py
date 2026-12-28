"""Bounded in-process diagnostic jobs. No broker execution."""
from concurrent.futures import ThreadPoolExecutor
from threading import RLock, Condition
from uuid import uuid4
from datetime import datetime, timezone
from .execution_diagnostic import run
from .mt5_history_feed import audit_history
from .market_context import daily_plan_from_local_receipt
from .replay import run_bundled_scanner_diagnostic, run_bundled_sniper_diagnostic, run_bundled_guarded_expectancy_diagnostic, run_bundled_top_down_diagnostic

class TaskStopped(Exception):
    pass

class TaskManager:
    def __init__(self):
        self.lock = RLock()
        self.condition = Condition(self.lock)
        self.pool = ThreadPoolExecutor(max_workers=1, thread_name_prefix="paper-diagnostic")
        self.jobs = {}
        self.closed = False

    def start(self, kind):
        if kind not in ("synthetic_execution","historical_audit","scanner_replay","sniper_replay","top_down_analysis","daily_plan"):
            raise ValueError("Unsupported task")
        with self.lock:
            if self.closed or any(j["state"] in ("queued","running","paused","stopping") for j in self.jobs.values()):
                raise ValueError("Task service busy or closed")
            if len(self.jobs) >= 100:
                self.jobs.pop(next(iter(self.jobs)))
            key = uuid4().hex
            self.jobs[key] = {"id":key,"kind":kind,"state":"queued","created_at":datetime.now(timezone.utc).isoformat()}
            self.pool.submit(self._run,key)
            return dict(self.jobs[key])

    def _run(self,key):
        with self.lock:
            self.jobs[key]["state"]="running"
        try:
            kind=self.jobs[key]["kind"]
            if kind == "synthetic_execution":
                result=run()
            elif kind == "scanner_replay":
                result=run_bundled_scanner_diagnostic()
            elif kind == "sniper_replay":
                result=run_bundled_sniper_diagnostic()
                result["guarded_expectancy"]=run_bundled_guarded_expectancy_diagnostic()
            elif kind=="top_down_analysis":
                result=run_bundled_top_down_diagnostic()
            elif kind=="daily_plan":
                result=daily_plan_from_local_receipt()
            else:
                result=audit_history(lambda **kw: self.checkpoint(key, **kw))
            update = {"state":"completed","result":result}
        except TaskStopped:
            update = {"state":"stopped"}
        except Exception as exc:
            update = {"state":"failed","error":type(exc).__name__}
        with self.lock:
            self.jobs[key].update(update,finished_at=datetime.now(timezone.utc).isoformat())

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
            return dict(job)

    def status(self):
        with self.lock:
            return [dict(j) for j in self.jobs.values()]

    def close(self):
        with self.lock:
            self.closed=True
            self.condition.notify_all()
        self.pool.shutdown(wait=True)
