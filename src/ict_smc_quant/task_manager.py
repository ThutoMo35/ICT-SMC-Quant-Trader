"""Bounded in-process diagnostic jobs. No broker execution."""
from concurrent.futures import ThreadPoolExecutor
from threading import RLock
from uuid import uuid4
from datetime import datetime, timezone
from .execution_diagnostic import run

class TaskManager:
    def __init__(self):
        self.lock = RLock()
        self.pool = ThreadPoolExecutor(max_workers=1, thread_name_prefix="paper-diagnostic")
        self.jobs = {}
        self.closed = False

    def start(self, kind):
        if kind != "synthetic_execution":
            raise ValueError("Unsupported task")
        with self.lock:
            if self.closed or any(j["state"] in ("queued","running") for j in self.jobs.values()):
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
            result = run()
            update = {"state":"completed","result":result}
        except Exception as exc:
            update = {"state":"failed","error":type(exc).__name__}
        with self.lock:
            self.jobs[key].update(update,finished_at=datetime.now(timezone.utc).isoformat())

    def status(self):
        with self.lock:
            return [dict(j) for j in self.jobs.values()]

    def close(self):
        with self.lock:
            self.closed=True
        self.pool.shutdown(wait=True)
