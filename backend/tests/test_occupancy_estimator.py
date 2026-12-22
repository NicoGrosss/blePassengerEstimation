import json
import sqlite3
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "micropython"))

from occupancy_estimator import OccupancyEstimator
from src.mqtt_client import parse_message, parse_snapshot
from src.storage import SQLiteStore


TOPIC = "passengers/CARRIAGE_00/devices"


class OccupancyTests(unittest.TestCase):
    def setUp(self):
        self.estimator = OccupancyEstimator()

    def scan(self, n):
        self.estimator.start_window()
        for i in range(n):
            self.estimator.observe(i.to_bytes(6, "big"), -70)
        return self.estimator.finish()

    def test_last_valid_per_address(self):
        addr = bytearray(6)
        for rssi in (-50, -71, 127):
            self.estimator.observe(addr, rssi)
        addr[0] = 1
        self.estimator.observe(addr, -70)
        self.estimator.observe(addr, 127)
        self.assertEqual(len(self.estimator.seen), 2)
        self.assertEqual(self.estimator.finish()["filtered_count"], 1)

    def test_exact_boundaries_and_eviction(self):
        for n, level in [(64, 0), (65, 1), (109, 1), (110, 2), (129, 2), (130, 3)]:
            self.estimator = OccupancyEstimator()
            self.assertEqual(self.scan(n)["crowd_level"], level)
        self.assertEqual(self.scan(129)["crowd_level"], 2)
        self.assertEqual(self.scan(130)["window_sum"], 389)
        self.assertEqual(self.scan(130)["crowd_level"], 2)
        self.assertEqual(self.scan(130)["crowd_level"], 3)

    def test_incomplete_scans(self):
        self.scan(100)
        self.assertEqual(self.scan(0)["crowd_level"], -1)
        capped = self.scan(513)
        self.assertEqual((capped["crowd_level"], capped["capped"]), (-1, 1))
        self.assertEqual(self.scan(40)["window_count"], 1)
        self.estimator.start_window()
        self.estimator.observe(b"abcdef", 127)
        self.assertEqual(self.estimator.finish()["crowd_level"], -1)

    def test_scanner_to_backend(self):
        # Run the Pico loop with a fake radio. A timeout must not publish
        # partial observations or carry the previous mean into the next scan.
        radio = Mock()
        mqtt = Mock()
        clock = Mock(ticks_ms=Mock(return_value=0), ticks_diff=lambda a, b: a - b)
        modules = {
            "micropython": Mock(const=lambda x: x),
            "bluetooth": Mock(BLE=Mock(return_value=radio)),
            "time": clock,
            "machine": Mock(unique_id=lambda: b"demo"),
            "network": Mock(),
            "umqtt": Mock(),
            "umqtt.simple": Mock(MQTTClient=Mock(return_value=mqtt)),
            "config": Mock(SSID="demo", PW="", MQTT_ADDRESS="localhost", MQTT_PORT=1883),
        }
        with patch.dict(sys.modules, modules):
            import ble_scanner

            scanner = ble_scanner.BLEScanner(Mock(isconnected=Mock(return_value=True)))
            rounds = iter([64, 66, 200, None, 130])

            def scan(duration, interval, window, active):
                self.assertEqual((duration, interval, window, active), (10000, 30000, 30000, False))
                n = next(rounds)
                if n is None:
                    raise OSError("simulated scan failure")
                for i in range(n):
                    scanner.bt_irq(5, (0, i.to_bytes(6, "big"), 0, -70, b""))
                scanner.bt_irq(6, ())

            radio.gap_scan.side_effect = scan
            with self.assertRaises(StopIteration):
                scanner.run()
        results = [parse_message(call.args[0].decode(), call.args[1])
                   for call in mqtt.publish.call_args_list]
        self.assertEqual([r[1] for r in results], [64, 66, 200, 130])
        self.assertEqual([r[2]["crowd_level"] for r in results], [0, 1, 2, 3])
        self.assertEqual([r[2]["window_count"] for r in results], [1, 2, 3, 1])

    def test_migration_history_and_old_messages(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "old.sqlite3"
            with sqlite3.connect(path) as db:
                db.execute("CREATE TABLE occupancy_snapshots (id INTEGER PRIMARY KEY, "
                           "carriage_id TEXT, device_count INTEGER, received_at TEXT)")
                db.execute("INSERT INTO occupancy_snapshots VALUES (1, 'A', 42, '2025-01-01')")
            db.close()
            store = SQLiteStore(path)
            store.initialize()
            store.initialize()
            self.assertNotIn("crowd_level", store.get_current("A"))
            old = b'{"count":17,"devices":[]}'
            self.assertEqual(parse_snapshot(TOPIC, old), ("CARRIAGE_00", 17))
            self.assertEqual(parse_message(TOPIC, old)[2], {})
            for i in range(250):
                self.estimator.observe(i.to_bytes(6, "big"), -70)
            data = self.estimator.payload()
            self.assertEqual(len(data["devices"]), 200)
            self.assertEqual(data["count"], 250)
            name, raw, estimate = parse_message(TOPIC, json.dumps(data).encode())
            snapshot = store.add_snapshot(name, raw, estimate=estimate)
            self.assertEqual(snapshot["filtered_count"], 250)
            self.assertEqual(snapshot["crowd_level"], 3)
            self.assertEqual(store.get_current(name), snapshot)
            self.assertEqual(store.get_history(name), [snapshot])
            self.assertEqual(store.list_carriages()[-1]["crowd_level"], 3)
            for key, invalid in [("window_count", 0), ("filtered_count", 251),
                                 ("window_sum", True), ("crowd_level", 4)]:
                with self.assertRaises(ValueError):
                    parse_message(TOPIC, json.dumps({**data, key: invalid}).encode())


if __name__ == "__main__":
    unittest.main()
