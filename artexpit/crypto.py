"""Crypto primitives for ArtexPit, standard library only.

Two key pairs with distinct roles:

* Operator key (RSA-4096). Public key is supplied at startup;
  the private key lives offline with the operator. Records are encrypted
  to the operator public key, so only the operator can read them.
* Server key (RSA-4096). Generated on the server at first start, kept in
  the state directory. Every sealed record is signed with it (RSASSA-PSS),
  so the record stream's origin and integrity can be verified offline.

Sealed record format (all fields base64url):

    {"v": 2,
     "enc": {"alg": "RSA-OAEP-SHA256+A256GCM",
             "iv": ..., "ct": ..., "wrapped_key": ...},
     "sig": {"alg": "RSASSA-PSS-SHA256", "salt_len": 32,
             "value": <signature over canonical v, enc and optional seq and prev>}}
"""

from __future__ import annotations

import base64
import hashlib
import hmac
import json
import secrets

# RSA-OAEP with a 4096-bit modulus and SHA-256 wraps at most
# 4096/8 - 2*32 - 2 = 446 bytes, which fits a 32-byte AES key comfortably.
_AES_KEY_LEN = 32
_SALT_LEN = 32
_HLEN = hashlib.sha256().digest_size


def b64u(raw: bytes) -> str:
    return base64.urlsafe_b64encode(raw).rstrip(b"=").decode("ascii")


def unb64u(text: str) -> bytes:
    normalized = text.replace("-", "+").replace("_", "/")
    return base64.b64decode(normalized + "=" * (-len(normalized) % 4))


# --- RSA key generation (stdlib, no cryptography dependency) ---------------


