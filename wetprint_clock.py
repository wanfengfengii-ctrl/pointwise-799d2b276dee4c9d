import json
import os
from pathlib import Path


CLOCK_FILES = {"teaching": "WETPRINT_TEACHING_CLOCKS", "bench": "WETPRINT_BENCH_CLOCKS"}


def _read_file(station):
    filename = os.environ.get(CLOCK_FILES[station])
    if not filename:
        return {}
    try:
        available = json.loads(Path(filename).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return available if isinstance(available, dict) else {}


def _clean(device, reading):
    if not isinstance(reading, dict):
        return None
    run = reading.get("run")
    second = reading.get("second")
    if not isinstance(run, str) or not run or type(second) is not int or second < 0:
        return None
    return {"device": device, "run": run, "second": second}


def read_clock(station, device):
    """Read a simulated instrument currently visible at the specified station."""
    return _clean(device, _read_file(station).get(device))


def read_devices(station):
    """Read every valid instrument currently visible at the specified station."""
    visible = {}
    for device, reading in _read_file(station).items():
        if isinstance(device, str) and device:
            cleaned = _clean(device, reading)
            if cleaned is not None:
                visible[device] = cleaned
    return visible
