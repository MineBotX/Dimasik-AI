"""RAM-aware runtime profiles for DimaCore.

Estimates safe model/training sizes without allocating memory or changing
the legacy DimaCore 3.0 model.
"""
from __future__ import annotations

import ctypes
import os
from dataclasses import asdict, dataclass
from pathlib import Path


@dataclass(frozen=True)
class MemorySnapshot:
    total_bytes: int
    available_bytes: int
    source: str = "unknown"

    @property
    def total_gb(self) -> float:
        return self.total_bytes / (1024 ** 3)

    @property
    def available_gb(self) -> float:
        return self.available_bytes / (1024 ** 3)


@dataclass(frozen=True)
class DimaCoreMemoryProfile:
    tier: str
    total_ram_gb: float
    available_ram_gb: float
    usable_ram_gb: float
    width: int
    layers: int
    heads: int
    context: int
    batch_size: int
    gradient_accumulation: int
    workers: int
    note: str

    def to_dict(self) -> dict:
        return asdict(self)


def _windows_memory() -> MemorySnapshot | None:
    if os.name != "nt":
        return None

    class MEMORYSTATUSEX(ctypes.Structure):
        _fields_ = [
            ("dwLength", ctypes.c_ulong),
            ("dwMemoryLoad", ctypes.c_ulong),
            ("ullTotalPhys", ctypes.c_ulonglong),
            ("ullAvailPhys", ctypes.c_ulonglong),
            ("ullTotalPageFile", ctypes.c_ulonglong),
            ("ullAvailPageFile", ctypes.c_ulonglong),
            ("ullTotalVirtual", ctypes.c_ulonglong),
            ("ullAvailVirtual", ctypes.c_ulonglong),
            ("ullAvailExtendedVirtual", ctypes.c_ulonglong),
        ]

    status = MEMORYSTATUSEX()
    status.dwLength = ctypes.sizeof(status)
    if not ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(status)):
        return None
    return MemorySnapshot(int(status.ullTotalPhys), int(status.ullAvailPhys), "windows")


def _proc_memory() -> MemorySnapshot | None:
    meminfo = Path("/proc/meminfo")
    if not meminfo.is_file():
        return None
    try:
        values = {}
        for line in meminfo.read_text(encoding="ascii").splitlines():
            key, raw = line.split(":", 1)
            values[key] = int(raw.strip().split()[0]) * 1024
        total = values["MemTotal"]
        available = values.get("MemAvailable", values.get("MemFree", 0))
        if total > 0 and available > 0:
            return MemorySnapshot(total, min(total, available), "proc")
    except (OSError, ValueError, KeyError, IndexError):
        return None
    return None


def detect_memory() -> MemorySnapshot:
    """Detect physical and available RAM without mandatory dependencies."""
    for detector in (_windows_memory, _proc_memory):
        try:
            result = detector()
        except (OSError, AttributeError):
            result = None
        if result is not None:
            return result
    try:
        import psutil
        vm = psutil.virtual_memory()
        return MemorySnapshot(int(vm.total), int(vm.available), "psutil")
    except (ImportError, OSError, AttributeError):
        pass
    fallback = 2 * 1024 ** 3
    return MemorySnapshot(fallback, fallback // 2, "fallback")


def choose_profile(snapshot: MemorySnapshot) -> DimaCoreMemoryProfile:
    """Choose a conservative tier using installed and currently free RAM."""
    gib = float(1024 ** 3)
    total = max(0, int(snapshot.total_bytes))
    available = max(0, min(total, int(snapshot.available_bytes)))
    total_gb, available_gb = total / gib, available / gib
    usable = max(0.0, min(total_gb - 3.0, available_gb - 1.0))

    if usable < 1.0:
        tier, cfg, note = "minimal", (64, 1, 1, 64, 1, 1, 0), "Минимальная нагрузка; закрой лишние приложения."
    elif usable < 3.0:
        tier, cfg, note = "low", (128, 2, 2, 128, 2, 2, 0), "Экономный профиль для небольшого запаса ОЗУ."
    elif usable < 6.0:
        tier, cfg, note = "standard", (192, 3, 3, 256, 4, 2, 1), "Сбалансированный профиль."
    elif usable < 12.0:
        tier, cfg, note = "high", (256, 4, 4, 512, 8, 2, 2), "Повышенная ёмкость контекста и обучения."
    else:
        tier, cfg, note = "xlarge", (384, 6, 6, 1024, 8, 4, 4), "Расширенный профиль; скорость зависит от CPU/GPU."

    width, layers, heads, context, batch, accumulation, workers = cfg
    return DimaCoreMemoryProfile(
        tier, round(total_gb, 2), round(available_gb, 2), round(usable, 2),
        width, layers, heads, context, batch, accumulation, workers, note,
    )


def get_memory_profile() -> DimaCoreMemoryProfile:
    return choose_profile(detect_memory())
