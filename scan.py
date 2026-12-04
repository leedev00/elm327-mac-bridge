#!/usr/bin/env python3
"""OBD-II helper for a Bluetooth ELM327 on macOS. Uses bridge.py when it's running, a serial port otherwise.

  scan.py ports            list serial ports (the paired scanner shows up as /dev/cu.*)
  scan.py codes            battery voltage, MIL status, stored / pending / freeze-frame codes
  scan.py crank [secs]     print RPM + voltage live while someone cranks (default 20 s)
  scan.py all [secs]       codes, then a crank window, on one connection

Add --port /dev/cu.XXXX to any command if auto-detect picks wrong.
"""
import glob
import sys
import time

import obd

HINTS = ("obd", "elm", "panlong", "v-link", "vlink", "car", "scan")
SKIP = ("bluetooth-incoming-port", "debug-console", "wlan-debug")

# Codes worth calling out for a crank-no-start GM car.
KNOWN = {
    "P1631": "Theft deterrent fuel enable signal not correct -> Passlock is blocking fuel",
    "P1626": "Theft deterrent fuel enable signal not received -> Passlock / BCM link",
    "P0335": "Crank position sensor circuit -> engine can't see itself turning",
    "P0336": "Crank position sensor range/performance",
    "P0340": "Cam position sensor circuit",
    "P0230": "Fuel pump primary circuit -> pump relay / wiring",
    "P0627": "Fuel pump control circuit open",
    "P0601": "ECM memory checksum -> computer itself",
}


def ports():
    found = [p for p in sorted(glob.glob("/dev/cu.*")) if not any(s in p.lower() for s in SKIP)]
    return found


BRIDGE = "socket://127.0.0.1:35000"


def bridge_up():
    import socket
    try:
        socket.create_connection(("127.0.0.1", 35000), timeout=0.5).close()
        return True
    except OSError:
        return False


def pick_port():
    if "--port" in sys.argv:
        return sys.argv[sys.argv.index("--port") + 1]
    if bridge_up():
        return BRIDGE
    cands = ports()
    for p in cands:
        if any(h in p.lower() for h in HINTS):
            return p
    return cands[0] if cands else None


def connect():
    port = pick_port()
    if not port:
        sys.exit("No scanner port found. Start bridge.py, or pair it in System Settings > Bluetooth (the PIN is usually 1234), key ON, then retry.")
    print(f"Connecting on {port} ...")
    baud = 38400 if port.startswith("socket://") else None  # no auto-baud over the bridge
    conn = obd.OBD(port, baudrate=baud, fast=False, timeout=5)
    if not conn.is_connected():
        sys.exit(f"Couldn't talk to the car (status: {conn.status()}). Key at ON? Scanner light on?")
    print(f"Connected: {conn.status()}  protocol {conn.protocol_name()}\n")
    return conn


def show_codes(label, resp):
    if resp.is_null():
        print(f"{label}: no response")
        return
    codes = resp.value or []
    print(f"{label}: {len(codes)}")
    for code, desc in codes:
        note = KNOWN.get(code)
        print(f"  {code}  {desc or ''}")
        if note:
            print(f"         ^ {note}")


def cmd_codes(conn=None):
    keep = conn is not None
    conn = conn or connect()
    v = conn.query(obd.commands.ELM_VOLTAGE)
    print(f"Battery (at OBD port): {v.value if not v.is_null() else 'n/a'}")
    st = conn.query(obd.commands.STATUS)
    if not st.is_null():
        print(f"Check engine light commanded: {'ON' if st.value.MIL else 'off'}   stored DTC count: {st.value.DTC_count}")
    print()
    show_codes("Stored codes (mode 03)", conn.query(obd.commands.GET_DTC))
    show_codes("Pending codes (mode 07)", conn.query(obd.commands.GET_CURRENT_DTC))
    fz = conn.query(obd.commands.FREEZE_DTC)
    if not fz.is_null() and fz.value:
        print(f"Freeze frame triggered by: {fz.value}")
    if not keep:
        conn.close()


def cmd_crank(secs, conn=None):
    conn = conn or connect()
    print(f"Watching RPM + voltage for {secs}s. Crank it now.\n")
    end = time.time() + secs
    while time.time() < end:
        r = conn.query(obd.commands.RPM)
        v = conn.query(obd.commands.ELM_VOLTAGE)
        rpm = f"{r.value.magnitude:6.0f} rpm" if not r.is_null() else "   rpm n/a"
        volt = f"{v.value.magnitude:5.2f} V" if not v.is_null() else "  V n/a"
        print(f"{time.strftime('%H:%M:%S')}  {rpm}  {volt}", flush=True)
        time.sleep(0.3)
    conn.close()


if __name__ == "__main__":
    args = [a for a in sys.argv[1:] if not a.startswith("/dev/") and a != "--port"]
    cmd = args[0] if args else "codes"
    if cmd == "ports":
        print("\n".join(ports()) or "(none)")
    elif cmd == "codes":
        cmd_codes()
    elif cmd == "crank":
        cmd_crank(int(args[1]) if len(args) > 1 else 20)
    elif cmd == "all":
        # One connection for everything: this clone goes deaf after the first close.
        c = connect()
        cmd_codes(c)
        print("\n--- crank window opens in 5 s ---", flush=True)
        time.sleep(5)
        cmd_crank(int(args[1]) if len(args) > 1 else 30, c)
    else:
        print(__doc__)
