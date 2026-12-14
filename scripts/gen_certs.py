"""
Phase 3 helper: create a small private CA and a server certificate for the broker.
Works the same on Mac and Windows (pure Python, no openssl install needed).

Output (git-ignored): mosquitto/certs/ca.crt, ca.key, server.crt, server.key
"""
# ---------------------------------------------------------------------------
# STEP 1: Imports (the "cryptography" library builds keys and certificates)
# ---------------------------------------------------------------------------
import ipaddress
from datetime import datetime, timedelta, timezone
from pathlib import Path

from cryptography import x509                                      # X.509 = certificate format
from cryptography.hazmat.primitives import hashes, serialization   # SHA-256, PEM files
from cryptography.hazmat.primitives.asymmetric import rsa          # RSA key pairs
from cryptography.x509.oid import ExtendedKeyUsageOID, NameOID

# Output folder: mosquitto/certs/ (mounted into the broker container)
OUT = Path(__file__).resolve().parents[1] / "mosquitto" / "certs"


# ---------------------------------------------------------------------------
# STEP 2: Small helper functions
# ---------------------------------------------------------------------------
def new_key():
    # A new 2048-bit RSA private key (65537 is the standard public exponent)
    return rsa.generate_private_key(public_exponent=65537, key_size=2048)


def save_key(key, path):
    # Write the private key to a .key file in PEM (text) format
    path.write_bytes(key.private_bytes(
        serialization.Encoding.PEM,
        serialization.PrivateFormat.TraditionalOpenSSL,
        serialization.NoEncryption(),  # lab only: broker must read it without a passphrase
    ))


def save_cert(cert, path):
    # Write the certificate (public part) to a .crt file in PEM format
    path.write_bytes(cert.public_bytes(serialization.Encoding.PEM))


def key_usage(**on):
    # Build the "Key Usage" extension: everything False except the ones we switch on
    fields = ["digital_signature", "content_commitment", "key_encipherment",
              "data_encipherment", "key_agreement", "key_cert_sign", "crl_sign",
              "encipher_only", "decipher_only"]
    return x509.KeyUsage(**{f: on.get(f, False) for f in fields})


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    now = datetime.now(timezone.utc)

    # -----------------------------------------------------------------------
    # STEP 3: Create the Certificate Authority (CA)
    # -----------------------------------------------------------------------
    # 1) Root CA (the "notary" the sensor and dashboard will trust)
    ca_key = new_key()
    ca_name = x509.Name([
        x509.NameAttribute(NameOID.ORGANIZATION_NAME, "IoT Security Lab"),
        x509.NameAttribute(NameOID.COMMON_NAME, "IoT Lab Root CA"),
    ])
    ca_ski = x509.SubjectKeyIdentifier.from_public_key(ca_key.public_key())
    ca_cert = (
        x509.CertificateBuilder()
        .subject_name(ca_name)
        .issuer_name(ca_name)                       # self-signed: issuer = itself
        .public_key(ca_key.public_key())
        .serial_number(x509.random_serial_number())
        .not_valid_before(now - timedelta(minutes=5))   # small margin for clock differences
        .not_valid_after(now + timedelta(days=825))
        # ca=True: this certificate is allowed to sign other certificates
        .add_extension(x509.BasicConstraints(ca=True, path_length=0), critical=True)
        .add_extension(key_usage(digital_signature=True, key_cert_sign=True, crl_sign=True), critical=True)
        .add_extension(ca_ski, critical=False)
        .add_extension(x509.AuthorityKeyIdentifier.from_issuer_subject_key_identifier(ca_ski), critical=False)
        .sign(ca_key, hashes.SHA256())              # CA signs its own certificate
    )

    # -----------------------------------------------------------------------
    # STEP 4: Create the broker's server certificate, signed by the CA
    # -----------------------------------------------------------------------
    # 2) Server certificate for the broker, valid for "localhost" and 127.0.0.1
    srv_key = new_key()
    srv_cert = (
        x509.CertificateBuilder()
        .subject_name(x509.Name([
            x509.NameAttribute(NameOID.ORGANIZATION_NAME, "IoT Security Lab"),
            x509.NameAttribute(NameOID.COMMON_NAME, "localhost"),
        ]))
        .issuer_name(ca_name)                       # issued BY our CA
        .public_key(srv_key.public_key())
        .serial_number(x509.random_serial_number())
        .not_valid_before(now - timedelta(minutes=5))
        .not_valid_after(now + timedelta(days=365))
        # The names clients will connect to. The client checks the name matches.
        .add_extension(x509.SubjectAlternativeName([
            x509.DNSName("localhost"),
            x509.IPAddress(ipaddress.ip_address("127.0.0.1")),
        ]), critical=False)
        # ca=False: this certificate cannot sign other certificates
        .add_extension(x509.BasicConstraints(ca=False, path_length=None), critical=True)
        .add_extension(key_usage(digital_signature=True, key_encipherment=True), critical=True)
        # SERVER_AUTH: may only be used to prove a server's identity
        .add_extension(x509.ExtendedKeyUsage([ExtendedKeyUsageOID.SERVER_AUTH]), critical=False)
        .add_extension(x509.SubjectKeyIdentifier.from_public_key(srv_key.public_key()), critical=False)
        .add_extension(x509.AuthorityKeyIdentifier.from_issuer_subject_key_identifier(ca_ski), critical=False)
        .sign(ca_key, hashes.SHA256())              # signed with the CA's private key
    )

    # -----------------------------------------------------------------------
    # STEP 5: Save the 4 files for the broker and clients
    # -----------------------------------------------------------------------
    save_key(ca_key, OUT / "ca.key")
    save_cert(ca_cert, OUT / "ca.crt")         # clients use this to verify the broker
    save_key(srv_key, OUT / "server.key")      # broker's secret key
    save_cert(srv_cert, OUT / "server.crt")    # broker shows this during the TLS handshake
    print(f"Certificates written to {OUT}")
    for name in ["ca.crt", "ca.key", "server.crt", "server.key"]:
        print(f"  {name}")


if __name__ == "__main__":
    main()
