# SPDX-License-Identifier: GPL-3.0-only
"""Read-only NAP diagnostics; dynamic counters are not configuration."""
from pathlib import Path
NAP=Path('/sys/devices/system/cpu/nap')
CONFIG=('power_profile','prewake')
UNREADABLE='[unreadable]'

def capture():
    out={}
    for key in (*CONFIG,'structure','latency','stats'):
        try: out[key]=(NAP/key).read_text().strip()
        except FileNotFoundError: pass
        except (OSError,UnicodeError): out[key]=UNREADABLE
    return out

def configuration(sample=None):
    if sample is None: sample=capture()
    return {str(NAP/key):sample[key] for key in CONFIG if key in sample}

def config_changed(baseline,*samples):
    for key in CONFIG:
        expected=baseline.get(str(NAP/key))
        if expected==UNREADABLE or any(s.get(key)==UNREADABLE or s.get(key)!=expected for s in samples): return True
    return False

def description():
    s=capture()
    return 'NAP: '+', '.join(f'{key}={s.get(key,"not available")}' for key in CONFIG)
