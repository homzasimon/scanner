"""Track the signal from one Wi-Fi access point on Linux."""
import argparse
import os
import re
import shutil
import statistics
import subprocess
import time
from collections import deque


def iw(*args, scan=False):
    command = ["iw", *args]
    if scan and os.geteuid() != 0:
        command.insert(0, "sudo")
    try:
        result = subprocess.run(command, capture_output=True, text=True,
                                errors="replace", timeout=45,
                                env={**os.environ, "LC_ALL": "C"})
    except subprocess.TimeoutExpired:
        raise RuntimeError("The scan timed out. Check that Wi-Fi is enabled.") from None
    if result.returncode:
        raise RuntimeError(result.stderr.strip() or "iw failed.")
    return result.stdout


def scan_points(interface, frequency=None):
    args = ["dev", interface, "scan"]
    if frequency:
        args += ["freq", frequency]
    start = time.monotonic()
    output = iw(*args, "passive", scan=True)
    elapsed_ms = (time.monotonic() - start) * 1000
    points = {}
    for block in re.split(r"(?m)^BSS ", output)[1:]:
        address = re.match(r"(?:[\da-fA-F]{2}:){5}[\da-fA-F]{2}\b", block)
        signal = re.search(r"(?m)^\s*signal: (-?[\d.]+) dBm", block)
        freq = re.search(r"(?m)^\s*freq: (\d+)", block)
        age = re.search(r"(?m)^\s*last seen: (\d+) ms ago", block)
        if not (address and signal and freq and age):
            continue
        if int(age[1]) > elapsed_ms + 50:
            continue
        name = re.search(r"(?m)^[ \t]*SSID: ?([^\r\n]*)", block)
        ssid = "".join(c for c in name[1] if c.isprintable()) if name else ""
        points[address[0].lower()] = (ssid or "<hidden>", freq[1], float(signal[1]))
    return points


def choose(items):
    while True:
        answer = input("Choose a number: ").strip()
        if answer.isascii() and answer.isdigit() and len(answer) <= 6:
            index = int(answer) - 1
            if 0 <= index < len(items):
                return items[index]
        print(f"Enter a number from 1 to {len(items)}.")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--reference", type=float, default=-40, metavar="DBM",
                        help="signal measured 1 metre from this AP (default guess: -40)")
    parser.add_argument("--exponent", type=float, default=3, metavar="N",
                        help="path-loss exponent (default indoor guess: 3)")
    args = parser.parse_args()
    if not (-110 <= args.reference <= 0 and 1 <= args.exponent <= 6):
        parser.error("Use a reference from -110 to 0 dBm and an exponent from 1 to 6.")
    if not shutil.which("iw"):
        raise RuntimeError("Install iw with: sudo apt install iw")
    devices = re.findall(r"(?m)^\s*Interface (\S+)", iw("dev"))
    if not devices:
        raise RuntimeError("No Wi-Fi interface found. Enable your Wi-Fi adapter.")
    interface = devices[0]
    if len(devices) > 1:
        for i, device in enumerate(devices, 1):
            print(f"{i}. {device}")
        interface = choose(devices)

    if os.geteuid() != 0 and subprocess.run(["sudo", "-v"]).returncode:
        raise RuntimeError("The Wi-Fi scan needs sudo access.")
    print(f"Scanning on {interface} ...", flush=True)
    points = scan_points(interface)
    if not points:
        raise RuntimeError("No fresh Wi-Fi readings in dBm. Check the adapter and retry.")
    addresses = sorted(points, key=lambda a: points[a][2], reverse=True)
    for i, address in enumerate(addresses, 1):
        name, freq, signal = points[address]
        print(f"{i:2}. {signal:5.0f} dBm  {freq} MHz  {address}  {name}")
    target = choose(addresses)
    name, freq, _ = points[target]
    print(f"Tracking {name} ({target}). Ctrl+C stops. Distance is a rough estimate.")
    samples = deque(maxlen=6)
    misses = 0
    while True:
        try:
            point = scan_points(interface, None if misses >= 2 else freq).get(target)
        except RuntimeError as err:
            if "busy" not in str(err).lower() and "timed out" not in str(err).lower():
                raise
            print(f"Scan unavailable. Retrying. {err}", flush=True)
            point = None
        if point is None:
            misses += 1
            samples.clear()
            print("No fresh signal from the selected access point.", flush=True)
        else:
            _, freq, raw = point
            misses = 0
            samples.append(raw)
            readings = list(samples)
            level = statistics.median(readings[-3:])
            trend = "sampling"
            if len(readings) == 6:
                change = level - statistics.median(readings[:3])
                trend = "stronger" if change >= 3 else "weaker" if change <= -3 else "steady"
            metres = 10 ** ((args.reference - level) / (10 * args.exponent))
            bars = max(0, min(20, round((level + 95) / 3)))
            print(f"{time.strftime('%H:%M:%S')}  [{('#' * bars):20}]  "
                  f"{raw:5.0f} dBm  {trend:8}  ~{metres:.1f} m", flush=True)
        time.sleep(1)


if __name__ == "__main__":
    try:
        main()
    except (KeyboardInterrupt, EOFError):
        print("\nStopped.")
    except (OSError, RuntimeError) as error:
        raise SystemExit(str(error))
