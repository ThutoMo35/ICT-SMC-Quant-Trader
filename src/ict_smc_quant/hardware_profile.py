"""Local hardware discovery; no device identifiers or network calls."""
import os
import platform
import shutil
import tempfile
from pathlib import Path
from dataclasses import dataclass

@dataclass(frozen=True)
class HardwareProfile:
    cpu_threads: int
    available_ram_bytes: int | None
    accelerator: str
    accelerator_free_bytes: int | None
    architecture: str
    available_disk_bytes: int | None = None

def _disk_capacity(workspace=None):
    # The actual destinations matter, including the system temp volume.
    # Do not create directories, scan user files or expose path names.
    paths=[Path(workspace or os.getcwd()),Path(tempfile.gettempdir())]
    for name in ("ICT_SMC_DATA_DIR","ICT_SMC_MODEL_DIR"):
        if os.environ.get(name):paths.append(Path(os.environ[name]))
    try:
        return min(shutil.disk_usage(p).free for p in paths)
    except (OSError,ValueError):return None

def detect(workspace=None, *, probe_accelerator=False):
    cpu=os.cpu_count() or 1
    if hasattr(os,"sched_getaffinity"):
        cpu=min(cpu,len(os.sched_getaffinity(0)))
    ram=None
    try:
        import psutil
        ram=int(psutil.virtual_memory().available)
    except (ImportError,OSError,ValueError):
        pass
    if ram is None and os.name!="nt":
        try:
            with open("/proc/meminfo") as f:
                ram=next(int(x.split()[1])*1024 for x in f if x.startswith("MemAvailable:"))
        except (OSError,StopIteration,ValueError):pass
    if ram is None and os.name=="nt":
        try:
            import ctypes
            class MemoryStatus(ctypes.Structure):
                _fields_=[("length",ctypes.c_ulong),("memory_load",ctypes.c_ulong)]+[(name,ctypes.c_ulonglong) for name in
                         ("total_physical","available_physical","total_page","available_page","total_virtual","available_virtual","extended_virtual")]
            status=MemoryStatus();status.length=ctypes.sizeof(status)
            if ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(status)):
                ram=int(status.available_physical)
        except (AttributeError,OSError,ValueError):pass
    # Respect Linux container limits when exposed.
    try:
        with open("/sys/fs/cgroup/cpu.max") as f:
            quota,period=f.read().split()
        if quota!="max": cpu=min(cpu,max(1,int(quota)//int(period)))
    except (OSError,ValueError,ZeroDivisionError):
        pass
    try:
        with open("/sys/fs/cgroup/memory.max") as f: limit=f.read().strip()
        with open("/sys/fs/cgroup/memory.current") as f: used=int(f.read())
        if limit!="max":
            remaining=max(0,int(limit)-used)
            ram=remaining if ram is None else min(ram,remaining)
    except (OSError,ValueError):
        pass
    accelerator="cpu"; free=None
    try:
        if not probe_accelerator:raise ImportError("CPU-first training budget")
        import torch
        if torch.cuda.is_available():
            free=int(torch.cuda.mem_get_info()[0])
            accelerator="cuda"
        elif hasattr(torch.backends,"mps") and torch.backends.mps.is_available():
            accelerator="mps"
    except (ImportError,RuntimeError,OSError):
        pass
    return HardwareProfile(max(1,cpu),ram,accelerator,free,platform.machine(),_disk_capacity(workspace))

GIB=2**30
MIB=2**20

def budget(profile):
    """Conservative bounded local training, not a system-wide memory guarantee."""
    if type(profile.cpu_threads) is not int or profile.cpu_threads<1:
        raise ValueError("invalid CPU count")
    for value in (profile.available_ram_bytes,profile.available_disk_bytes,profile.accelerator_free_bytes):
        if value is not None and (type(value) is not int or value<0):
            raise ValueError("invalid resource capacity")
    ram=profile.available_ram_bytes
    disk=profile.available_disk_bytes
    memory=min(4*GIB,ram//4) if ram is not None else 0
    scratch=min(512*MIB,max(0,disk-2*GIB)//4) if disk is not None else 0
    workers=max(1,min(4,profile.cpu_threads//2,2 if ram is None or ram<6*GIB else 4))
    gpu=profile.accelerator_free_bytes
    # Built-in sklearn trainers are CPU-only. A confirmed accelerator may be
    # reported as available to future plugins, but is never required or used
    # implicitly by the current trainer.
    verified_accelerator=profile.accelerator if profile.accelerator=="cuda" and gpu is not None and gpu>=2*GIB else None
    reasons=[]
    if profile.cpu_threads<2:reasons.append("insufficient_cpu_threads")
    if ram is None:reasons.append("available_ram_unknown")
    elif ram<3*GIB:reasons.append("available_ram_below_reserve")
    if disk is None:reasons.append("workspace_or_temp_disk_unknown")
    elif scratch<64*MIB:reasons.append("workspace_or_temp_disk_below_reserve")
    return dict(workers=workers,memory_bytes=memory,device="cpu",
                accelerator_available_to_verified_plugins=verified_accelerator,
                accelerator_memory_bytes=gpu//2 if verified_accelerator else 0,
                batch_size=min(64,max(1,memory//(16*MIB))) if memory else 1,
                scratch_bytes=scratch,concurrent_training_jobs=1,
                training_allowed=not reasons,defer_reasons=reasons,
                execution_authorized=False)

if __name__=="__main__":
    import argparse,json
    from dataclasses import asdict
    p=argparse.ArgumentParser(description="Read-only local resource check")
    p.add_argument("--workspace",type=Path,help="Existing dataset/model destination")
    p.add_argument("--probe-accelerator",action="store_true")
    a=p.parse_args()
    profile=detect(a.workspace,probe_accelerator=a.probe_accelerator)
    print(json.dumps({"observed_resources":asdict(profile),"training_budget":budget(profile)},indent=2))
