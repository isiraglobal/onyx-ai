"""Hardware, OS, container, and cloud runtime capability detection."""

from dataclasses import dataclass, asdict
import os
from pathlib import Path
import platform
import shutil
import subprocess
import sys
from typing import Optional, Dict, Any


@dataclass
class HardwareProfile:
    os_name: str
    architecture: str
    cpu_cores: int
    ram_gb: float
    disk_free_gb: float
    apple_silicon: bool
    has_mps: bool
    has_cuda: bool
    has_rocm: bool
    cuda_device_name: Optional[str] = None
    cuda_vram_gb: Optional[float] = None
    recommended_quantization: str = "4bit"
    recommended_backend: str = "ollama"
    is_container: bool = False
    cloud_platform: Optional[str] = None
    python_version: str = ""

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


def _detect_cloud_environment() -> tuple[bool, Optional[str]]:
    """Detect whether ONYX is running inside a container or managed cloud platform."""
    is_container = Path("/.dockerenv").exists() or bool(os.getenv("KUBERNETES_SERVICE_HOST"))
    if not is_container and Path("/proc/1/cgroup").exists():
        try:
            cgroup = Path("/proc/1/cgroup").read_text(encoding="utf-8", errors="ignore")
            if any(k in cgroup for k in ("docker", "kubepods", "containerd", "ecs")):
                is_container = True
        except Exception:
            pass

    cloud_platform: Optional[str] = None
    if os.getenv("RAILWAY_ENVIRONMENT") or os.getenv("RAILWAY_PROJECT_ID"):
        cloud_platform = "railway"
    elif os.getenv("RENDER") or os.getenv("RENDER_SERVICE_ID"):
        cloud_platform = "render"
    elif os.getenv("FLY_APP_NAME"):
        cloud_platform = "fly.io"
    elif os.getenv("K_SERVICE"):
        cloud_platform = "gcp-cloud-run"
    elif os.getenv("ECS_CONTAINER_METADATA_URI") or os.getenv("AWS_EXECUTION_ENV"):
        cloud_platform = "aws"
    elif os.getenv("KUBERNETES_SERVICE_HOST"):
        cloud_platform = "kubernetes"
    elif os.getenv("DYNO"):
        cloud_platform = "heroku"
    elif is_container:
        cloud_platform = "docker"

    return is_container, cloud_platform


def _detect_ram_gb(os_name: str) -> float:
    ram_gb = 8.0
    try:
        if os_name == "Darwin":
            out = subprocess.check_output(["sysctl", "-n", "hw.memsize"], text=True).strip()
            ram_gb = round(int(out) / (1024 ** 3), 2)
        elif os_name == "Linux":
            with open("/proc/meminfo", "r", encoding="utf-8") as f:
                for line in f:
                    if line.startswith("MemTotal:"):
                        kb = int(line.split()[1])
                        ram_gb = round(kb / (1024 ** 2), 2)
                        break
        elif os_name == "Windows":
            import ctypes

            class _MemoryStatusEx(ctypes.Structure):
                _fields_ = [
                    ("dwLength", ctypes.c_ulong),
                    ("dwMemoryLoad", ctypes.c_ulong),
                    ("ullTotalPhys", ctypes.c_ulonglong),
                    ("ullAvailPhys", ctypes.c_ulonglong),
                    ("ullTotalPageFile", ctypes.c_ulonglong),
                    ("ullAvailPageFile", ctypes.c_ulonglong),
                    ("ullTotalVirtual", ctypes.c_ulonglong),
                    ("ullAvailVirtual", ctypes.c_ulonglong),
                    ("sullAvailExtendedVirtual", ctypes.c_ulonglong),
                ]

            stat = _MemoryStatusEx()
            stat.dwLength = ctypes.sizeof(_MemoryStatusEx)
            if ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(stat)):
                ram_gb = round(stat.ullTotalPhys / (1024 ** 3), 2)
    except Exception:
        pass
    return ram_gb


def detect_hardware() -> HardwareProfile:
    """Inspect current host machine (macOS, Linux, Windows, Cloud) and determine capabilities."""
    os_name = platform.system()
    arch = platform.machine()
    cpu_cores = os.cpu_count() or 4
    ram_gb = _detect_ram_gb(os_name)

    disk_free_gb = 50.0
    try:
        stat = shutil.disk_usage(".")
        disk_free_gb = round(stat.free / (1024 ** 3), 2)
    except Exception:
        pass

    apple_silicon = (os_name == "Darwin" and arch == "arm64")
    has_mps = False
    has_cuda = False
    has_rocm = False
    cuda_device_name = None
    cuda_vram_gb = None

    try:
        import torch
        if hasattr(torch.backends, "mps") and torch.backends.mps.is_available():
            has_mps = True
        if getattr(torch.version, "hip", None):
            has_rocm = True
        if torch.cuda.is_available():
            has_cuda = True
            cuda_device_name = torch.cuda.get_device_name(0)
            cuda_vram_gb = round(torch.cuda.get_device_properties(0).total_memory / (1024 ** 3), 2)
    except ImportError:
        pass

    is_container, cloud_platform = _detect_cloud_environment()

    recommended_quantization = "4bit"
    recommended_backend = "ollama"

    has_cloud_key = any(
        os.getenv(k)
        for k in ("ONYX_CLOUD_API_KEY", "OPENAI_API_KEY", "OPENROUTER_API_KEY", "ANTHROPIC_API_KEY", "GEMINI_API_KEY", "GOOGLE_API_KEY")
    )

    if has_cuda and cuda_vram_gb and cuda_vram_gb >= 16:
        recommended_quantization = "8bit"
        recommended_backend = "vllm"
    elif has_cuda or has_mps:
        recommended_quantization = "4bit"
        recommended_backend = "ollama"
    elif has_cloud_key or cloud_platform:
        recommended_quantization = "cloud-api"
        recommended_backend = "cloud"
    else:
        recommended_quantization = "4bit"
        recommended_backend = "llamacpp"

    return HardwareProfile(
        os_name=os_name,
        architecture=arch,
        cpu_cores=cpu_cores,
        ram_gb=ram_gb,
        disk_free_gb=disk_free_gb,
        apple_silicon=apple_silicon,
        has_mps=has_mps,
        has_cuda=has_cuda,
        has_rocm=has_rocm,
        cuda_device_name=cuda_device_name,
        cuda_vram_gb=cuda_vram_gb,
        recommended_quantization=recommended_quantization,
        recommended_backend=recommended_backend,
        is_container=is_container,
        cloud_platform=cloud_platform,
        python_version=sys.version.split()[0],
    )
