# SPDX-License-Identifier: GPL-3.0-only
"""Read fixed powercap domains at Desktop Light phase boundaries."""
import json
from pathlib import Path
import re
import socket
import sys
import time


def counters(root=Path('/sys/class/powercap')):
    """Select one usable interface per physical domain, in stable priority order."""
    candidates={}
    for name in list(root.glob('*/name'))+list(root.glob('*/*/name')):
        try:
            key=name.read_text().strip()
            if not re.fullmatch(r'package-\d+|psys',key):
                continue
            folder=name.parent.resolve()
            options=candidates.setdefault(key,{})
            rank={'intel-rapl':0,'intel-rapl-mmio':1}.get(folder.name.split(':')[0],2)
            maximum=int((folder/'max_energy_range_uj').read_text())
            meter=folder/'energy_uj'
            if maximum>0 and 0<=int(meter.read_text())<=maximum:
                options[(rank,str(folder))]=(meter,maximum)
        except (OSError,ValueError,RuntimeError):
            continue
    chosen={k:options[min(options)] for k,options in sorted(candidates.items()) if options}
    # Avoid reporting partial package totals on multi-socket systems.
    if any(not options for k,options in candidates.items() if k!='psys'):
        chosen={k:v for k,v in chosen.items() if k=='psys'}
    return chosen


def sources(paths):
    return {k:p.parent.name for k,(p,_) in paths.items()}


def relay(channel,paths):
    channel.settimeout(240)
    with channel.makefile('rb') as reader:
        channel.sendall(b'G')
        samples=[]
        for phase in 'PAPAPAPAPAPE':
            if reader.readline(3)!=(phase+'\n').encode():
                raise ValueError('Incomplete Desktop Light phase sequence')
            if paths:
                values={}
                for k,(p,_) in paths.items():
                    try:
                        values[k]=int(p.read_text())
                    except (OSError,ValueError):
                        values[k]=None
                samples.append([phase,time.monotonic_ns(),values])
            channel.sendall(b'K')
        line=reader.readline(65536)
        if not line.endswith(b'\n'):
            raise ValueError('Incomplete Desktop Light trace')
        result=json.loads(line)
        result['powercap']={'max_uj':{k:v for k,(_,v) in paths.items()},
                            'sources':sources(paths),'samples':samples}
        return result


if __name__=='__main__':
    with socket.socket(fileno=0) as channel:
        print(json.dumps(relay(channel,counters()),allow_nan=False))