def generate_rsa_key(bits: int = 4096) -> tuple[int, int, int]:
    """Return (n, e, d) for a fresh RSA key. Uses Fermat prime e = 65537."""
    e = 65537
    while True:
        p = _gen_prime(bits // 2)
        q = _gen_prime(bits // 2)
        if p == q:
            continue
        n = p * q
        phi = (p - 1) * (q - 1)
        if phi % e == 0:
            continue
        d = pow(e, -1, phi)
        return n, e, d


def _gen_prime(bits: int) -> int:
    while True:
        cand = secrets.randbits(bits) | (1 << (bits - 1)) | 1
        if _is_probable_prime(cand):
            return cand


def _is_probable_prime(n: int, rounds: int = 40) -> bool:
    if n < 2:
        return False
    small = (2, 3, 5, 7, 11, 13, 17, 19, 23, 29, 31, 37)
    for p in small:
        if n % p == 0:
            return n == p
    d, r = n - 1, 0
    while d % 2 == 0:
        d //= 2
        r += 1
    for _ in range(rounds):
        a = 2 + secrets.randbelow(n - 3)
        x = pow(a, d, n)
        if x in (1, n - 1):
            continue
        for _ in range(r - 1):
            x = pow(x, 2, n)
            if x == n - 1:
                break
        else:
            return False
    return True


# --- DER: minimal writer/reader for PKCS#1 RSAPrivateKey / SubjectPublicKey --


def _der_len(n: int) -> bytes:
    if n < 0x80:
        return bytes([n])
    body = n.to_bytes((n.bit_length() + 7) // 8, "big")
    return bytes([0x80 | len(body)]) + body


def _der_int(value: int) -> bytes:
    body = value.to_bytes((value.bit_length() + 7) // 8 or 1, "big")
    if body[0] & 0x80:
        body = b"\x00" + body
    return b"\x02" + _der_len(len(body)) + body


def _der_seq(*parts: bytes) -> bytes:
    body = b"".join(parts)
    return b"\x30" + _der_len(len(body)) + body


def _der_oid(raw: bytes) -> bytes:
    return b"\x06" + _der_len(len(raw)) + raw


_RSA_OID = bytes.fromhex("2a864886f70d010101")  # 1.2.840.113549.1.1.1
_NULL = b"\x05\x00"


def _factor_pair(n: int, e: int, d: int) -> tuple[int, int]:
    """Recover p, q from n, e, d (standard k-permutation attack)."""
    import math

    k = e * d - 1
    s = 0
    t = k
    while t % 2 == 0:
        t //= 2
        s += 1
    for _ in range(64):
        a = 2 + secrets.randbelow(n - 3)
        x = pow(a, t, n)
        if x in (1, n - 1):
            continue
        for _ in range(s):
            y = pow(x, 2, n)
            if y == 1:
                p = math.gcd(x - 1, n)
                if 1 < p < n:
                    return p, n // p
                break
            x = y
    raise ArithmeticError("factor recovery failed")


# --- Public key PEM (SubjectPublicKeyInfo) ----------------------------------


def public_key_pem(n: int, e: int) -> str:
    spki = _der_seq(
        _der_seq(_der_oid(_RSA_OID), _NULL),
        _der_bitstr(_der_seq(_der_int(n), _der_int(e))),
    )
    body = base64.encodebytes(spki).decode().replace("\n", "")
    lines = "\n".join(body[i : i + 64] for i in range(0, len(body), 64))
    return f"-----BEGIN PUBLIC KEY-----\n{lines}\n-----END PUBLIC KEY-----\n"


def _der_bitstr(body: bytes) -> bytes:
    return b"\x03" + _der_len(len(body) + 1) + b"\x00" + body


# --- Private key PEM (PKCS#8, with CRT params) -------------------------------


def private_key_pem(n: int, e: int, d: int, p: int, q: int) -> str:
    dp = d % (p - 1)
    dq = d % (q - 1)
    qinv = pow(q, -1, p)
    pkcs1 = _der_seq(
        _der_int(0),
        _der_int(n),
        _der_int(e),
        _der_int(d),
        _der_int(p),
        _der_int(q),
        _der_int(dp),
        _der_int(dq),
        _der_int(qinv),
    )
    version = _der_int(0)
    algid = _der_seq(_der_oid(_RSA_OID), _NULL)
    pkcs8 = _der_seq(version, algid, _der_octets(pkcs1))
    body = base64.encodebytes(pkcs8).decode().replace("\n", "")
    lines = "\n".join(body[i : i + 64] for i in range(0, len(body), 64))
    return f"-----BEGIN PRIVATE KEY-----\n{lines}\n-----END PRIVATE KEY-----\n"


def _der_octets(body: bytes) -> bytes:
    return b"\x04" + _der_len(len(body)) + body


# --- PEM parsing ---------------------------------------------------------------


def _pem_body(text: str, kind: str) -> bytes:
    lines = text.strip().splitlines()
    begin = f"-----BEGIN {kind}-----"
    end = f"-----END {kind}-----"
    if lines[0] != begin or lines[-1] != end:
        raise ValueError(f"not a {kind} PEM")
    return unb64u("".join(lines[1:-1]))


def _der_read_int(data: bytes, off: int) -> tuple[int, int]:
    if data[off] != 0x02:
        raise ValueError("expected INTEGER")
    length = _der_read_len(data, off + 1)
    start = off + 1 + _der_header_len(data, off + 1)
    value = int.from_bytes(data[start : start + length], "big")
    return value, start + length


def _der_read_len(data: bytes, off: int) -> int:
    b = data[off]
    if b < 0x80:
        return b
    nbytes = b & 0x7F
    return int.from_bytes(data[off + 1 : off + 1 + nbytes], "big")


def _der_header_len(data: bytes, off: int) -> int:
    """Bytes consumed by the length field starting at data[off]."""
    b = data[off]
    if b < 0x80:
        return 1
    return 1 + (b & 0x7F)


def _der_skip(data: bytes, off: int) -> int:
    """Skip the TLV at data[off]; return offset just past it."""
    length = _der_read_len(data, off + 1)
    header = 1 + _der_header_len(data, off + 1)
    return off + header + length


def _der_expect(data: bytes, off: int, tag: int, what: str) -> None:
    if data[off] != tag:
        raise ValueError(f"expected {what}")


def _der_enter(data: bytes, off: int) -> int:
    """Offset of the first child of the SEQUENCE at data[off]."""
    return off + 1 + _der_header_len(data, off + 1)


def parse_public_spki(der: bytes) -> tuple[int, int]:
    """Parse a SubjectPublicKeyInfo DER into (n, e)."""
    _der_expect(der, 0, 0x30, "SPKI SEQUENCE")
    off = _der_enter(der, 0)  # AlgorithmIdentifier
    _der_expect(der, off, 0x30, "AlgorithmIdentifier")
    off = _der_skip(der, off)  # BIT STRING
    _der_expect(der, off, 0x03, "BIT STRING")
    body = off + 1 + _der_header_len(der, off + 1)
    if der[body] != 0x00:
        raise ValueError("unexpected BIT STRING padding")
    off = body + 1  # RSAPublicKey SEQUENCE
    _der_expect(der, off, 0x30, "RSAPublicKey")
    off = _der_enter(der, off)
    n, off = _der_read_int(der, off)
    e, off = _der_read_int(der, off)
    return n, e


def parse_private_pkcs8(text: str) -> tuple[int, int, int]:
    """Parse a PKCS#8 RSA private key PEM into (n, e, d)."""
    der = _pem_body(text, "PRIVATE KEY")
    _der_expect(der, 0, 0x30, "PrivateKeyInfo")
    off = _der_enter(der, 0)
    version, off = _der_read_int(der, off)
    if version != 0:
        raise ValueError("unsupported version")
    _der_expect(der, off, 0x30, "AlgorithmIdentifier")
    off = _der_skip(der, off)
    _der_expect(der, off, 0x04, "OCTET STRING")
    off = _der_enter(der, off)
    # PKCS#1 RSAPrivateKey: SEQ { version, n, e, d, p, q, dp, dq, qinv }
    _der_expect(der, off, 0x30, "RSAPrivateKey")
    off = _der_enter(der, off)
    _version, off = _der_read_int(der, off)
    n, off = _der_read_int(der, off)
    e, off = _der_read_int(der, off)
    d, off = _der_read_int(der, off)
    return n, e, d


# --- RSA primitives and RSASSA-PSS -------------------------------------------


def _emsa_pss_encode(msg: bytes, em_bits: int, salt: bytes, *, legacy=False) -> bytes:
    em_len = (em_bits + 7) // 8
    m_hash = hashlib.sha256(msg).digest()
    if not legacy:
        # RFC 8017 section 9.1.1, steps 5 and 6.
        m_hash = hashlib.sha256(bytes(8) + m_hash + salt).digest()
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


def rsassa_pss_sign(n: int, d: int, msg: bytes) -> bytes:
    em_bits = n.bit_length() - 1
    salt = secrets.token_bytes(_SALT_LEN)
    em = _emsa_pss_encode(msg, em_bits, salt)
    k = (n.bit_length() + 7) // 8
    m = int.from_bytes(em, "big")
    s = pow(m, d, n)
    return s.to_bytes(k, "big")


def _signature_block(n: int, e: int, sig: bytes, em_bits: int) -> bytes | None:
    em_len = (em_bits + 7) // 8
    m = pow(int.from_bytes(sig, "big"), e, n)
    if m.bit_length() > em_bits or em_len < _HLEN + _SALT_LEN + 2:
        return None
    return m.to_bytes(em_len, "big")


def rsassa_pss_verify(n: int, e: int, msg: bytes, sig: bytes, *, legacy=False) -> bool:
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
    expected = _emsa_pss_encode(msg, em_bits, salt, legacy=legacy)
    return hmac.compare_digest(em, expected)


# --- AES-256-GCM (stdlib) -----------------------------------------------------


def aes_gcm_encrypt(
    key: bytes, plaintext: bytes, aad: bytes = b""
) -> tuple[bytes, bytes]:
    """Return (iv, ct||tag) using a fresh IV. Implemented over _GCM minimal."""
    iv = secrets.token_bytes(12)
    cipher = _Aes(key)
    ct = _gcm_crypt(cipher, iv, plaintext)
    tag = _gcm_tag(cipher, iv, ct, aad)
    return iv, ct + tag


def aes_gcm_decrypt(
    key: bytes, iv: bytes, ct_and_tag: bytes, aad: bytes = b"", *, legacy=False
) -> bytes:
    if len(iv) != 12 or len(ct_and_tag) < 16:
        raise ValueError("invalid record encoding")
    cipher = _Aes(key)
    ct, tag = ct_and_tag[:-16], ct_and_tag[-16:]
    if not hmac.compare_digest(_gcm_tag(cipher, iv, ct, aad), tag):
        raise ValueError("authentication failed")
    return _gcm_crypt(cipher, iv, ct, legacy=legacy)


# --- RSA-OAEP-SHA256 -----------------------------------------------------------


def rsa_oaep_encrypt(n: int, e: int, plaintext: bytes) -> bytes:
    k = (n.bit_length() + 7) // 8
    max_len = k - 2 * _HLEN - 2
    if len(plaintext) > max_len:
        raise ValueError("message too long")
    seed = secrets.token_bytes(_HLEN)
    db = (
        hashlib.sha256(b"").digest()
        + b"\x00" * (k - 2 * _HLEN - 2 - len(plaintext))
        + b"\x01"
        + plaintext
    )
    db_mask = _mgf1(seed, k - _HLEN - 1)
    masked_db = bytes(a ^ b for a, b in zip(db, db_mask))
    seed_mask = _mgf1(masked_db, _HLEN)
    masked_seed = bytes(a ^ b for a, b in zip(seed, seed_mask))
    em = b"\x00" + masked_seed + masked_db
    return pow(int.from_bytes(em, "big"), e, n).to_bytes(k, "big")


def rsa_oaep_decrypt(n: int, d: int, ciphertext: bytes) -> bytes:
    k = (n.bit_length() + 7) // 8
    em = pow(int.from_bytes(ciphertext, "big"), d, n).to_bytes(k, "big")
    if em[0] != 0:
        raise ValueError("decoding error")
    masked_seed, masked_db = em[1 : 1 + _HLEN], em[1 + _HLEN :]
    seed = bytes(a ^ b for a, b in zip(masked_seed, _mgf1(masked_db, _HLEN)))
    db = bytes(a ^ b for a, b in zip(masked_db, _mgf1(seed, k - _HLEN - 1)))
    l_hash = hashlib.sha256(b"").digest()
    if not db.startswith(l_hash):
        raise ValueError("decoding error")
    idx = db.index(0x01, _HLEN)
    return db[idx + 1 :]


# --- Tiny AES-128/256 + GCM ----------------------------------------------------
# A compact AES implementation so the project stays pure-stdlib. Used only for
# record payloads (KB-scale), where speed is irrelevant.


class _Aes:
    def __init__(self, key: bytes):
        if len(key) not in (16, 24, 32):
            raise ValueError("bad key length")
        self._rounds = {16: 10, 24: 12, 32: 14}[len(key)]
        self._enc = _expand_key(key, self._rounds)

    def encrypt_block(self, block: bytes) -> bytes:
        state = list(block)
        _add_round_key(state, self._enc[0])
        for rnd in range(1, self._rounds):
            _sub_bytes(state)
            _shift_rows(state)
            _mix_columns(state)
            _add_round_key(state, self._enc[rnd])
        _sub_bytes(state)
        _shift_rows(state)
        _add_round_key(state, self._enc[self._rounds])
        return bytes(state)


_SBOX = [
    0x63,
    0x7C,
    0x77,
    0x7B,
    0xF2,
    0x6B,
    0x6F,
    0xC5,
    0x30,
    0x01,
    0x67,
    0x2B,
    0xFE,
    0xD7,
    0xAB,
    0x76,
    0xCA,
    0x82,
    0xC9,
    0x7D,
    0xFA,
    0x59,
    0x47,
    0xF0,
    0xAD,
    0xD4,
    0xA2,
    0xAF,
    0x9C,
    0xA4,
    0x72,
    0xC0,
    0xB7,
    0xFD,
    0x93,
    0x26,
    0x36,
    0x3F,
    0xF7,
    0xCC,
    0x34,
    0xA5,
    0xE5,
    0xF1,
    0x71,
    0xD8,
    0x31,
    0x15,
    0x04,
    0xC7,
    0x23,
    0xC3,
    0x18,
    0x96,
    0x05,
    0x9A,
    0x07,
    0x12,
    0x80,
    0xE2,
    0xEB,
    0x27,
    0xB2,
    0x75,
    0x09,
    0x83,
    0x2C,
    0x1A,
    0x1B,
    0x6E,
    0x5A,
    0xA0,
    0x52,
    0x3B,
    0xD6,
    0xB3,
    0x29,
    0xE3,
    0x2F,
    0x84,
    0x53,
    0xD1,
    0x00,
    0xED,
    0x20,
    0xFC,
    0xB1,
    0x5B,
    0x6A,
    0xCB,
    0xBE,
    0x39,
    0x4A,
    0x4C,
    0x58,
    0xCF,
    0xD0,
    0xEF,
    0xAA,
    0xFB,
    0x43,
    0x4D,
    0x33,
    0x85,
    0x45,
    0xF9,
    0x02,
    0x7F,
    0x50,
    0x3C,
    0x9F,
    0xA8,
    0x51,
    0xA3,
    0x40,
    0x8F,
    0x92,
    0x9D,
    0x38,
    0xF5,
    0xBC,
    0xB6,
    0xDA,
    0x21,
    0x10,
    0xFF,
    0xF3,
    0xD2,
    0xCD,
    0x0C,
    0x13,
    0xEC,
    0x5F,
    0x97,
    0x44,
    0x17,
    0xC4,
    0xA7,
    0x7E,
    0x3D,
    0x64,
    0x5D,
    0x19,
    0x73,
    0x60,
    0x81,
    0x4F,
    0xDC,
    0x22,
    0x2A,
    0x90,
    0x88,
    0x46,
    0xEE,
    0xB8,
    0x14,
    0xDE,
    0x5E,
    0x0B,
    0xDB,
    0xE0,
    0x32,
    0x3A,
    0x0A,
    0x49,
    0x06,
    0x24,
    0x5C,
    0xC2,
    0xD3,
    0xAC,
    0x62,
    0x91,
    0x95,
    0xE4,
    0x79,
    0xE7,
    0xC8,
    0x37,
    0x6D,
    0x8D,
    0xD5,
    0x4E,
    0xA9,
    0x6C,
    0x56,
    0xF4,
    0xEA,
    0x65,
    0x7A,
    0xAE,
    0x08,
    0xBA,
    0x78,
    0x25,
    0x2E,
    0x1C,
    0xA6,
    0xB4,
    0xC6,
    0xE8,
    0xDD,
    0x74,
    0x1F,
    0x4B,
    0xBD,
    0x8B,
    0x8A,
    0x70,
    0x3E,
    0xB5,
    0x66,
    0x48,
    0x03,
    0xF6,
    0x0E,
    0x61,
    0x35,
    0x57,
    0xB9,
    0x86,
    0xC1,
    0x1D,
    0x9E,
    0xE1,
    0xF8,
    0x98,
    0x11,
    0x69,
    0xD9,
    0x8E,
    0x94,
    0x9B,
    0x1E,
    0x87,
    0xE9,
    0xCE,
    0x55,
    0x28,
    0xDF,
    0x8C,
    0xA1,
    0x89,
    0x0D,
    0xBF,
    0xE6,
    0x42,
    0x68,
    0x41,
    0x99,
    0x2D,
    0x0F,
    0xB0,
    0x54,
    0xBB,
    0x16,
]

_RCON = [
    0x01,
    0x02,
    0x04,
    0x08,
    0x10,
    0x20,
    0x40,
    0x80,
    0x1B,
    0x36,
    0x6C,
    0xD8,
    0xAB,
    0x4D,
]


def _xtime(a: int) -> int:
    a <<= 1
    return (a ^ 0x1B) & 0xFF if a & 0x100 else a


def _round_keys(words: list[list[int]], rounds: int) -> list[bytes]:
    keys = []
    for rnd in range(rounds + 1):
        chunk = b"".join(bytes(w) for w in words[rnd * 4 : rnd * 4 + 4])
        keys.append(chunk)
    return keys


def _expand_key(key: bytes, rounds: int) -> list[bytes]:
    words = [list(key[i : i + 4]) for i in range(0, len(key), 4)]
    total = 4 * (rounds + 1)
    for i in range(len(words), total):
        temp = list(words[-1])
        if i % (len(key) // 4) == 0:
            temp = temp[1:] + temp[:1]
            temp = [_SBOX[b] for b in temp]
            temp[0] ^= _RCON[i // (len(key) // 4) - 1]
        elif len(key) == 32 and i % 8 == 4:
            temp = [_SBOX[b] for b in temp]
        words.append([a ^ b for a, b in zip(words[-len(key) // 4], temp)])
    return _round_keys(words, rounds)


def _add_round_key(state: list[int], key: bytes) -> None:
    for i in range(16):
        state[i] ^= key[i]


def _sub_bytes(state: list[int]) -> None:
    for i in range(16):
        state[i] = _SBOX[state[i]]


def _shift_rows(state: list[int]) -> None:
    # column-major state: state[c*4 + r]; ShiftRows rotates each row left by r
    for r in range(4):
        row = [state[r + 4 * c] for c in range(4)]
        row = row[r:] + row[:r]
        for c in range(4):
            state[r + 4 * c] = row[c]


def _mix_columns(state: list[int]) -> None:
    for c in range(4):
        col = state[c * 4 : c * 4 + 4]
        state[c * 4 + 0] = _xtime(col[0]) ^ _xtime(col[1]) ^ col[1] ^ col[2] ^ col[3]
        state[c * 4 + 1] = col[0] ^ _xtime(col[1]) ^ _xtime(col[2]) ^ col[2] ^ col[3]
        state[c * 4 + 2] = col[0] ^ col[1] ^ _xtime(col[2]) ^ _xtime(col[3]) ^ col[3]
        state[c * 4 + 3] = _xtime(col[0]) ^ col[0] ^ col[1] ^ col[2] ^ _xtime(col[3])


def _gcm_crypt(cipher: _Aes, iv: bytes, data: bytes, *, legacy=False) -> bytes:
    counter = bytearray(iv + (2).to_bytes(4, "big"))
    if legacy:
        counter = bytearray(cipher.encrypt_block(counter))
    out = bytearray()
    for i in range(0, len(data), 16):
        ks = cipher.encrypt_block(counter)
        chunk = data[i : i + 16]
        out.extend(a ^ b for a, b in zip(chunk, ks))
        _inc_counter(counter)
    return bytes(out)


def _inc_counter(counter: bytearray) -> None:
    for i in range(15, 11, -1):
        counter[i] = (counter[i] + 1) & 0xFF
        if counter[i]:
            break


def _gcm_tag(cipher: _Aes, iv: bytes, ct: bytes, aad: bytes) -> bytes:
    # GHASH-based tag (pure-python multiplication for correctness over speed).
    h = int.from_bytes(cipher.encrypt_block(b"\x00" * 16), "big")

    def ghash(data: bytes) -> int:
        y = 0
        for i in range(0, len(data), 16):
            block = data[i : i + 16].ljust(16, b"\x00")
            y ^= int.from_bytes(block, "big")
            y = _gf_mult(y, h)
        return y

    aad_len = len(aad)
    ct_len = len(ct)

    def pad(b):
        return b + bytes(-len(b) % 16)

    s = ghash(
        pad(aad)
        + pad(ct)
        + (aad_len * 8).to_bytes(8, "big")
        + (ct_len * 8).to_bytes(8, "big")
    )
    j0 = int.from_bytes(iv + b"\x00" * 3 + b"\x01", "big")
    tag_mask = int.from_bytes(cipher.encrypt_block((j0).to_bytes(16, "big")), "big")
    return (s ^ tag_mask).to_bytes(16, "big")


def _gf_mult(x: int, y: int) -> int:
    r = 0
    for i in range(127, -1, -1):
        if (y >> i) & 1:
            r ^= x
        if x & 1:
            x = (x >> 1) ^ (0xE1 << 120)
        else:
            x >>= 1
    return r


# --- Sealed record API ---------------------------------------------------------


def _canonical_for_signing(record: dict) -> bytes:
    core = {"v": record["v"], "enc": record["enc"]}
    # Phase: tamper-evident chain metadata, when present, is signed too.
    for key in ("seq", "prev"):
        if key in record:
            core[key] = record[key]
    return json.dumps(core, sort_keys=True, separators=(",", ":")).encode()


def chain_hash(sealed: dict) -> str:
    """Hash of a sealed envelope (canonical JSON), used to chain records."""
    return hashlib.sha256(
        json.dumps(sealed, sort_keys=True, separators=(",", ":")).encode()
    ).hexdigest()


def seal(
    record: dict,
    operator_pub: tuple[int, int],
    server_priv: tuple[int, int],
    seq: int | None = None,
    prev: str | None = None,
) -> dict:
    """Encrypt to the operator public key, sign with the server private key.

    ``operator_pub`` is (n, e) of the operator key; ``server_priv`` is
    (n, d) of the server signing key.  When ``seq``/``prev`` are supplied they
    are included in the signed envelope, forming a hash chain that lets the
    operator detect deletion, reordering and mutation of records later.
    """
    key = secrets.token_bytes(_AES_KEY_LEN)
    plaintext = json.dumps(record, sort_keys=True, separators=(",", ":")).encode()
    iv, blob = aes_gcm_encrypt(key, plaintext, aad=b"artexpit-v2")
    wrapped = rsa_oaep_encrypt(operator_pub[0], operator_pub[1], key)
    out = {
        "v": 2,
        "enc": {
            "alg": "RSA-OAEP-SHA256+A256GCM",
            "iv": b64u(iv),
            "ct": b64u(blob),
            "wrapped_key": b64u(wrapped),
        },
    }
    if seq is not None:
        out["seq"] = int(seq)
        out["prev"] = prev or "0" * 64
    sig = rsassa_pss_sign(server_priv[0], server_priv[1], _canonical_for_signing(out))
    out["sig"] = {"alg": "RSASSA-PSS-SHA256", "salt_len": _SALT_LEN, "value": b64u(sig)}
    return out


def verify_envelope(sealed: dict, server_pub: tuple[int, int]) -> None:
    """Check an envelope without access to the operator's private key."""
    version = sealed.get("v")
    if type(version) is not int or version not in (1, 2):
        raise ValueError("unsupported record version")
    if (
        sealed["enc"]["alg"] != "RSA-OAEP-SHA256+A256GCM"
        or sealed["sig"]["alg"] != "RSASSA-PSS-SHA256"
        or sealed["sig"]["salt_len"] != _SALT_LEN
    ):
        raise ValueError("unsupported envelope settings")
    if not rsassa_pss_verify(
        server_pub[0],
        server_pub[1],
        _canonical_for_signing(sealed),
        unb64u(sealed["sig"]["value"]),
        legacy=version == 1,
    ):
        raise ValueError("server signature invalid")


def unseal(
    sealed: dict, operator_priv_n: int, operator_d: int, server_pub: tuple[int, int]
) -> dict:
    """Verify the server signature, then decrypt with the operator private key.

    ``operator_priv_n`` is the operator's own modulus; ``server_pub`` is
    (n, e) of the server key. Returns the original record dict.
    """
    verify_envelope(sealed, server_pub)
    key = rsa_oaep_decrypt(
        operator_priv_n, operator_d, unb64u(sealed["enc"]["wrapped_key"])
    )
    legacy = sealed["v"] == 1
    plaintext = aes_gcm_decrypt(
        key,
        unb64u(sealed["enc"]["iv"]),
        unb64u(sealed["enc"]["ct"]),
        aad=b"artexpit-v1" if legacy else b"artexpit-v2",
        legacy=legacy,
    )
    return json.loads(plaintext)
