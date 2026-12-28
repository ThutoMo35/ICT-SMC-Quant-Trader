"""Local hardware discovery; no device identifiers or network calls."""
import os
import platform
from dataclasses import dataclass

@dataclass(frozen=True)
class HardwareProfile:
    cpu_threads: int
    available_ram_bytes: int | None
    accelerator: str
    accelerator_free_bytes: int | None
    architecture: str

def detect():
    cpu=os.cpu_count() or 1
    if hasattr(os,"sched_getaffinity"):
        cpu=min(cpu,len(os.sched_getaffinity(0)))
    ram=None
    try:
        import psutil
        ram=int(psutil.virtual_memory().available)
    except ImportError:
        pass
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
        import torch
        if torch.cuda.is_available():
            free=int(torch.cuda.mem_get_info()[0])
            accelerator="cuda"
        elif hasattr(torch.backends,"mps") and torch.backends.mps.is_available():
            accelerator="mps"
    except (ImportError,RuntimeError,OSError):
        pass
    return HardwareProfile(max(1,cpu),ram,accelerator,free,platform.machine())

def budget(profile):
    # Reserve capacity for market ingestion and independent risk controls.
    workers=max(1,min(8,profile.cpu_threads//2))
    ram=profile.available_ram_bytes
    memory=ram//4 if ram is not None else 0
    gpu=profile.accelerator_free_bytes
    device="cuda" if profile.accelerator=="cuda" and gpu is not None and gpu>=2**30 else "cpu"
    return dict(workers=workers,memory_bytes=memory,device=device,
                accelerator_memory_bytes=gpu//2 if device=="cuda" else 0,
                batch_size=min(256,max(1,memory//(16*2**20))) if memory else 1,
                training_allowed=memory>=128*2**20 and profile.cpu_threads>=2)
