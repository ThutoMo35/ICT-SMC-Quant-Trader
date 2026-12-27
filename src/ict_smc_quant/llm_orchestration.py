"""Research-only orchestration; callbacks are trusted local adapters."""
from dataclasses import dataclass
from time import monotonic
from concurrent.futures import ThreadPoolExecutor
from threading import Lock

@dataclass
class Budget:
    calls: int = 8
    seconds: float = 30
    workers: int = 2

class Orchestrator:
    def __init__(self, model, *, budget=None, tools=None):
        self.model=model
        self.budget=budget or Budget()
        self.tools=dict(tools or {})
        self.lock=Lock()
        self.used=0
        self.start=monotonic()
    def invoke(self, fn, *args):
        with self.lock:
            if self.used>=self.budget.calls or monotonic()-self.start>=self.budget.seconds:
                raise RuntimeError("orchestration budget exhausted")
            self.used+=1
        result=fn(*args)
        if monotonic()-self.start>=self.budget.seconds:
            raise RuntimeError("orchestration deadline exceeded")
        return result
    def single(self, prompt):
        return self.invoke(self.model,prompt)
    def routing(self, prompt, router):
        model=self.invoke(router,prompt)
        return self.invoke(model,prompt)
    def rag(self, prompt, retrieve):
        return self.single({"query":prompt,"untrusted_context":self.invoke(retrieve,prompt)})
    def chain(self, value, steps):
        for step in steps: value=self.single({"step":step,"input":value})
        return value
    def fanout(self, parts):
        with ThreadPoolExecutor(max_workers=max(1,min(8,self.budget.workers))) as pool:
            return list(pool.map(self.single,parts))
    def map_reduce(self, parts):
        return self.single({"merge":self.fanout(parts)})
    def reflection(self, prompt):
        draft=self.single(prompt)
        critique=self.single({"critique":draft})
        return self.single({"draft":draft,"critique":critique})
    def tool(self, name, args):
        if name not in self.tools: raise PermissionError("tool not approved")
        return self.invoke(self.tools[name],args)
    def agent_loop(self, state, step, *, iterations=3):
        for _ in range(max(0,min(iterations,self.budget.calls))):
            state,done=self.invoke(step,state)
            if done: return state
        raise RuntimeError("agent iteration limit")
    def multi_agent(self, tasks, agents):
        if len(tasks)!=len(agents): raise ValueError("task/agent mismatch")
        with ThreadPoolExecutor(max_workers=max(1,min(8,self.budget.workers))) as pool:
            results=list(pool.map(lambda pair:self.invoke(pair[0],pair[1]),zip(agents,tasks)))
        return self.single({"merge_agent_evidence":results})
