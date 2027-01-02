from datetime import datetime,timezone
from threading import Thread,Event
import pytest
from ict_smc_quant.hardware_profile import HardwareProfile,budget,detect,GIB,MIB
from ict_smc_quant.system_trainer import SystemTrainer,Dataset

T=datetime(2026,12,28,tzinfo=timezone.utc)
DATA=Dataset("fixture","EURUSD","SIM","H1","a"*64,T,True)

def profile(ram=8*GIB,disk=32*GIB,threads=16,gpu=None,accelerator="cpu"):
    return HardwareProfile(threads,ram,accelerator,gpu,"AMD64",disk)

def test_16_thread_integrated_gpu_laptop_budget():
    r=budget(profile(accelerator="integrated",gpu=495*MIB))
    assert r["workers"]==4 and r["memory_bytes"]==2*GIB
    assert r["device"]=="cpu" and r["batch_size"]==64
    assert r["concurrent_training_jobs"]==1 and r["training_allowed"]
    assert r["scratch_bytes"]==512*MIB and not r["execution_authorized"]

@pytest.mark.parametrize("p,reason",[
    (profile(ram=None),"available_ram_unknown"),
    (profile(ram=2*GIB),"available_ram_below_reserve"),
    (profile(disk=None),"workspace_or_temp_disk_unknown"),
    (profile(disk=500*MIB),"workspace_or_temp_disk_below_reserve"),
    (profile(threads=1),"insufficient_cpu_threads"),
])
def test_unknown_or_pressure_blocks_training(p,reason):
    r=budget(p)
    assert not r["training_allowed"] and reason in r["defer_reasons"]

def test_cuda_is_observed_only_built_in_cpu_remains():
    r=budget(profile(gpu=8*GIB,accelerator="cuda"))
    assert r["device"]=="cpu" and r["accelerator_available_to_verified_plugins"]=="cuda"

def test_resource_check_repeats_at_stage_boundary(monkeypatch):
    seq=iter([profile(),profile(ram=1*GIB)])
    monkeypatch.setattr("ict_smc_quant.system_trainer.detect",lambda:next(seq))
    called=[]
    def train(*args,**kwargs):called.append("train");return object()
    def forbidden(*args,**kwargs):pytest.fail("must defer before next stage")
    s=SystemTrainer(train,forbidden,forbidden)
    r=s.on_connection(DATA,as_of=T,version="v1")
    assert r["status"]=="deferred_resource_limits" and r["stage"]=="before_optimization"
    assert called==["train"]

def test_one_coordinator_trains_sequentially(monkeypatch):
    monkeypatch.setattr("ict_smc_quant.system_trainer.detect",lambda:profile())
    entered=Event();release=Event();results=[]
    def train(*args,**kwargs):entered.set();assert release.wait(5);return "model"
    s=SystemTrainer(train,lambda *a,**k:"candidate",lambda *a,**k:{"passed":True})
    worker=Thread(target=lambda:results.append(s.on_connection(DATA,as_of=T,version="v1")))
    worker.start()
    try:
        assert entered.wait(5)
        r=s.on_connection(DATA,as_of=T,version="v2")
        assert r["status"]=="deferred_training_busy"
    finally:
        release.set();worker.join(5)
    assert not worker.is_alive() and results[0]["status"]=="shadow_review"
    assert s.on_connection(DATA,as_of=T,version="v1")["status"]=="duplicate"

def test_disk_probe_returns_unknown_for_nonexistent_workspace(tmp_path):
    p=detect(tmp_path/"not-created")
    assert p.available_disk_bytes is None
    assert not budget(p)["training_allowed"]
    assert not (tmp_path/"not-created").exists()
