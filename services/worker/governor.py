import os

MAX_VRAM_MB = 5.2 * 1024
MAX_TEMP_C = min(95, int(os.getenv('GPU_MAX_TEMP_C', '95')))


def batch_size(configured, cuda_active, metrics, override=None):
    target = max(16, min(64, int(configured)))
    if override is not None:
        target = min(target, max(16, int(override)))
    if not cuda_active:
        return min(target, 16)
    used = float(metrics.get('vram_used_mb', 0))
    free = float(metrics.get('vram_free_mb', 0))
    temperature = float(metrics.get('temp_c', 0))
    headroom = MAX_VRAM_MB - used
    if temperature >= MAX_TEMP_C or headroom < 650 or free < 850:
        return 16
    if temperature >= 58 or headroom < 1400 or free < 1700:
        return min(32, target)
    return target
