import time
from pathlib import Path

try:
    import pynvml
except ImportError:
    pynvml = None

_HANDLE = None
_PREVIOUS_CPU = None


def _gpu_stats():
    global _HANDLE
    if pynvml is None:
        return {'gpu_util_pct': 0, 'vram_used_mb': 0, 'vram_free_mb': 0, 'vram_total_mb': 0, 'temp_c': 0, 'power_w': 0}
    try:
        if _HANDLE is None:
            pynvml.nvmlInit()
            _HANDLE = pynvml.nvmlDeviceGetHandleByIndex(0)
        memory = pynvml.nvmlDeviceGetMemoryInfo(_HANDLE)
        util = pynvml.nvmlDeviceGetUtilizationRates(_HANDLE)
        return {
            'gpu_util_pct': util.gpu,
            'vram_used_mb': memory.used / 2**20,
            'vram_free_mb': memory.free / 2**20,
            'vram_total_mb': memory.total / 2**20,
            'temp_c': pynvml.nvmlDeviceGetTemperature(_HANDLE, pynvml.NVML_TEMPERATURE_GPU),
            'power_w': pynvml.nvmlDeviceGetPowerUsage(_HANDLE) / 1000,
        }
    except Exception:
        return {'gpu_util_pct': 0, 'vram_used_mb': 0, 'vram_free_mb': 0, 'vram_total_mb': 0, 'temp_c': 0, 'power_w': 0}


def _host_stats():
    global _PREVIOUS_CPU
    root = Path('/host/proc') if Path('/host/proc/stat').exists() else Path('/proc')
    fields = list(map(int, (root / 'stat').read_text().splitlines()[0].split()[1:9]))
    total, idle = sum(fields), fields[3] + fields[4]
    cpu = 0.0
    if _PREVIOUS_CPU and total > _PREVIOUS_CPU[0]:
        cpu = 100 * (1 - (idle - _PREVIOUS_CPU[1]) / (total - _PREVIOUS_CPU[0]))
    _PREVIOUS_CPU = (total, idle)
    memory = {line.split(':')[0]: int(line.split()[1]) for line in (root / 'meminfo').read_text().splitlines()}
    return {
        'cpu_util_pct': max(0, min(100, cpu)),
        'ram_used_mb': (memory['MemTotal'] - memory['MemAvailable']) / 1024,
        'ram_total_mb': memory['MemTotal'] / 1024,
    }


def snapshot():
    return {'timestamp': time.time(), **_gpu_stats(), **_host_stats()}
