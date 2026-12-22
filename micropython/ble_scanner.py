from micropython import const
import bluetooth
import time
import machine
import network
import json
from umqtt.simple import MQTTClient
import gc

from occupancy_estimator import OccupancyEstimator, WINDOW_MS
from config import SSID, PW, MQTT_ADDRESS, MQTT_PORT


# Bluetooth Event Constants
_IRQ_SCAN_RESULT = const(5)  # Event triggered when a BLE device is found during scanning
_IRQ_SCAN_DONE = const(6)    # Event triggered when scanning stops


MQTT_RETRY_MIN_MS = 1000
MQTT_RETRY_MAX_MS = 30000


WIFI_CONNECT_TIMEOUT_MS = 15000
WIFI_RETRY_MIN_MS = 1000
WIFI_RETRY_MAX_MS = 30000


DEVICE_NAME = "CARRIAGE_00"  # Name of the device for MQTT topics


def connect_wifi():
    wlan = network.WLAN(network.STA_IF)
    wlan.active(True)
    return wlan


def connect_mqtt():
    client_id = b"pico-" + machine.unique_id().hex().encode()
    client = MQTTClient(
        client_id,
        MQTT_ADDRESS,
        port=MQTT_PORT,
        keepalive=60,
    )
    client.connect()
    print("Connected to MQTT broker")
    return client


class BLEScanner:
    def __init__(self, wlan):
        self.ble = bluetooth.BLE()
        self.estimator = OccupancyEstimator()
        self.done = False
        self.wlan = wlan

        self.wifi_connecting = False
        self.wifi_deadline = 0
        self.wifi_retry_at = time.ticks_ms()
        self.wifi_retry_ms = WIFI_RETRY_MIN_MS

        self.mqtt = None
        self.mqtt_retry_at = time.ticks_ms()
        self.mqtt_retry_ms = MQTT_RETRY_MIN_MS


    def service_wifi(self, now):
        if self.wlan.isconnected():
            self.wifi_connecting = False
            self.wifi_retry_ms = WIFI_RETRY_MIN_MS
            return True

        if self.wifi_connecting:
            if time.ticks_diff(now, self.wifi_deadline) < 0:
                return False

            self.wifi_connecting = False
            print("Wi-Fi connection timed out")
            self.wifi_retry_at = time.ticks_add(now, self.wifi_retry_ms)
            self.wifi_retry_ms = min(
                self.wifi_retry_ms * 2, WIFI_RETRY_MAX_MS
            )
            return False

        if time.ticks_diff(now, self.wifi_retry_at) < 0:
            return False

        try:
            self.wlan.connect(SSID, PW)
        except OSError as exc:
            print("Wi-Fi connection failed:", exc)
            self.wifi_retry_at = time.ticks_add(now, self.wifi_retry_ms)
            self.wifi_retry_ms = min(
                self.wifi_retry_ms * 2, WIFI_RETRY_MAX_MS
            )
            return False

        self.wifi_connecting = True
        self.wifi_deadline = time.ticks_add(now, WIFI_CONNECT_TIMEOUT_MS)
        return False


    def discard_mqtt(self):
        client = self.mqtt
        self.mqtt = None

        if client is not None:
            try:
                client.disconnect()
            except OSError as exc:
                print("MQTT disconnect failed:", exc)


    def ensure_mqtt(self, now):
        if self.mqtt is not None:
            return

        if time.ticks_diff(now, self.mqtt_retry_at) < 0:
            return

        try:
            self.mqtt = connect_mqtt()
        except OSError as exc:
            print("MQTT connection failed:", exc)
            self.mqtt_retry_at = time.ticks_add(now, self.mqtt_retry_ms)
            self.mqtt_retry_ms = min(
                self.mqtt_retry_ms * 2, MQTT_RETRY_MAX_MS
            )
        else:
            self.mqtt_retry_ms = MQTT_RETRY_MIN_MS

    def bt_irq(self, event, data):
        if event == _IRQ_SCAN_RESULT:
            self.estimator.observe(data[1], data[3])
        elif event == _IRQ_SCAN_DONE:
            self.done = True

    def publish(self, payload):
        if self.mqtt is None:
            return
        try:
            topic = b"passengers/" + DEVICE_NAME.encode() + b"/devices"
            self.mqtt.publish(topic, json.dumps(payload).encode())
        except OSError as exc:
            print("MQTT publish failed:", exc)
            self.discard_mqtt()
            self.mqtt_retry_at = time.ticks_add(time.ticks_ms(), self.mqtt_retry_ms)
            self.mqtt_retry_ms = min(self.mqtt_retry_ms * 2, MQTT_RETRY_MAX_MS)

    def run(self):
        self.ble.active(True)
        self.ble.irq(self.bt_irq)
        print("Scanning for BLE devices ...")
        while True:
            now = time.ticks_ms()
            if self.service_wifi(now):
                self.ensure_mqtt(now)
            else:
                self.discard_mqtt()

            self.estimator.start_window()
            gc.collect()
            self.done = False
            start = time.ticks_ms()
            try:
                self.ble.gap_scan(WINDOW_MS, 30000, 30000, False)
                while not self.done:
                    if time.ticks_diff(time.ticks_ms(), start) > WINDOW_MS + 3000:
                        raise OSError("BLE scan timeout")
                    time.sleep_ms(25)
            except OSError as exc:
                # Discard partial scans and avoid carrying stale counts forward.
                print("BLE scan failed:", exc)
                self.ble.active(False)
                time.sleep_ms(500)
                self.ble.active(True)
                self.ble.irq(self.bt_irq)
                self.estimator = OccupancyEstimator()
                continue

            # Wi-Fi may have finished connecting during the first scan.
            if self.mqtt is None and self.wlan.isconnected():
                self.ensure_mqtt(time.ticks_ms())
            self.publish(self.estimator.payload())


if __name__ == "__main__":
    wlan = connect_wifi()
    scanner = BLEScanner(wlan)
    try:
        scanner.run()
    except KeyboardInterrupt:
        scanner.ble.active(False)
        print("Scanning stopped")
