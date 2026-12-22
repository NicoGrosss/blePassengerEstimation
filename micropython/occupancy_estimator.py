"""Pico 2 W: one distinct address per 10 s scan, then a three-scan mean."""

WINDOW_MS = 10000
MAX_ADDRESSES = 512
MAX_DEVICES_TO_PUBLISH = 200
RSSI_DBM = -70
BOUNDARIES = (65, 110, 130)
WINDOWS = 3


class OccupancyEstimator:
    def __init__(self):
        self.recent = []
        self.start_window()

    def start_window(self):
        self.seen = {}
        self.capped = False

    def observe(self, addr, rssi):
        # MicroPython reuses the IRQ buffer after this callback.
        key = bytes(addr)
        if key not in self.seen:
            if len(self.seen) >= MAX_ADDRESSES:
                self.capped = True
                return
            self.seen[key] = rssi
        elif -127 <= rssi <= 20:
            # Ignore unavailable RSSI (127) after a valid observation.
            self.seen[key] = rssi

    def finish(self):
        valid = 0
        filtered = 0
        for value in self.seen.values():
            if -127 <= value <= 20:
                valid += 1
                filtered += value >= RSSI_DBM

        usable = valid > 0 and not self.capped
        self.recent.append(filtered if usable else None)
        if len(self.recent) > WINDOWS:
            self.recent.pop(0)
        total = n = 0
        for count in self.recent:
            if count is not None:
                total += count
                n += 1

        # Compare the exact ratio before rounding for the display.
        level = -1
        if usable:
            level = sum(total >= n * limit for limit in BOUNDARIES)
        return {
            "filtered_count": filtered,
            "window_sum": total,
            "window_count": n,
            "crowd_level": level,
            "rssi_dbm": RSSI_DBM,
            "capped": int(self.capped),
        }

    def payload(self):
        # Compute on all addresses before truncating the MQTT device list.
        result = self.finish()
        devices = []
        for addr, rssi in self.seen.items():
            if len(devices) >= MAX_DEVICES_TO_PUBLISH:
                break
            mac = ":".join("%02x" % byte for byte in addr)
            devices.append({"mac": mac, "rssi": rssi})
        result["count"] = len(self.seen)
        result["devices"] = devices
        return result
