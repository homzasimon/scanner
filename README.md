# Wi-Fi Signal Tracker

Track a nearby Wi-Fi access point from a Linux terminal. Pick a radio from the scan results and walk with your laptop to see how its signal changes. The tracker uses passive scans and follows the selected BSSID (the radio's MAC address), so two access points with the same network name stay separate.

## Quick start on Ubuntu

Use a Wi-Fi adapter that supports scanning and reports signal strength in dBm. The Python script uses only the standard library and calls the Linux `iw` utility.

```bash
sudo apt install python3 iw git
git clone https://github.com/homzasimon/scanner.git
cd scanner
python3 wifi_tracker.py
```

If you have multiple wireless interfaces, choose the one to use. Enter your sudo password when prompted, then pick an access point by number. The list shows the strongest signals first. Press **Ctrl+C** to stop tracking.

## Read the signal

An example tracking line looks like this:

```text
14:25:08  [###############     ]    -50 dBm  stronger  ~2.2 m
```

| Field | How to read it |
| --- | --- |
| dBm | The latest signal reading. A change from −70 to −55 dBm means the signal got stronger. |
| Bar | A visual summary based on the median of up to three recent readings. |
| Trend | After six readings, the tracker compares the newest three with the previous three. A median change of at least 3 dB registers as stronger or weaker. |
| Metres | A rough estimate calculated from the smoothed signal. Walls and antenna orientation can change it even when you stand still. |

Walk a few steps and pause for several scans. The tracker waits one second between scans. If it misses the selected radio twice, it searches all channels so it can find the same radio again after a channel change.

## Calibrate the distance estimate

The defaults assume −40 dBm at one metre and a path-loss exponent of 3. To calibrate the reference for your router, stand one metre away, collect several readings, and use their median. For a median of −36 dBm, run:

```bash
python3 wifi_tracker.py --reference -36
```

Select the same BSSID again. Run `python3 wifi_tracker.py --help` for all options, including the path-loss exponent.

## Tests

```bash
python3 -m unittest discover -s tests -v
```

The tests use simulated scans and run without a Wi-Fi adapter or sudo. GitHub Actions runs them on pushes and pull requests.

## License

[MIT License](LICENSE)
