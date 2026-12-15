from services.worker.governor import MAX_TEMP_C, MAX_VRAM_MB, batch_size


def test_gpu_batch_size_scales_with_thermal_and_vram_headroom():
    metrics = {'vram_used_mb': 2500, 'vram_free_mb': 3500, 'temp_c': 48}
    assert batch_size(64, True, metrics) == 64
    assert batch_size(64, True, {**metrics, 'temp_c': 60}) == 32
    assert batch_size(64, True, {**metrics, 'temp_c': MAX_TEMP_C}) == 16
    assert batch_size(64, True, {**metrics, 'vram_used_mb': MAX_VRAM_MB - 500}) == 16


def test_cpu_worker_uses_a_small_bounded_batch():
    assert batch_size(64, False, {}) == 16
