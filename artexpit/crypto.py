"""Loopwell record envelopes using PyCA cryptography.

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
import json
import secrets

from cryptography.exceptions import InvalidSignature, InvalidTag
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import padding, rsa
from cryptography.hazmat.primitives.ciphers.aead import AESGCM

from . import legacy as v1

_AES_KEY_LEN = 32
_SALT_LEN = 32
_EXPONENT = 65537
_PSS = padding.PSS(mgf=padding.MGF1(hashes.SHA256()), salt_length=_SALT_LEN)
_OAEP = padding.OAEP(
    mgf=padding.MGF1(hashes.SHA256()), algorithm=hashes.SHA256(), label=None
)
Private = int | rsa.RSAPrivateKey


def b64u(raw: bytes) -> str:
    return base64.urlsafe_b64encode(raw).rstrip(b"=").decode("ascii")


def unb64u(text: str) -> bytes:
    raw = base64.b64decode(text + "=" * (-len(text) % 4), altchars=b"-_", validate=True)
    if b64u(raw) != text:
        raise ValueError("invalid base64url encoding")
    return raw


def _public(n: int, e: int) -> rsa.RSAPublicKey:
    return rsa.RSAPublicNumbers(e, n).public_key()


def _numbers(key: rsa.RSAPrivateKey) -> tuple[int, int, int]:
    values = key.private_numbers()
    return values.public_numbers.n, values.public_numbers.e, values.d


def generate_rsa_key(bits: int = 4096) -> tuple[int, int, int]:
    """Retain the existing (n, e, d) interface for Python callers."""
    return _numbers(rsa.generate_private_key(_EXPONENT, bits))


def _factor_pair(n: int, e: int, d: int) -> tuple[int, int]:
    # Compatibility for callers supplying their complete private key as numbers.
    return rsa.rsa_recover_prime_factors(n, e, d)


def _from_numbers(n: int, e: int, d: int, p: int, q: int) -> rsa.RSAPrivateKey:
    return rsa.RSAPrivateNumbers(
        p,
        q,
        d,
        rsa.rsa_crt_dmp1(d, p),
        rsa.rsa_crt_dmq1(d, q),
        rsa.rsa_crt_iqmp(p, q),
        rsa.RSAPublicNumbers(e, n),
    ).private_key()


def _private(n: int, d: Private) -> rsa.RSAPrivateKey:
    if isinstance(d, rsa.RSAPrivateKey):
        if d.public_key().public_numbers().n != n:
            raise ValueError("private key mismatch")
        return d
    return _from_numbers(n, _EXPONENT, d, *_factor_pair(n, _EXPONENT, d))


def public_key_pem(n: int, e: int) -> str:
    return (
        _public(n, e)
        .public_bytes(
            serialization.Encoding.PEM, serialization.PublicFormat.SubjectPublicKeyInfo
        )
        .decode("ascii")
    )


def _private_pem(key: rsa.RSAPrivateKey) -> str:
    return key.private_bytes(
        serialization.Encoding.PEM,
        serialization.PrivateFormat.PKCS8,
        serialization.NoEncryption(),
    ).decode("ascii")


def private_key_pem(n: int, e: int, d: int, p: int, q: int) -> str:
    return _private_pem(_from_numbers(n, e, d, p, q))


def generate_pem_pair(bits: int = 4096) -> tuple[str, str]:
    key = rsa.generate_private_key(_EXPONENT, bits)
    public = key.public_key().public_numbers()
    return _private_pem(key), public_key_pem(public.n, public.e)


def _pem_body(text: str, kind: str) -> bytes:
    lines = text.strip().splitlines()
    if (
        len(lines) < 3
        or lines[0] != f"-----BEGIN {kind}-----"
        or lines[-1] != f"-----END {kind}-----"
    ):
        raise ValueError(f"not a {kind} PEM")
    return base64.b64decode("".join(lines[1:-1]), validate=True)


def parse_public_spki(der: bytes) -> tuple[int, int]:
    key = serialization.load_der_public_key(der)
    if (
        not isinstance(key, rsa.RSAPublicKey)
        or key.public_bytes(
            serialization.Encoding.DER, serialization.PublicFormat.SubjectPublicKeyInfo
        )
        != der
    ):
        raise ValueError("expected RSA SubjectPublicKeyInfo")
    public = key.public_numbers()
    return public.n, public.e


def load_private_key(text: str) -> tuple[int, int, rsa.RSAPrivateKey]:
    """Validate once at startup and reuse the native key for the record stream."""
    key = serialization.load_der_private_key(
        _pem_body(text, "PRIVATE KEY"), password=None
    )
    if not isinstance(key, rsa.RSAPrivateKey):
        raise ValueError("expected an RSA private key")
    public = key.public_key().public_numbers()
    return public.n, public.e, key


def parse_private_pkcs8(text: str) -> tuple[int, int, int]:
    return _numbers(load_private_key(text)[2])


def rsassa_pss_sign(n: int, d: Private, msg: bytes) -> bytes:
    return _private(n, d).sign(msg, _PSS, hashes.SHA256())


def rsassa_pss_verify(n: int, e: int, msg: bytes, sig: bytes, *, legacy=False) -> bool:
    if legacy:
        return v1.verify(n, e, msg, sig)
    try:
        _public(n, e).verify(sig, msg, _PSS, hashes.SHA256())
    except InvalidSignature:
        return False
    return True


def _cipher(key: bytes) -> AESGCM:
    if len(key) != _AES_KEY_LEN:
        raise ValueError("expected a 256-bit record key")
    return AESGCM(key)


def aes_gcm_encrypt(
    key: bytes, plaintext: bytes, aad: bytes = b""
) -> tuple[bytes, bytes]:
    iv = secrets.token_bytes(12)
    return iv, _cipher(key).encrypt(iv, plaintext, aad)


def aes_gcm_decrypt(
    key: bytes, iv: bytes, ct_and_tag: bytes, aad: bytes = b"", *, legacy=False
) -> bytes:
    if len(iv) != 12 or len(ct_and_tag) < 16:
        raise ValueError("invalid record encoding")
    try:
        plain = _cipher(key).decrypt(iv, ct_and_tag, aad)
    except InvalidTag as exc:
        raise ValueError("authentication failed") from exc
    if legacy:
        # v1 used the normal GCM tag but a different initial counter.
        return v1.read_authenticated(key, iv, ct_and_tag[:-16])
    return plain


def rsa_oaep_encrypt(n: int, e: int, plaintext: bytes) -> bytes:
    return _public(n, e).encrypt(plaintext, _OAEP)


def rsa_oaep_decrypt(n: int, d: Private, ciphertext: bytes) -> bytes:
    return _private(n, d).decrypt(ciphertext, _OAEP)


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
    server_priv: tuple[int, Private],
    seq: int | None = None,
    prev: str | None = None,
) -> dict:
    """Encrypt to the operator public key, sign with the server private key.

    ``operator_pub`` is (n, e) of the operator key; ``server_priv`` is
    (n, d) of the server signing key. A loaded key can stand in for d.
    When supplied, ``seq`` and ``prev`` are included in the signed envelope, forming a hash chain that lets the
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
    sealed: dict, operator_priv_n: int, operator_d: Private, server_pub: tuple[int, int]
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
