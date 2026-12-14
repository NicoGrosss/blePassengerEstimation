from micropython import const
import bluetooth
import time
from machine import Pin
import network
import json
from umqtt.simple import MQTTClient






# Bluetooth Event Constants
_IRQ_SCAN_RESULT = const(5)  # Event triggered when a BLE device is found during scanning
_IRQ_SCAN_DONE = const(6)    # Event triggered when scanning stops


# Device tracking constants
TRACKING_TIMEOUT_MS = 10000  # Time in milliseconds to consider a device as inactive
PUBLISH_INTERVAL_MS = 10000  # Time in milliseconds between MQTT publishes

SSID="YOUR_SSID"
PW="YOUR_PASSWORD"

MQTT_ADDRESS="MQTT_ADDRESS"
MQTT_PORT=1883

DEVICE_NAME = "CARRIAGE_00"  # Name of the device for MQTT topics

def connect_wifi():
    wlan = network.WLAN(network.STA_IF)
    wlan.active(True)

    if not wlan.isconnected():
        wlan.connect(SSID, PW)
        deadline = time.ticks_add(time.ticks_ms(), 15000)

        while not wlan.isconnected():
            if time.ticks_diff(deadline, time.ticks_ms()) <= 0:
                raise OSError("Wi-Fi connection timed out; status={}".format(wlan.status()))
            time.sleep_ms(250)

    print("Wi-Fi connected:", wlan.ifconfig()[0])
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
    """
    A Bluetooth Low Energy (BLE) scanner for the Raspberry Pi Pico W.

    This scanner operates in two modes:
    - 'discovery' mode: Scans for all nearby BLE devices and prints their MAC addresses.
    - 'track' mode: Continuously monitors for a specific MAC address and turns on an LED when detected.

    Attributes:
        mode (str): The scanning mode, either 'discovery' or 'track'.
        target_mac (str, optional): The MAC address of the target device in 'track' mode.
        last_seen (int): Timestamp of when the target device was last detected.
    """

    def __init__(self, device_tracker):
        """
        Initializes the BLE scanner.

        Args:
            mode (str): The mode to run the scanner in ('discovery' or 'track').
            target_mac (str, optional): The MAC address to track in 'track' mode.
        """
        self.ble = bluetooth.BLE()  # Initialize BLE interface
        self.device_tracker = device_tracker  # Instance of deviceTracker to manage active devices


    def bt_irq(self, event, data):
        """
        Bluetooth event handler, triggered on scan events.

        Args:
            event (int): The type of BLE event.
            data (tuple): Data associated with the event.
        """
        if event == _IRQ_SCAN_RESULT:
            addr_type, addr, adv_type, rssi, adv_data = data

            # Filter devices based on RSSI threshold (indicating proximity)

            addr_str = ':'.join(['{:02x}'.format(b) for b in addr])
            # print(f"MAC: {addr_str} | RSSI: {rssi}dB, time: {time.ticks_ms()}ms")
            self.device_tracker.update_device(addr_str, rssi, time.ticks_ms())

    def run(self):
        """
        Starts the BLE scanning process in the selected mode.
        Continuously scans for BLE devices .

        Scanning parameters:
        - duration_ms (int): Scans for 1 second per cycle.
        - interval_us (int): Time between scan cycles (30ms).
        - window_us (int): Active scan time within each cycle (30ms).
        - active (bool): Uses active scanning to request additional scan data.

        These values ensure:
        - Scanning does not **block other operations** in the loop.
        - The scan is **responsive** while allowing the CPU time to process other tasks.
        - Devices can be detected **frequently** while avoiding power starvation.
        """
        self.ble.active(True)  # Enable BLE
        self.ble.irq(self.bt_irq)  # Register event handler

        print(f"Scanning for BLE devices ...")
        remove_cycle = 0 # Counter to track cycles for removing inactive devices
        last_publish = time.ticks_ms()  # Timestamp of the last MQTT publish
        while True:
            # Start a BLE scan with a 1-second duration, scanning every 30ms
            # This prevents the loop from being blocked by scanning for too long.
            self.ble.gap_scan(1000, 30000, 30000, True)

            # In track mode, turn off LED if device is not detected for a while
            remove_cycle += 1
            if remove_cycle >= 50:  # Check for inactive devices every 10 cycles (~10 seconds)
                remove_cycle = 0
                print(self.device_tracker.active_devices)  # Print currently tracked devices
                # Remove inactive devices from tracking
                self.device_tracker.remove_inactive_devices()

            now = time.ticks_ms()
            if time.ticks_diff(now, last_publish) >= PUBLISH_INTERVAL_MS:
                devices = [
                    {"mac": mac, "rssi": info["RSSI"]}
                    for mac, info in self.device_tracker.active_devices.items()
                ]
                payload = {
                    "count": len(devices),
                    "devices": devices,
                }
                mqtt.publish(b"passengers/" + DEVICE_NAME.encode() + b"/devices", json.dumps(payload))
                last_publish = now
            time.sleep_ms(100)  # Short delay to avoid excessive CPU usage and allow other operations


class deviceTracker:
    """
    A class to track active devices based on their MAC addresses.
    """
    def __init__(self):
        self.active_devices = {}  # Dictionary to store active devices and their last seen timestamps


    def update_device(self, mac_address, RSSI, timestamp):
        """
        Updates the last seen timestamp of a device.

        Args:
            mac_address (str): The MAC address of the device.
            RSSI (int): The received signal strength indicator of the device.
            timestamp (int): The current timestamp in milliseconds.
        """
        self.active_devices[mac_address] = {
            "RSSI": RSSI,
            "last_seen": timestamp
        }


    def remove_inactive_devices(self):
        """
        Removes devices that have not been seen for a specified timeout period.
        """
        current_time = time.ticks_ms()
        inactive_devices = [mac for mac, info in self.active_devices.items()
                            if time.ticks_diff(current_time, info["last_seen"]) > TRACKING_TIMEOUT_MS]

        for mac in inactive_devices:
            del self.active_devices[mac]
            print(f"Device {mac} removed due to inactivity.")




if __name__ == "__main__":
    try:
        wlan = connect_wifi()
        mqtt = connect_mqtt()

        # To track a specific device (replace with discovered MAC address)
        # scanner = BLEScanner(mode="track", target_mac="aa:bb:cc:dd:ee:ff")

        device_tracker = deviceTracker()
        scanner = BLEScanner(device_tracker)
        scanner.run()

    except KeyboardInterrupt:
        scanner.ble.active(False)  # Disable BLE
        print("\nScanning stopped")
