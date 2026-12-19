#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""
VBAN-Empfaenger als eigener Prozess (Hilfsprogramm fuer das VBANRadio-Plugin).

Aufruf:  vban2gst.py <port> <streamname|""> <flrig-host|""> <flrig-port>

* schreibt die PCM-Daten (ohne VBAN-Header) nach stdout -> in gst-launch-1.0 pipen
* misst den Spitzenpegel und schreibt ihn alle 50 ms nach /tmp/vbanradio_meter
  Format: "<audio_dBFS> <flrig_raw> <flrig_ok>"
* fragt (optional) den S-Meter-Wert von FLRIG per XML-RPC ab
Laeuft mit Python 2 und 3.
"""
import math
import os
import socket
import sys
import threading
import time
from array import array

try:
    import xmlrpc.client as xmlrpclib
except ImportError:
    import xmlrpclib

METER_FILE = "/tmp/vbanradio_meter"

port = int(sys.argv[1])
want = sys.argv[2].encode("latin-1") if len(sys.argv) > 2 else b""
flrig_host = sys.argv[3] if len(sys.argv) > 3 else ""
flrig_port = int(sys.argv[4]) if len(sys.argv) > 4 else 12345

out = getattr(sys.stdout, "buffer", sys.stdout)
flrig = {"raw": 0.0, "ok": 0}


def flrig_loop():
    proxy = xmlrpclib.ServerProxy("http://%s:%d" % (flrig_host, flrig_port))
    while True:
        try:
            flrig["raw"] = float(proxy.rig.get_smeter())
            flrig["ok"] = 1
        except Exception:
            flrig["ok"] = 0
            time.sleep(1.0)
        time.sleep(0.12)


def write_meter(db):
    tmp = METER_FILE + ".tmp"
    try:
        with open(tmp, "w") as f:
            f.write("%.1f %.1f %d\n" % (db, flrig["raw"], flrig["ok"]))
        os.rename(tmp, METER_FILE)
    except Exception:
        pass


if flrig_host:
    t = threading.Thread(target=flrig_loop)
    t.daemon = True
    t.start()

sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
sock.bind(("0.0.0.0", port))
sock.settimeout(0.1)

peak, last_pkt, last_write = 0, 0.0, 0.0
while True:
    try:
        data, _ = sock.recvfrom(4096)
    except socket.timeout:
        data = None
    except socket.error:
        break
    now = time.time()
    if (data and len(data) > 28 and data[0:4] == b"VBAN"
            and (bytearray(data[4:5])[0] & 0xE0) == 0):
        if not want or data[8:24].split(b"\x00", 1)[0] == want:
            payload = data[28:]
            try:
                out.write(payload)
                out.flush()
            except (IOError, OSError, ValueError):
                break                       # gst-launch ist weg -> sauber beenden
            last_pkt = now
            try:
                a = array("h")
                payload = payload[:len(payload) // 2 * 2]
                if hasattr(a, "frombytes"):
                    a.frombytes(payload)
                else:
                    a.fromstring(payload)
                if sys.byteorder == "big":
                    a.byteswap()
                if len(a):
                    p = max(max(a), -min(a))
                    if p > peak:
                        peak = p
            except Exception:
                pass
    if now - last_write >= 0.05:
        db = -120.0 if now - last_pkt > 1.0 else 20.0 * math.log10(max(peak, 1) / 32768.0)
        write_meter(db)
        peak, last_write = 0, now

try:
    os.remove(METER_FILE)
except Exception:
    pass
