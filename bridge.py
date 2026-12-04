#!/usr/bin/env python3
"""Bluetooth Classic ELM327 -> TCP bridge for macOS.

Opens the scanner's RFCOMM channel directly through IOBluetooth (skipping the
/dev/cu.* serial port, which goes deaf after one session) and serves it on TCP
port 35000, the port WiFi ELM327 dongles use, so any OBD tool that speaks to a
WiFi dongle can talk to a Bluetooth one.

  python bridge.py --addr 00-11-22-33-44-55          listen on 127.0.0.1:35000
  python bridge.py --addr 00-11-22-33-44-55 --lan    listen on 0.0.0.0:35000 (a phone app on your WiFi)

The address can also come from the ELM327_ADDR environment variable.
Find it with `blueutil --paired`. One client at a time. Ctrl-C to stop.
"""

import argparse
import os
import queue
import select
import socket
import subprocess
import sys
import threading

from Foundation import NSDate, NSObject, NSRunLoop
from IOBluetooth import IOBluetoothDevice

PORT = 35000

to_car = queue.Queue()      # bytes from the TCP client, written to RFCOMM on the main thread
client = {"sock": None}
lock = threading.Lock()
state = {"closed": False}


class Delegate(NSObject):
    def rfcommChannelData_data_length_(self, chan, data, length):
        try:
            payload = bytes(data.as_buffer(length))
        except AttributeError:
            payload = bytes(data[:length])
        with lock:
            s = client["sock"]
        if s:
            try:
                s.sendall(payload)
            except OSError:
                pass

    def rfcommChannelClosed_(self, chan):
        state["closed"] = True


def pump(secs):
    NSRunLoop.currentRunLoop().runUntilDate_(NSDate.dateWithTimeIntervalSinceNow_(secs))


def open_channel(addr, channel):
    # Drop any link macOS's serial driver is holding, then open the channel ourselves.
    subprocess.run(["blueutil", "--disconnect", addr], capture_output=True)
    pump(3)
    dev = IOBluetoothDevice.deviceWithAddressString_(addr)
    if dev is None:
        sys.exit(f"No Bluetooth device at {addr}. Pair it first (System Settings > Bluetooth), then check `blueutil --paired`.")
    delegate = Delegate.alloc().init()
    status, chan = dev.openRFCOMMChannelSync_withChannelID_delegate_(None, channel, delegate)
    if status != 0 or chan is None:
        sys.exit(f"RFCOMM open failed (status {status}). Is the scanner plugged in and the key at ON?")
    return chan, delegate


def serve(host):
    srv = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    srv.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    srv.bind((host, PORT))
    srv.listen(1)
    print(f"Bridge listening on {host}:{PORT}", flush=True)
    while True:
        s, peer = srv.accept()
        s.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
        print(f"client connected: {peer[0]}", flush=True)
        with lock:
            client["sock"] = s
        while True:
            r, _, _ = select.select([s], [], [], 0.5)
            if not r:
                continue
            try:
                data = s.recv(4096)
            except OSError:
                data = b""
            if not data:
                break
            to_car.put(data)
        with lock:
            client["sock"] = None
        s.close()
        print("client disconnected", flush=True)


def main():
    ap = argparse.ArgumentParser(description="Bluetooth Classic ELM327 -> TCP bridge for macOS")
    ap.add_argument("--addr", default=os.environ.get("ELM327_ADDR"), help="scanner Bluetooth address, e.g. 00-11-22-33-44-55 (or set ELM327_ADDR)")
    ap.add_argument("--channel", type=int, default=1, help="RFCOMM channel (default 1, the usual SPP channel)")
    ap.add_argument("--lan", action="store_true", help="listen on 0.0.0.0 instead of 127.0.0.1")
    a = ap.parse_args()
    if not a.addr:
        ap.error("give the scanner's address with --addr or ELM327_ADDR (find it with `blueutil --paired`)")
    host = "0.0.0.0" if a.lan else "127.0.0.1"
    chan, delegate = open_channel(a.addr, a.channel)  # keep delegate referenced
    print(f"RFCOMM channel {a.channel} open to {a.addr}", flush=True)
    threading.Thread(target=serve, args=(host,), daemon=True).start()
    try:
        while not state["closed"]:
            while not to_car.empty():
                data = to_car.get_nowait()
                chan.writeSync_length_(data, len(data))
            pump(0.01)
        print("Scanner closed the channel (unplugged or powered off?). Restart the bridge.")
    except KeyboardInterrupt:
        pass
    finally:
        chan.closeChannel()
        pump(0.5)


if __name__ == "__main__":
    main()
