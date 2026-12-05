# elm327-mac-bridge

Use a cheap **Bluetooth Classic ELM327 OBD-II scanner** from a Mac, reliably.

Those blue $15 scanners are usually sold as "Android only." Mine was a "Panlong OBDII Diagnostic Scanner for Android." iPhones can't use Bluetooth Classic serial devices, and on a Mac they *almost* work: you pair, macOS creates a `/dev/cu.*` serial port, it works once... and then the port goes deaf.

## The finding

The scanner isn't the problem. **macOS's serial layer holds the Bluetooth link and stops passing data after the first session.** Re-pairing fixes it once, then it goes deaf again.

The fix: drop the link macOS is holding, then **open the RFCOMM channel directly** through IOBluetooth and serve it over TCP. `bridge.py` does that, on port 35000, the same port WiFi ELM327 dongles use. Anything that can talk to a WiFi dongle can now talk to your Bluetooth one. No re-pairing, run after run.

## What's here

| File | What it does |
|---|---|
| `bridge.py` | The Bluetooth → TCP bridge (`127.0.0.1:35000`, or `--lan` for a phone app on your WiFi) |
| `scan.py` | Battery voltage, check-engine status, stored and pending codes, and a live RPM + voltage view while you crank |
| `drivelog.py` | Logs RPM, voltage, coolant temperature and speed to a CSV every 2 seconds |

## Setup

```sh
brew install blueutil
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt
```

1. Plug the scanner into the car, key to ON.
2. Pair it once in **System Settings → Bluetooth** (the PIN is usually `1234`).
3. Find its address: `blueutil --paired`.

## Use

```sh
.venv/bin/python bridge.py --addr 00-11-22-33-44-55 &    # or: export ELM327_ADDR=...
.venv/bin/python scan.py codes                          # codes + battery
.venv/bin/python scan.py crank 30                       # crank the engine and watch RPM + voltage
.venv/bin/python scan.py all                            # both, on one connection
.venv/bin/python drivelog.py 30                         # log a 30-minute drive to logs/
```

If you unplug the scanner, the bridge exits. Just start it again.

## A real diagnosis with it

A car cranked but wouldn't start. The usual suspect for that model was the anti-theft system. The scanner showed **no codes** and no security light, but `scan.py crank` showed the battery **collapsing from 11.7 V to 5.9 V at about 60 rpm**. That's a dead battery, not a theft lockout. A proper jump started it, and the charging voltage read healthy afterward. 

## Tested on

- MacBook Pro, macOS
- A generic ELM327 v1.5 Bluetooth Classic scanner (SPP on RFCOMM channel 1)
- Two cars, a 2009 GM sedan and a recent Honda crossover, including streaming straight through an engine restart

## Not covered

- Bluetooth LE scanners. These use a different protocol, and this bridge isn't for them.
- Writing to the car. This only reads.
- Security: `--lan` exposes the scanner to your whole network with no login. Use it only on a network you trust.

## License

Apache 2.0. See [LICENSE](LICENSE) and [NOTICE](NOTICE).
