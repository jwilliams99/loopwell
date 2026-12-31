"""Published AES example and independent OpenSSL checks with disposable keys."""

import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from artexpit import crypto


class Interop(unittest.TestCase):
    def test_nist_aes256_gcm_example_2(self):
        # NIST AES_GCM.pdf pp. 22–23. All inputs are public test data.
        key = bytes.fromhex("feffe9928665731c6d6a8f9467308308" * 2)
        iv = bytes.fromhex("cafebabefacedbaddecaf888")
        plain = bytes.fromhex(
            "d9313225f88406e5a55909c5aff5269a86a7a9531534f7da2e4c303d8a318a72"
            "1c3c0c95956809532fcf0e2449a6b525b16aedf5aa0de657ba637b391aafd255"
        )
        expected = bytes.fromhex(
            "522dc1f099567d07f47f37a32a84427d643a8cdcbfe5c0c97598a2bd2555d1aa"
            "8cb08e48590dbb3da7b08b1056828838c5f61e6393ba7a0abcc9f662898015ad"
            "b094dac5d93471bdec1a502270e3cc6c"
        )
        with patch.object(crypto.secrets, "token_bytes", return_value=iv):
            self.assertEqual(crypto.aes_gcm_encrypt(key, plain), (iv, expected))
        self.assertEqual(crypto.aes_gcm_decrypt(key, iv, expected), plain)

    def test_public_key_requires_a_bit_string_with_zero_padding(self):
        # Only the framing is under test. No key material is needed.
        for framing, message in (
            (b"\x04\x01\x00", "expected BIT STRING"),
            (b"\x03\x01\x01", "unexpected BIT STRING padding"),
        ):
            with self.subTest(message=message):
                with self.assertRaisesRegex(ValueError, message):
                    crypto.parse_public_spki(b"\x30\x05\x30\x00" + framing)

    def test_openssl_signature_and_wrap(self):
        directory = Path(self.enterContext(tempfile.TemporaryDirectory()))
        n, e, d = crypto.generate_rsa_key(2048)
        secret = directory / "private"
        public = directory / "public"
        signature = directory / "signature"
        secret.write_text(
            crypto.private_key_pem(n, e, d, *crypto._factor_pair(n, e, d))
        )
        public.write_text(crypto.public_key_pem(n, e))
        message = b"synthetic record"
        signature.write_bytes(crypto.rsassa_pss_sign(n, d, message))

        def run(*args, data=message):
            return subprocess.run(
                ["openssl", *args], input=data, capture_output=True, check=True
            ).stdout

        run("pkey", "-in", secret, "-check", "-noout")
        opts = ["-sigopt", "rsa_padding_mode:pss", "-sigopt", "rsa_pss_saltlen:32"]
        run("dgst", "-sha256", "-verify", public, "-signature", signature, *opts)
        sig = run("dgst", "-sha256", "-sign", secret, *opts)
        self.assertTrue(crypto.rsassa_pss_verify(n, e, message, sig))
        oaep = ["-pkeyopt", "rsa_padding_mode:oaep", "-pkeyopt", "rsa_oaep_md:sha256"]
        wrapped = run("pkeyutl", "-encrypt", "-pubin", "-inkey", public, *oaep)
        self.assertEqual(crypto.rsa_oaep_decrypt(n, d, wrapped), message)
        opened = run(
            "pkeyutl",
            "-decrypt",
            "-inkey",
            secret,
            *oaep,
            data=crypto.rsa_oaep_encrypt(n, e, message)
        )
        self.assertEqual(opened, message)

    def test_write_version_two(self):
        n, e, d = crypto.generate_rsa_key(1024)
        sealed = crypto.seal({"event": "example"}, (n, e), (n, d))
        self.assertEqual(sealed["v"], 2)
        sealed["v"] = 3
        with self.assertRaises(ValueError):
            crypto.verify_envelope(sealed, (n, e))

    def test_read_legacy_components(self):
        # Synthetic public verification fixture from the pre-upgrade writer.
        public_n = int(
            "a7b99a05a31a53cb115a1fd189d41a6046853f9cdabd70701a9e253a976639ac0027b0b92f9b669fc85ba1ea0103f119659bcebcc8f7b1fc154074439b0b5c97263f56457fbd8afbd7e6517f3639190f5dbaccca57dd2641f1d80d074d03bcac61291aaca1c126edcffbc796700a95260f795ceb84b746d40dfccd5bdca45659",
            16,
        )
        signature = bytes.fromhex(
            "8ac2f2630536493bea9aa490977d24d1154c66a6238afa6091393ea91d2d976d59e3b0891cf7f9ca91f0de743727d912525e8bd157497504f660cd50eaa85709ad692b9c0f24e5ff1e475cdc78c4b87e5a050d782443be9d72fbf588e85ed669d60dc68a2bc4c33691134d2f0458a558382c4a7d419f8f1488c727734c364701"
        )
        self.assertTrue(
            crypto.rsassa_pss_verify(
                public_n, 65537, b"example", signature, legacy=True
            )
        )
        ciphertext = bytes.fromhex("7af15a2164abc4c6b354da6015e7fb4c18ce06d2718ebb")
        self.assertEqual(
            crypto.aes_gcm_decrypt(
                bytes(32), bytes(12), ciphertext, aad=b"artexpit-v1", legacy=True
            ),
            b"example",
        )
