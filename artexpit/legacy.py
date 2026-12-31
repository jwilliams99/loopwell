"""Read-only compatibility for the original Loopwell record format."""

import hashlib
import hmac

from cryptography.exceptions import InvalidTag
from cryptography.hazmat.primitives.ciphers import Cipher, algorithms, modes
from cryptography.hazmat.primitives.ciphers.aead import AESGCM

_HLEN = _SALT_LEN = 32


def decrypt(key: bytes, iv: bytes, blob: bytes, aad: bytes) -> bytes:
    """Authenticate the complete v1 record before decoding its older counter layout."""
    aes = algorithms.AES256(key)
    try:
        # The historical tag is standard GCM. Its stream initialisation differs.
        AESGCM(key).decrypt(iv, blob, aad)
    except InvalidTag as exc:
        raise ValueError("authentication failed") from exc
    ciphertext = blob[:-16]

    def transform(counter, data):
        # GCM already authenticated the payload. See docs/design.md, Record compatibility.
        # nosemgrep: python.cryptography.security.mode-without-authentication.crypto-mode-without-authentication
        ctx = Cipher(aes, modes.CTR(counter)).decryptor()
        return ctx.update(data) + ctx.finalize()

    initial = transform(iv + (2).to_bytes(4, "big"), bytes(16))
    boundary = ((1 << 32) - int.from_bytes(initial[-4:], "big")) * 16
    first = transform(initial, ciphertext[:boundary])
    if boundary >= len(ciphertext):
        return first
    return first + transform(initial[:12] + bytes(4), ciphertext[boundary:])


def _emsa_pss_encode(msg: bytes, em_bits: int, salt: bytes) -> bytes:
    em_len = (em_bits + 7) // 8
    m_hash = hashlib.sha256(msg).digest()
    salt_len = len(salt)
    if em_len < _HLEN + salt_len + 2:
        raise ValueError("encoding error")
    db = b"\x00" * (em_len - salt_len - _HLEN - 2) + b"\x01" + salt
    db_mask = _mgf1(m_hash, em_len - _HLEN - 1)
    masked_db = bytes(a ^ b for a, b in zip(db, db_mask))
    masked_db = bytearray(masked_db)
    # zero leftmost bits
    excess = em_len * 8 - em_bits
    if excess:
        masked_db[0] &= 0xFF >> excess
    masked_db = bytes(masked_db)
    return masked_db + m_hash + b"\xbc"


def _mgf1(seed: bytes, length: int) -> bytes:
    out = b""
    counter = 0
    while len(out) < length:
        out += hashlib.sha256(seed + counter.to_bytes(4, "big")).digest()
        counter += 1
    return out[:length]


def _signature_block(n: int, e: int, sig: bytes, em_bits: int) -> bytes | None:
    em_len = (em_bits + 7) // 8
    m = pow(int.from_bytes(sig, "big"), e, n)
    if m.bit_length() > em_bits or em_len < _HLEN + _SALT_LEN + 2:
        return None
    return m.to_bytes(em_len, "big")


def verify(n: int, e: int, msg: bytes, sig: bytes) -> bool:
    k = (n.bit_length() + 7) // 8
    if len(sig) != k or int.from_bytes(sig, "big") >= n:
        return False
    em_bits = n.bit_length() - 1
    em = _signature_block(n, e, sig, em_bits)
    if em is None:
        return False
    em_len = len(em)
    excess = em_len * 8 - em_bits
    masked_db, m_hash2, trailer = em[: -_HLEN - 1], em[-_HLEN - 1 : -1], em[-1]
    if trailer != 0xBC:
        return False
    db_mask = _mgf1(m_hash2, em_len - _HLEN - 1)
    db = bytes(a ^ b for a, b in zip(masked_db, db_mask))
    db = bytearray(db)
    if excess:
        db[0] &= 0xFF >> excess
    db = bytes(db)
    ps_len = em_len - _HLEN - 2 - _SALT_LEN
    if db[:ps_len] != b"\x00" * ps_len or db[ps_len] != 0x01:
        return False
    salt = db[ps_len + 1 :]
    if len(salt) != _SALT_LEN:
        return False
    expected = _emsa_pss_encode(msg, em_bits, salt)
    return hmac.compare_digest(em, expected)
