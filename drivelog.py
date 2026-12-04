#!/usr/bin/env python3
"""Log RPM, voltage, coolant temp and speed to a CSV every ~2 s (through the bridge).

  drivelog.py [minutes]   default 60; writes logs/drive-YYYYmmdd-HHMM.csv

Start bridge.py first. Reconnects on its own if the car or scanner drops out.
"""

import csv
import os
import sys
import time

import obd

MINUTES = float(sys.argv[1]) if len(sys.argv) > 1 else 60
os.makedirs("logs", exist_ok=True)
path = time.strftime("logs/drive-%Y%m%d-%H%M.csv")

CMDS = [("rpm", obd.commands.RPM), ("volts", obd.commands.ELM_VOLTAGE),
        ("coolant_c", obd.commands.COOLANT_TEMP), ("speed_kph", obd.commands.SPEED)]


def connect():
    while True:
        c = obd.OBD("socket://127.0.0.1:35000", baudrate=38400, fast=False, timeout=5)
        if c.is_connected():
            return c
        c.close()
        time.sleep(5)


conn = connect()
end = time.time() + MINUTES * 60
with open(path, "w", newline="") as f:
    w = csv.writer(f)
    w.writerow(["time"] + [n for n, _ in CMDS])
    print(f"logging to {path}", flush=True)
    while time.time() < end:
        row = [time.strftime("%H:%M:%S")]
        for _, cmd in CMDS:
            r = conn.query(cmd)
            row.append("" if r.is_null() else round(r.value.magnitude, 1))
        w.writerow(row)
        f.flush()
        if all(v == "" for v in row[1:]):  # lost the car (engine off / scanner reset)
            conn.close()
            time.sleep(5)
            conn = connect()
        time.sleep(2)
conn.close()
