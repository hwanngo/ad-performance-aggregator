"""Machine description for benchmark logs, without anything that identifies the machine.

Only the OS family, architecture, core count, total RAM and software versions are recorded:
no hostname, username, absolute path, CPU model or OS version.
"""

import os
import platform
import resource
import sys
from importlib.metadata import PackageNotFoundError, version

_OS_FAMILY = {"Darwin": "macOS", "Linux": "Linux", "Windows": "Windows"}


def describe(packages: list[str]) -> str:
    total_ram_gb = os.sysconf("SC_PAGE_SIZE") * os.sysconf("SC_PHYS_PAGES") / 1024**3
    versions = ", ".join(f"{name} {_package_version(name)}" for name in packages)
    return (
        f"{_OS_FAMILY.get(platform.system(), platform.system())} {platform.machine()}, "
        f"{os.cpu_count()} cores, {total_ram_gb:.0f} GB RAM, "
        f"Python {platform.python_version()}, {versions}"
    )


def peak_rss_mb(usage: resource.struct_rusage) -> float:
    """Peak resident set size of a finished process, in MB.

    ``ru_maxrss`` is reported by the kernel, so it includes native allocations made by
    DuckDB, Polars or Arrow outside the Python heap. macOS reports bytes, Linux kibibytes.
    """
    scale = 1 if sys.platform == "darwin" else 1024
    return usage.ru_maxrss * scale / 1024**2


def _package_version(name: str) -> str:
    try:
        return version(name)
    except PackageNotFoundError:
        return "not installed"
