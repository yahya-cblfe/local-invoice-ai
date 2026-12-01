#!/usr/bin/env python3
"""Print the first free TCP port on 127.0.0.1 starting at argv[1] (default 8765), so the launchers
never collide with another local program already using that port."""
import socket
import sys

start = int(sys.argv[1]) if len(sys.argv) > 1 else 8765
for port in range(start, start + 100):
    with socket.socket() as s:
        try:
            s.bind(("127.0.0.1", port))
        except OSError:
            continue
        print(port)
        break
else:
    sys.exit("no hay puertos libres")
