"""
Simulated temperature sensor. Publishes one JSON reading every few seconds.

  Phase 1:  python src/sensor.py
  Phase 2:  python src/sensor.py --auth
  Phase 3+: python src/sensor.py --auth --tls
"""
# ---------------------------------------------------------------------------
# STEP 1: Imports
# ---------------------------------------------------------------------------
import argparse                          # read command-line flags (--auth, --tls ...)
import json                              # turn the reading into JSON text
import random                            # make the fake temperature change a little
import time                              # sleep between readings
from datetime import datetime, timezone  # timestamp for each reading

# Shared code: the topic name, the common flags, and the connect function
from mqtt_common import TOPIC, add_common_args, connect_or_exit


def main():
    # -----------------------------------------------------------------------
    # STEP 2: Read the command-line options
    # -----------------------------------------------------------------------
    parser = argparse.ArgumentParser(description="Simulated temperature sensor")
    add_common_args(parser)                      # adds --auth and --tls
    parser.add_argument("--interval", type=float, default=2.0, help="seconds between readings")
    parser.add_argument("--sensor-id", default="lab1-temp-01")
    args = parser.parse_args()

    # -----------------------------------------------------------------------
    # STEP 3: Connect to the broker as the "sensor" role (PUBLISHER)
    # -----------------------------------------------------------------------
    client = connect_or_exit("sensor01-client", "sensor", args.auth, args.tls)

    # -----------------------------------------------------------------------
    # STEP 4: Loop forever, publishing one reading each time
    # -----------------------------------------------------------------------
    temp = 22.0                                  # starting temperature in °C
    try:
        while True:
            # 4a. Simulate a real sensor: drift by up to ±0.3 °C,
            #     but keep the value between 15 and 30 °C
            temp = min(30.0, max(15.0, temp + random.uniform(-0.3, 0.3)))

            # 4b. Build the message (payload)
            # Data minimisation: only what the dashboard needs. No location, no person.
            reading = {
                "sensor_id": args.sensor_id,
                "temp_c": round(temp, 2),
                "ts": datetime.now(timezone.utc).isoformat(timespec="seconds"),
            }

            # 4c. PUBLISH the reading to the topic.
            #     QoS 1 = "at least once": the broker must confirm with PUBACK.
            info = client.publish(TOPIC, json.dumps(reading), qos=1)
            info.wait_for_publish(timeout=5)     # wait for the broker's confirmation
            print(f"sent -> {TOPIC}: {reading}")

            # 4d. Wait before sending the next reading
            time.sleep(args.interval)

    # -----------------------------------------------------------------------
    # STEP 5: Stop cleanly when the user presses Ctrl+C
    # -----------------------------------------------------------------------
    except KeyboardInterrupt:
        print("\nsensor stopped")
    finally:
        client.disconnect()                      # send DISCONNECT to the broker
        client.loop_stop()                       # stop Paho's background thread


# Run main() only when this file is started directly (not when imported)
if __name__ == "__main__":
    main()
