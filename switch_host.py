#!/usr/bin/env python3
import hid, sys, time
host = int(sys.argv[1])
devices = [(0xB35B, 'MX Keys', 0x09), (0xB023, 'MX Master 3', 0x0A)]
for pid, name, feat_idx in devices:
    devs = hid.enumerate(0x046D, pid)
    path = None
    for d in devs:
        if d.get('usage_page', 0) == 0xFF43:
            path = d['path']
            break
    if not path:
        continue
    try:
        h = hid.device()
        h.open_path(path)
        h.set_nonblocking(1)
        msg = [0x11, 0xFF, feat_idx, 0x1E, host] + [0]*15
        h.write(msg)
        h.close()
    except:
        pass
    time.sleep(0.1)
