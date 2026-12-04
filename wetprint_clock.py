import json
import os
from pathlib import Path


CLOCK_FILES = {"teaching": "WETPRINT_TEACHING_CLOCKS", "bench": "WETPRINT_BENCH_CLOCKS"}


def read_clock(station, device):
    """Read a simulated instrument currently visible at the specified station."""
    filename = os.environ.get(CLOCK_FILES[station])
    if not filename:
        return None
    try:
        available = json.loads(Path(filename).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    if not isinstance(available, dict):
        return None
    reading = available.get(device)
    if not isinstance(reading, dict):
        return None
    run = reading.get("run")
    second = reading.get("second")
    if not isinstance(run, str) or not run or type(second) is not int or second < 0:
        return None
    return {"device": device, "run": run, "second": second}
