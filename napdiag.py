# SPDX-License-Identifier: GPL-3.0-only
"""Read-only NAP diagnostics; dynamic counters are not configuration."""
from pathlib import Path
NAP=Path('/sys/devices/system/cpu/nap')
CONFIG=('power_profile','prewake')
def capture():
    out={}
    for key in (*CONFIG,'structure','latency','stats'):
        try: out[key]=(NAP/key).read_text().strip()
        except OSError: pass
    return out

def config_changed(baseline,*samples):
    for key in CONFIG:
        expected=baseline.get(str(NAP/key))
        if any(s.get(key)!=expected for s in samples): return True
    return False
