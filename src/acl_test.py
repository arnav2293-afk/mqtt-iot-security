"""
Phase 4 proof: checks that each account can do only its own job.

  python src/acl_test.py

Run it once on phase3_tls (expect 2 FAIL: no rules yet) and once on
phase4_acl (expect 4 PASS). Screenshot both for the evidence folder.

How each check decides "allowed" vs "denied":
  publish   - the broker's PUBACK reason code (MQTT v5 + QoS 1).
  subscribe - whether a test reading is actually DELIVERED. Mosquitto 2.0
              grants every SUBSCRIBE and enforces "read" rules when it
              delivers each message, so the SUBACK alone does not show
              whether the client can read anything.
"""
# ---------------------------------------------------------------------------
# STEP 1: Imports and test settings
# ---------------------------------------------------------------------------
import sys          # exit code: 0 = all passed, 1 = something failed
import threading    # Events to wait for the broker's replies

from mqtt_common import TOPIC, connect_or_exit

# A harmless fake reading used only for testing
TEST_PAYLOAD = '{"sensor_id": "acl-test", "temp_c": 0, "ts": "acl-test"}'
DELIVERY_WAIT = 3  # seconds to wait for the probe reading to arrive


# ---------------------------------------------------------------------------
# STEP 2: Publish one message and report what the broker said
# ---------------------------------------------------------------------------
def publish_once(client_id, role):
    """Publish TEST_PAYLOAD at QoS 1 and return the broker's PUBACK reason code (or None)."""
    # Always log in with password + TLS (ACLs are a phase 4 feature)
    client = connect_or_exit(client_id, role, auth=True, tls=True)
    done, result = threading.Event(), {}

    # Called when the broker sends PUBACK for our message
    def on_publish(c, userdata, mid, reason_code, properties):
        result["rc"] = reason_code       # "Success" or "Not authorized"
        done.set()

    client.on_publish = on_publish
    client.publish(TOPIC, TEST_PAYLOAD, qos=1)  # QoS 1 + MQTT v5 = broker replies with a reason code
    done.wait(5)                         # wait up to 5 s for PUBACK
    client.disconnect()
    client.loop_stop()
    return result.get("rc")              # None if the broker never replied


# ---------------------------------------------------------------------------
# STEP 3: Test "can this role WRITE (publish)?"
# ---------------------------------------------------------------------------
def try_publish(role):
    """Returns (allowed, what the broker said). allowed is None if the broker never answered."""
    rc = publish_once(f"acltest-{role}-pub", role)
    if rc is None:
        return None, "no reply"
    return not rc.is_failure, str(rc)    # allowed = the broker did NOT return an error


# ---------------------------------------------------------------------------
# STEP 4: Test "can this role READ (subscribe and receive)?"
# ---------------------------------------------------------------------------
def try_subscribe(role):
    """
    Subscribe to sensors/#, then have the sensor account publish one probe reading.
    Allowed only if the broker grants the subscription AND delivers the reading.
    """
    # 4a. Connect as the role being tested and subscribe
    client = connect_or_exit(f"acltest-{role}-sub", role, auth=True, tls=True)
    subscribed, delivered, result = threading.Event(), threading.Event(), {}

    def on_subscribe(c, userdata, mid, reason_codes, properties):
        result["rc"] = reason_codes[0]   # the broker's SUBACK answer
        subscribed.set()

    def on_message(c, userdata, msg):
        delivered.set()                  # a message actually reached us

    client.on_subscribe = on_subscribe
    client.on_message = on_message
    client.subscribe("sensors/#", qos=1)
    subscribed.wait(5)
    rc = result.get("rc")

    try:
        # 4b. Did the broker reply? Did it refuse straight away?
        if rc is None:
            return None, "no reply"
        if rc.is_failure:
            return False, str(rc)  # refused outright at subscribe time

        # 4c. Granted. Now check whether a real reading actually reaches this client.
        #     (Mosquitto applies "read" rules at delivery time, not at subscribe time.)
        probe_rc = publish_once("acltest-probe-pub", "sensor")
        if probe_rc is None or probe_rc.is_failure:
            return None, "probe publish failed"
        got_it = delivered.wait(DELIVERY_WAIT)    # True if the message arrived
        return got_it, f"{rc}, {'1' if got_it else '0'} delivered"
    finally:
        # 4d. Always disconnect, even if we returned early
        client.disconnect()
        client.loop_stop()


# ---------------------------------------------------------------------------
# STEP 5: Run the 4 least-privilege checks and print a results table
# ---------------------------------------------------------------------------
def main():
    # (description, test function, role, should it be allowed?)
    checks = [
        ("sensor publishes reading", try_publish, "sensor", True),          # sensor may write
        ("sensor subscribes sensors/#", try_subscribe, "sensor", False),    # sensor may NOT read
        ("dashboard subscribes sensors/#", try_subscribe, "dashboard", True),  # dashboard may read
        ("dashboard publishes reading", try_publish, "dashboard", False),   # dashboard may NOT write
    ]
    rows, passed = [], 0
    for label, fn, role, should_allow in checks:
        allowed, said = fn(role)                          # run the test
        ok = allowed is not None and allowed == should_allow   # PASS if result matches the rule
        passed += ok                                      # True counts as 1
        rows.append((label, "allowed" if should_allow else "denied", said, "PASS" if ok else "FAIL"))

    # Print the table
    print(f"\n{'Check':<34}{'Expected':<11}{'Broker said':<30}Result")
    print("-" * 81)
    for r in rows:
        print(f"{r[0]:<34}{r[1]:<11}{r[2]:<30}{r[3]}")
    print(f"\n{passed}/{len(checks)} least-privilege checks passed")
    sys.exit(0 if passed == len(checks) else 1)


if __name__ == "__main__":
    main()
