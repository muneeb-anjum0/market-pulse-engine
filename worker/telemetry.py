"""NVML GPU readings and host CPU/RAM counters, sampled without shell commands."""
import time
from pathlib import Path
import pynvml

pynvml.nvmlInit()
HANDLE = pynvml.nvmlDeviceGetHandleByIndex(0)
previous_cpu = None


def host_metrics():
    global previous_cpu
    # Read host procfs through a read-only mount, not the container memory limit.
    root = Path('/host/proc') if Path('/host/proc/stat').exists() else Path('/proc')
    values = list(map(int, (root/'stat').read_text().splitlines()[0].split()[1:9]))
    total, idle = sum(values), values[3]+values[4]
    cpu = 0.0
    if previous_cpu and total > previous_cpu[0]:
        cpu = 100*(1-(idle-previous_cpu[1])/(total-previous_cpu[0]))
    previous_cpu = (total, idle)
    memory = {line.split(':')[0]: int(line.split()[1]) for line in (root/'meminfo').read_text().splitlines()}
    return {'cpu_util_pct': max(0,min(100,cpu)),
            'ram_used_mb': (memory['MemTotal']-memory['MemAvailable'])/1024,
            'ram_total_mb': memory['MemTotal']/1024}


def snapshot():
    mem = pynvml.nvmlDeviceGetMemoryInfo(HANDLE)
    return dict(timestamp=time.time(), gpu_util_pct=pynvml.nvmlDeviceGetUtilizationRates(HANDLE).gpu,
                vram_used_mb=mem.used/2**20, vram_total_mb=mem.total/2**20,
                temp_c=pynvml.nvmlDeviceGetTemperature(HANDLE,0),
                power_w=pynvml.nvmlDeviceGetPowerUsage(HANDLE)/1000, **host_metrics())
