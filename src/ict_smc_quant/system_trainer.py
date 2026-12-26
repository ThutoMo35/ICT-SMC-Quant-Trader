"""Research training coordinator. Connections never authorize execution."""
from dataclasses import dataclass
from datetime import datetime
from hashlib import sha256
from typing import Callable

@dataclass(frozen=True)
class Dataset:
    source: str
    instrument: str
    venue: str
    timeframe: str
    digest: str
    available_at: datetime
    validated: bool
    synthetic: bool = False

class SystemTrainer:
    def __init__(self, train: Callable, optimize: Callable, validate: Callable):
        self.train=train
        self.optimize=optimize
        self.validate=validate
        self.completed={}
    def on_connection(self, dataset: Dataset, *, as_of: datetime, version: str):
        if as_of.utcoffset() is None or dataset.available_at.utcoffset() is None:
            raise ValueError("timezone required")
        if (dataset.validated is not True or dataset.available_at>as_of
            or not all((dataset.source,dataset.instrument,dataset.venue,dataset.timeframe,version))
            or len(dataset.digest)!=64 or any(c not in "0123456789abcdef" for c in dataset.digest)):
            return dict(status="blocked_invalid_dataset",execution_authorized=False)
        key=sha256(repr((dataset,version)).encode()).hexdigest()
        if key in self.completed:
            return dict(status="duplicate",job_id=key,execution_authorized=False)
        # Callbacks must enforce chronological train/validation/holdout isolation.
        model=self.train(dataset)
        candidate=self.optimize(model,dataset)
        evidence=self.validate(candidate,dataset)
        result=dict(job_id=key,status="shadow_review" if evidence.get("passed") is True and not dataset.synthetic else "research_only",
                    synthetic=dataset.synthetic,evidence=evidence,execution_authorized=False)
        self.completed[key]=result
        return result
