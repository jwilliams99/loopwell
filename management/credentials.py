"""Operator credentials. Never use simulator account state or the telemetry key."""

import base64
import hashlib
import secrets

from cryptography.exceptions import InvalidKey
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from cryptography.hazmat.primitives.kdf.argon2 import Argon2id
from cryptography.hazmat.primitives.twofactor.totp import TOTP


def digest(value):
    return hashlib.sha256(value.encode("utf8")).digest()


def password_hash(value):
    kdf = Argon2id(
        salt=secrets.token_bytes(16),
        length=32,
        iterations=2,
        lanes=1,
        memory_cost=19456,
    )
    return kdf.derive_phc_encoded(value.encode("utf8"))


def matches(value, encoded):
    try:
        Argon2id.verify_phc_encoded(value.encode("utf8"), encoded)
        return True
    except InvalidKey:
        return False


def new_factor(key, name):
    seed = secrets.token_bytes(20)
    nonce = secrets.token_bytes(12)
    protected = nonce + AESGCM(key).encrypt(nonce, seed, name.encode())
    return protected, base64.b32encode(seed).decode("ascii")


def step(key, identity, otp, stamp):
    encrypted = identity["seed"]
    seed = AESGCM(key).decrypt(
        encrypted[:12], encrypted[12:], identity["name"].encode()
    )
    totp = TOTP(seed, 6, hashes.SHA256(), 30)
    for offset in (0, -30):
        tick = stamp + offset
        if secrets.compare_digest(totp.generate(tick), otp.encode("utf8")):
            return tick // 30
    return -1
