"""Shared connection code for the sensor, dashboard and ACL test."""
# ---------------------------------------------------------------------------
# STEP 1: Import the libraries we need
# ---------------------------------------------------------------------------
import os                      # read settings (usernames, passwords) from environment variables
import ssl                     # constants for TLS certificate checking
import threading               # Event object to wait until the broker answers
from pathlib import Path       # build file paths that work on Mac and Windows

import paho.mqtt.client as mqtt    # Eclipse Paho: the MQTT client library
from dotenv import load_dotenv     # loads the .env file into environment variables

# ---------------------------------------------------------------------------
# STEP 2: Load the configuration
# ---------------------------------------------------------------------------
# ROOT = the project folder (one level above src/)
ROOT = Path(__file__).resolve().parents[1]
# Read .env so os.getenv() can see SENSOR_USER, SENSOR_PASS, etc.
# Secrets live in .env (git-ignored), never inside the code.
load_dotenv(ROOT / ".env")

# Broker address and topic. Second value is the default if .env does not set it.
HOST = os.getenv("MQTT_HOST", "localhost")
TOPIC = os.getenv("MQTT_TOPIC", "sensors/lab1/temperature")
# Our own lab Certificate Authority. Clients use it to check the broker is genuine.
CA_FILE = ROOT / "mosquitto" / "certs" / "ca.crt"


# ---------------------------------------------------------------------------
# STEP 3: Command-line flags shared by every script
# ---------------------------------------------------------------------------
def add_common_args(parser):
    # --auth  -> send a username + password (needed from phase 2)
    parser.add_argument("--auth", action="store_true",
                        help="log in with the username/password for this role from .env (phase 2+)")
    # --tls   -> encrypt the connection, use port 8883 (needed from phase 3)
    parser.add_argument("--tls", action="store_true",
                        help="connect over TLS on port 8883 (phase 3+)")


# ---------------------------------------------------------------------------
# STEP 4: Connect to the broker (used by sensor, dashboard and ACL test)
# ---------------------------------------------------------------------------
def connect_or_exit(client_id, role, auth, tls):
    """
    Connect as 'sensor' or 'dashboard'. Returns a connected client with its
    network loop running, or exits with a clear message if the broker says no.
    """
    # 4a. Create the MQTT client. MQTT v5 lets the broker send back reason codes
    #     (e.g. "Not authorized"), which we use to prove the security rules work.
    client = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2,
                         client_id=client_id, protocol=mqtt.MQTTv5)
    port = 1883                # 1883 = standard plain (unencrypted) MQTT port

    # 4b. Authentication: pick this role's username/password from .env
    if auth:
        user = os.getenv(f"{role.upper()}_USER")       # e.g. SENSOR_USER
        password = os.getenv(f"{role.upper()}_PASS")   # e.g. SENSOR_PASS
        if not user or not password:
            raise SystemExit(f"Missing {role.upper()}_USER / {role.upper()}_PASS in .env")
        client.username_pw_set(user, password)         # sent in the CONNECT packet

    # 4c. Encryption: switch on TLS so nobody on the network can read the traffic
    if tls:
        if not CA_FILE.exists():
            raise SystemExit(f"{CA_FILE} not found. Run: python scripts/gen_certs.py")
        # Trust only our lab CA, and check the server name matches "localhost"
        # CERT_REQUIRED = refuse to connect if the broker's certificate is not valid
        client.tls_set(ca_certs=str(CA_FILE), cert_reqs=ssl.CERT_REQUIRED)
        port = 8883            # 8883 = standard MQTT-over-TLS port

    # 4d. Prepare to wait for the broker's reply (CONNACK packet)
    ready = threading.Event()  # becomes "set" when the broker answers
    result = {}                # stores the broker's reason code

    # Callback: Paho calls this automatically when CONNACK arrives
    def on_connect(c, userdata, flags, reason_code, properties):
        result["rc"] = reason_code   # e.g. "Success" or "Not authorized"
        ready.set()                  # wake up the code waiting below

    client.on_connect = on_connect

    # 4e. Open the network connection (TCP, plus the TLS handshake if --tls)
    try:
        client.connect(HOST, port, keepalive=60)   # keepalive: ping every 60 s
    except OSError as e:  # includes TLS errors and "connection refused"
        raise SystemExit(f"[{client_id}] could not connect to {HOST}:{port}: {e}")

    # 4f. Start Paho's background thread that sends/receives packets
    client.loop_start()
    # Wait up to 10 seconds for CONNACK
    if not ready.wait(10):
        client.loop_stop()
        raise SystemExit(f"[{client_id}] no answer from broker on {HOST}:{port}")

    # 4g. Check whether the broker accepted us (wrong password -> refused)
    rc = result["rc"]
    if rc.is_failure:
        client.loop_stop()
        raise SystemExit(f"[{client_id}] broker refused the connection: {rc}")

    # 4h. Success: print how we are connected and hand the client back
    mode = "TLS" if tls else "PLAINTEXT"
    who = os.getenv(f"{role.upper()}_USER") if auth else "anonymous"
    print(f"[{client_id}] connected to {HOST}:{port} ({mode}) as {who}")
    return client
