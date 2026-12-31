"""Exercise the version, signer and fallback contracts without any signing key or SDK."""
from contextlib import redirect_stdout
import io
import hashlib
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import package_apk as apk
from app_version import read_version, version_code


class VersionTest(unittest.TestCase):
    def test_updater_code_and_invalid_names(self):
        self.assertEqual(version_code("1.4.2-private"), 10402)
        self.assertEqual(version_code("2.0.0-private"), 20000)
        for name in ("1.4.2", "1.04.2-private", "v1.4.2-private", "1.100.0-private", "../bad"):
            with self.subTest(name=name), self.assertRaises(ValueError):
                version_code(name)

    def test_ambiguous_or_inconsistent_gradle_version(self):
        text = 'versionName = "1.4.2-private"\nversionCode = 10402\n'
        self.assertEqual(read_version(text), ("1.4.2-private", 10402))
        for broken in (text + text, "", text.replace("10402", "10403")):
            with self.assertRaises(ValueError):
                read_version(broken)


class PackageTest(unittest.TestCase):
    def test_secret_sets_never_mix(self):
        current = dict.fromkeys(apk.REQUIRED, "synthetic")
        legacy = dict.fromkeys(apk.LEGACY, "synthetic")
        self.assertEqual(apk.signing_inputs(legacy), "legacy")
        self.assertEqual(apk.signing_inputs(current | legacy), "explicit")
        for missing in current:
            self.assertIsNone(apk.signing_inputs(current | legacy | {missing: ""}))
        for missing in legacy:
            self.assertIsNone(apk.signing_inputs(legacy | {missing: ""}))

    def test_single_pinned_modern_signature(self):
        pin = "a" * 64
        v2 = "Verified using v2 scheme (APK Signature Scheme v2): true\n"
        signer = f"Signer #1 certificate SHA-256 digest: {pin}\n"
        with patch.object(apk, "tool", return_value=v2 + signer):
            apk.verify("apksigner", "test.apk", pin)
            with self.assertRaises(ValueError):
                apk.verify("apksigner", "test.apk", "b" * 64)
        for output in (signer, v2, v2 + signer * 2, v2 + signer + signer.replace("#1", "#2").replace(pin, "b" * 64)):
            with patch.object(apk, "tool", return_value=output), self.assertRaises(ValueError):
                apk.verify("apksigner", "test.apk", pin)

    def test_debug_fallback_only_copies_verified_apk(self):
        with tempfile.TemporaryDirectory() as tmp:
            before = Path.cwd()
            try:
                os.chdir(tmp)
                name, code = read_version(apk.GRADLE.read_text("utf-8"))
                filename = f"ImmichTV-{name}-{code}-debug.apk"
                candidates = Path("candidates")
                candidates.mkdir()
                data = b"sample"
                (candidates / filename).write_bytes(data)
                env = {"RUNNER_TEMP": tmp, "APKSIGNER": "apksigner", "GITHUB_OUTPUT": "output"}
                with patch.object(os, 'environ', env), patch.object(apk, "verify") as verify, \
                        patch.object(apk, "sign") as sign, redirect_stdout(io.StringIO()):
                    apk.package()
                    verify.assert_called_once()
                    sign.assert_not_called()
                self.assertEqual(Path("output").read_text(), "kind=debug\n")
                out = Path("deliverables")
                self.assertEqual(list(out.glob("*.apk")), [out / filename])
                self.assertEqual((out / filename).read_bytes(), data)
                self.assertEqual((out / "SHA256SUMS.txt").read_text(),
                                 f"{hashlib.sha256(data).hexdigest()}  {filename}\n")
            finally:
                os.chdir(before)

    def test_invalid_signing_material_fails_closed(self):
        with tempfile.TemporaryDirectory() as tmp:
            env = dict.fromkeys(apk.REQUIRED, "not a keystore!")
            with patch.object(os, 'environ', env), self.assertRaises(ValueError):
                apk.sign("apksigner", Path("input"), Path("output"), "explicit", "a" * 64, Path(tmp))
