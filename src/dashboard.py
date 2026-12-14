"""
Terminal dashboard. Subscribes to sensors/# and prints each reading.
Add --save to keep readings in data/readings.csv (see purge_old_data.py for retention).

  Phase 1:  python src/dashboard.py
  Phase 2:  python src/dashboard.py --auth
  Phase 3+: python src/dashboard.py --auth --tls --save
"""
# ---------------------------------------------------------------------------
# STEP 1: Imports
# ---------------------------------------------------------------------------
import argparse     # command-line flags
import csv          # save readings to a CSV file
import json         # decode the JSON message from the sensor
import time         # keep the program alive

from mqtt_common import ROOT, add_common_args, connect_or_exit

# ---------------------------------------------------------------------------
# STEP 2: Settings
# ---------------------------------------------------------------------------
# "#" is the MQTT multi-level wildcard: receive EVERY topic under sensors/
TOPIC_FILTER = "sensors/#"
DATA_FILE = ROOT / "data" / "readings.csv"           # where --save writes
FIELDS = ["ts", "sensor_id", "temp_c", "topic"]      # CSV column names


# ---------------------------------------------------------------------------
# STEP 3: Helper to append one reading to the CSV file
# ---------------------------------------------------------------------------
def save_row(row):
    DATA_FILE.parent.mkdir(exist_ok=True)            # create data/ if missing
    is_new = not DATA_FILE.exists()                  # new file needs a header row
    with DATA_FILE.open("a", newline="") as f:       # "a" = append, keep old rows
        writer = csv.DictWriter(f, fieldnames=FIELDS)
        if is_new:
            writer.writeheader()
        writer.writerow(row)


def main():
    # -----------------------------------------------------------------------
    # STEP 4: Read command-line options
    # -----------------------------------------------------------------------
    parser = argparse.ArgumentParser(description="Temperature dashboard")
    add_common_args(parser)                          # adds --auth and --tls
    parser.add_argument("--save", action="store_true", help="append readings to data/readings.csv")
    args = parser.parse_args()

    # -----------------------------------------------------------------------
    # STEP 5: Connect to the broker as the "dashboard" role (SUBSCRIBER)
    # -----------------------------------------------------------------------
    client = connect_or_exit("dashboard-client", "dashboard", args.auth, args.tls)

    # -----------------------------------------------------------------------
    # STEP 6: Callbacks. Paho calls these automatically when packets arrive.
    # -----------------------------------------------------------------------
    # 6a. Called when the broker answers our SUBSCRIBE (SUBACK packet)
    def on_subscribe(c, userdata, mid, reason_codes, properties):
        for rc in reason_codes:
            if rc.is_failure:
                print(f"subscribe to {TOPIC_FILTER} DENIED: {rc}")
            else:
                print(f"subscribed to {TOPIC_FILTER} ({rc})")
        # Print the table heading
        print(f"\n{'time (UTC)':<27}{'sensor':<16}{'temp':>8}")
        print("-" * 51)

    # 6b. Called for EVERY message the broker forwards to us (PUBLISH packet)
    def on_message(c, userdata, msg):
        # Decode the JSON. If it is broken or missing fields, skip it safely
        # instead of crashing (input validation).
        try:
            data = json.loads(msg.payload)
            temp = float(data["temp_c"])
        except (ValueError, KeyError, TypeError):
            print(f"[{msg.topic}] unreadable payload: {msg.payload[:60]!r}")
            return
        ts, sid = data.get("ts", "?"), data.get("sensor_id", "?")
        flag = "  HIGH" if temp > 27 else ""         # simple alert above 27 °C
        print(f"{ts:<27}{sid:<16}{temp:>6.2f} C{flag}")
        if args.save:                                # only store data if asked
            save_row({"ts": ts, "sensor_id": sid, "temp_c": temp, "topic": msg.topic})

    # -----------------------------------------------------------------------
    # STEP 7: Register the callbacks and SUBSCRIBE to the topic
    # -----------------------------------------------------------------------
    client.on_subscribe = on_subscribe
    client.on_message = on_message
    client.subscribe(TOPIC_FILTER, qos=1)            # QoS 1 = at least once

    # -----------------------------------------------------------------------
    # STEP 8: Keep running. Messages are handled in Paho's background thread.
    # -----------------------------------------------------------------------
    try:
        while True:
            time.sleep(1)
    except KeyboardInterrupt:                        # Ctrl+C to stop
        print("\ndashboard stopped")
    finally:
        client.disconnect()
        client.loop_stop()


if __name__ == "__main__":
    main()
