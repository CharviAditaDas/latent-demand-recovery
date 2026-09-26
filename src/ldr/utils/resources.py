"""Laptop thermal/resource guardrails (docs/computation_policy.md).

Call ``apply_thread_limits()`` before importing Polars/LightGBM in any entry point, and
wrap non-trivial local work in ``ResourceGuard`` so it aborts cleanly on memory pressure.
"""

from __future__ import annotations

import os
import threading
import time
from dataclasses import dataclass, field

import psutil

_THREAD_ENV_VARS = (
    "POLARS_MAX_THREADS",
    "OMP_NUM_THREADS",
    "MKL_NUM_THREADS",
    "OPENBLAS_NUM_THREADS",
    "NUMEXPR_MAX_THREADS",
)


def execution_env() -> str:
    return os.environ.get("LDR_EXECUTION_ENV", "local")


def max_threads() -> int:
    default = 4 if execution_env() == "local" else (os.cpu_count() or 4)
    return int(os.environ.get("LDR_MAX_THREADS", default))


def apply_thread_limits() -> int:
    """Cap native thread pools. Must run before the libraries are imported."""
    n = max_threads()
    for var in _THREAD_ENV_VARS:
        os.environ[var] = str(n)
    return n


def snapshot() -> dict:
    vm = psutil.virtual_memory()
    return {
        "cpu_percent": psutil.cpu_percent(interval=0.5),
        "ram_used_gb": round((vm.total - vm.available) / 1e9, 2),
        "ram_total_gb": round(vm.total / 1e9, 2),
        "ram_percent": vm.percent,
        "process_rss_gb": round(psutil.Process().memory_info().rss / 1e9, 3),
    }


class ResourceLimitExceeded(RuntimeError):
    pass


@dataclass
class ResourceGuard:
    """Background monitor that records peaks and flags when the process exceeds the RAM cap.

    The worker thread cannot interrupt the main thread safely, so long loops should call
    ``check()`` periodically; it raises once a limit has been breached.
    """

    max_ram_gb: float = field(default_factory=lambda: float(os.environ.get("LDR_MAX_RAM_GB", 9)))
    interval_s: float = 2.0
    peak_rss_gb: float = 0.0
    peak_cpu: float = 0.0
    breached: str | None = None

    def __enter__(self) -> "ResourceGuard":
        self._stop = threading.Event()
        self._proc = psutil.Process()
        self._thread = threading.Thread(target=self._run, daemon=True)
        self._thread.start()
        return self

    def _run(self) -> None:
        while not self._stop.is_set():
            rss = self._proc.memory_info().rss / 1e9
            cpu = psutil.cpu_percent(interval=None)
            self.peak_rss_gb = max(self.peak_rss_gb, rss)
            self.peak_cpu = max(self.peak_cpu, cpu)
            if rss > self.max_ram_gb:
                self.breached = f"process RSS {rss:.2f} GB > cap {self.max_ram_gb} GB"
            time.sleep(self.interval_s)

    def check(self) -> None:
        if self.breached:
            raise ResourceLimitExceeded(self.breached)

    def __exit__(self, *exc) -> None:
        self._stop.set()
        self._thread.join(timeout=5)
        self.check()

    def summary(self) -> dict:
        return {"peak_rss_gb": round(self.peak_rss_gb, 3), "peak_cpu_percent": self.peak_cpu}
