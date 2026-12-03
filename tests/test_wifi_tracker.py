import io
import unittest
from contextlib import redirect_stdout
from unittest.mock import call, patch

import wifi_tracker as tracker


TARGET = "02:00:00:00:00:01"
OTHER = "02:00:00:00:00:02"


def scan_record(address, signal, age=12, name="Office", freq="2412"):
    return (
        f"BSS {address}(on wlan0)\n"
        f"\tfreq: {freq}\n\tsignal: {signal} dBm\n"
        f"\tlast seen: {age} ms ago\n\tSSID: {name}\n"
    )


class ScanTests(unittest.TestCase):
    def parse(self, output):
        with patch.object(tracker, "iw", return_value=output) as iw:
            with patch.object(tracker.time, "monotonic", side_effect=[10, 10.1]):
                result = tracker.scan_points("wlan0", "2412")
        iw.assert_called_once_with("dev", "wlan0", "scan", "freq", "2412", "passive", scan=True)
        return result

    def test_same_name_keeps_both_radios(self):
        points = self.parse(scan_record(TARGET, -44) + scan_record(OTHER, -72))
        self.assertEqual(points, {
            TARGET: ("Office", "2412", -44.0),
            OTHER: ("Office", "2412", -72.0),
        })

    def test_stale_observation_is_skipped(self):
        points = self.parse(scan_record(TARGET, -55) + scan_record(OTHER, -30, age=6000))
        self.assertEqual(set(points), {TARGET})

    def test_hidden_network_is_selectable(self):
        self.assertEqual(self.parse(scan_record(TARGET, -50, name=""))[TARGET][0], "<hidden>")

    def test_missing_dbm_is_skipped(self):
        self.assertEqual(self.parse(scan_record(TARGET, -55).replace("-55 dBm", "60/100")), {})


class TrackingTests(unittest.TestCase):
    def run_tracker(self, scans):
        output = io.StringIO()
        with patch.object(tracker.shutil, "which", return_value="/usr/sbin/iw"), \
             patch.object(tracker, "iw", return_value=" Interface wlan0\n"), \
             patch.object(tracker.os, "geteuid", return_value=0), \
             patch.object(tracker.time, "sleep"), \
             patch("sys.argv", ["wifi_tracker.py"]), \
             patch("builtins.input", return_value="1"), \
             patch.object(tracker, "scan_points", side_effect=[*scans, KeyboardInterrupt()]) as scan, \
             redirect_stdout(output), self.assertRaises(KeyboardInterrupt):
            tracker.main()
        return output.getvalue(), scan.call_args_list

    def test_trend_and_distance_follow_selected_radio(self):
        discovery = {TARGET: ("Office", "2412", -40), OTHER: ("Office", "5200", -65)}
        readings = [-70] * 3 + [-40] * 3 + [-70] * 3
        scans = [{TARGET: ("Office", "2412", dbm), OTHER: ("Office", "5200", -20)}
                 for dbm in readings]
        output, _ = self.run_tracker([discovery, *scans])
        self.assertRegex(output, r"-40 dBm\s+stronger\s+~1\.0 m")
        self.assertRegex(output, r"-70 dBm\s+weaker\s+~10\.0 m")

    def test_reacquires_target_on_new_channel(self):
        initial = {TARGET: ("Office", "2412", -40)}
        moved = {TARGET: ("Office", "5180", -55)}
        output, calls = self.run_tracker([initial, {}, {}, moved])
        self.assertEqual(output.count("No fresh signal"), 2)
        self.assertEqual(calls[-2:], [call("wlan0", None), call("wlan0", "5180")])
        self.assertRegex(output, r"-55 dBm\s+sampling")


if __name__ == "__main__":
    unittest.main()
