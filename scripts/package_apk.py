#!/usr/bin/env python3
"""Package exactly one audited APK. No Gradle process ever receives CI signing secrets."""
import base64
import hashlib
import os
from pathlib import Path
import re
import shutil
import subprocess
import tempfile

from app_version import GRADLE, read_version

ROOT = GRADLE.parents[1]
VERIFIER = ROOT / "app/src/main/java/nl/giejay/android/tv/immich/update/UpdateApkVerifier.kt"
REQUIRED = ("KEYSTORE_BASE64", "KEYSTORE_PASSWORD", "KEY_ALIAS", "KEY_PASSWORD")
LEGACY = ("RELEASE_KEYSTORE_BASE64", "RELEASE_KEYSTORE_PASSWORD", "RELEASE_KEY_PASSWORD",
          "RELEASE_CERT_SHA256")


def signing_inputs(env):
    # Never combine parts of two keystores. Legacy aliases are resolved by certificate.
    if any(env.get(k) for k in REQUIRED):
        return "explicit" if all(env.get(k) for k in REQUIRED) else None
    return "legacy" if all(env.get(k) for k in LEGACY) else None


def pinned_digest():
    pins = re.findall(r'const val SIGNER_SHA256 = "([0-9a-f]{64})"', VERIFIER.read_text("utf-8"))
    if len(pins) != 1:
        raise ValueError("Expected one public certificate pin in UpdateApkVerifier")
    return pins[0]


def unsigned_env():
    # Verifiers and fallback builds must not inherit even partially configured secrets.
    return {k: v for k, v in os.environ.items() if k not in REQUIRED + LEGACY}


def tool(*args, env=None):
    # Do not log commands, aliases or diagnostics containing signing metadata.
    result = subprocess.run(args, env=unsigned_env() if env is None else env,
                            capture_output=True, text=True, errors="replace")
    if result.returncode:
        raise ValueError(f"{Path(args[0]).name} failed. Check signing inputs and APK integrity.")
    return result.stdout


def sign(apksigner, source, target, mode, expected, work):
    # Unpack variable names, never password values, for apksigner's env: arguments.
    if mode == "explicit":
        blob_var, store_var, alias_var, key_var = REQUIRED
        alias = os.environ[alias_var]
    elif mode == "legacy":
        blob_var, store_var, key_var, _ = LEGACY
    else:
        raise ValueError("Unknown signing mode")
    encoded = os.environ[blob_var]
    configured = re.sub(r"[:\s]", "", os.environ.get("RELEASE_CERT_SHA256", "")).lower()
    if configured and configured != expected:
        raise ValueError("Configured certificate differs from the in-app updater pin")
    keystore = work / "release.keystore"
    keystore.write_bytes(base64.b64decode("".join(encoded.split()), validate=True))
    keystore.chmod(0o600)
    env = unsigned_env()
    env.update({name: os.environ[name] for name in (store_var, key_var)})
    if mode == "legacy":
        alias_file = work / "alias"
        env["RELEASE_CERT_SHA256"] = expected
        tool("java", ROOT / "scripts/ResolveSigningAlias.java", keystore, alias_file, env=env)
        alias = alias_file.read_text("utf-8")

    tool(apksigner, "sign", "--ks", keystore, "--ks-key-alias", alias,
         "--ks-pass", "env:" + store_var, "--key-pass", "env:" + key_var,
         "--v4-signing-enabled", "false", "--out", target, source, env=env)


def verify(apksigner, apk, expected=None):
    output = tool(apksigner, "verify", "--verbose", "--print-certs", apk)
    if not re.search(r"^Verified using v[23](?:\.1)? scheme .*: true\s*$", output, re.M):
        raise ValueError("No modern APK signature")
    digests = re.findall(r"^(?:V[\d.]+ )?Signer #\d+ certificate SHA-256 digest: ([a-fA-F0-9]{64})\s*$",
                             output, re.M)
    if len(digests) != 1 or (expected and digests[0].lower() != expected):
        raise ValueError("Unexpected signer. Refusing to publish an incompatible update.")


def package():
    name, code = read_version(GRADLE.read_text("utf-8"))
    stem = f"ImmichTV-{name}-{code}"
    apksigner = os.environ["APKSIGNER"]
    mode = signing_inputs(os.environ)
    kind = "release" if mode else "debug"
    out = Path("deliverables")
    out.mkdir(exist_ok=False)
    source = Path("candidates") / f"{stem}-{'release-unsigned' if mode else 'debug'}.apk"
    if not 0 < source.stat().st_size <= 150 * 1024 * 1024:
        raise ValueError("APK outside updater size limits")
    filename = f"{stem}-{kind}.apk"
    with tempfile.TemporaryDirectory(dir=os.environ["RUNNER_TEMP"]) as temp:
        work = Path(temp)
        apk = work / filename
        if mode:
            expected = pinned_digest()
            sign(apksigner, source, apk, mode, expected, work)
            verify(apksigner, apk, expected)
            (out / "SIGNING-CERT-SHA256.txt").write_text(expected + "\n", encoding="ascii")
        else:
            print("Signing secrets incomplete. Delivering a test-only Debug APK in a draft.")
            shutil.copyfile(source, apk)
            verify(apksigner, apk)
        shutil.copyfile(apk, out / filename)
    if not 0 < (out / filename).stat().st_size <= 150 * 1024 * 1024:
        raise ValueError("Final APK exceeds updater size limit")
    with (out / filename).open("rb") as fh:
        digest = hashlib.file_digest(fh, "sha256").hexdigest()
    (out / "SHA256SUMS.txt").write_text(f"{digest}  {filename}\n", encoding="ascii")
    with open(os.environ["GITHUB_OUTPUT"], "a", encoding="utf-8") as output:
        print(f"kind={kind}", file=output)


if __name__ == "__main__":
    try:
        package()
    except (ValueError, OSError) as exc:
        raise SystemExit(f"APK packaging failed: {exc}") from exc
