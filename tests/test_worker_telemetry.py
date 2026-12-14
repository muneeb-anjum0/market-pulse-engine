import importlib
import sys
from types import SimpleNamespace
import pytest


def test_host_cpu_deltas_and_available_memory(monkeypatch,tmp_path):
    monkeypatch.setitem(sys.modules,'pynvml',SimpleNamespace(nvmlInit=lambda:None,nvmlDeviceGetHandleByIndex=lambda index:0))
    telemetry=importlib.import_module('worker.telemetry')
    monkeypatch.setattr(telemetry,'Path',lambda value:tmp_path)
    monkeypatch.setattr(telemetry,'previous_cpu',None)
    (tmp_path/'stat').write_text('cpu 100 0 50 850 0 0 0 0\n')
    (tmp_path/'meminfo').write_text('MemTotal: 16384000 kB\nMemAvailable: 8192000 kB\n')
    first=telemetry.host_metrics()
    assert first['cpu_util_pct']==0
    assert first['ram_used_mb']==8000
    assert first['ram_total_mb']==16000
    (tmp_path/'stat').write_text('cpu 150 0 70 930 0 0 0 0\n')
    second=telemetry.host_metrics()
    assert second['cpu_util_pct']==pytest.approx(100*70/150)
