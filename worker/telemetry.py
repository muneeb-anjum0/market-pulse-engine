import time
import pynvml
pynvml.nvmlInit()
HANDLE=pynvml.nvmlDeviceGetHandleByIndex(0)
def snapshot():
    mem=pynvml.nvmlDeviceGetMemoryInfo(HANDLE)
    return dict(timestamp=time.time(),gpu_util_pct=pynvml.nvmlDeviceGetUtilizationRates(HANDLE).gpu,vram_used_mb=mem.used/2**20,vram_total_mb=mem.total/2**20,temp_c=pynvml.nvmlDeviceGetTemperature(HANDLE,0),power_w=pynvml.nvmlDeviceGetPowerUsage(HANDLE)/1000)
