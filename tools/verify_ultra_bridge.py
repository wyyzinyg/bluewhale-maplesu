#!/usr/bin/env python3
"""Fail closed if the built APK omits the real Ultra bridge.

The 32738/32739 build disabled `maplesu_ultra_bridge` to work around an old SDK
archive, which also made the packaged APK unable to load Ultra's JNI class. The
32739 root patch re-enables the bridge build; this gate makes a missing/empty
artifact a hard build failure instead of a silent runtime UnsatisfiedLinkError.
"""
from __future__ import annotations

import hashlib
import sys
import zipfile

BRIDGE = "lib/arm64-v8a/libmaplesu_ultra_bridge.so"
MIN_BYTES = 1024


def main() -> int:
    if len(sys.argv) != 2:
        print(f"usage: {sys.argv[0]} <apk>", file=sys.stderr)
        return 2
    apk = sys.argv[1]
    try:
        with zipfile.ZipFile(apk) as archive:
            try:
                payload = archive.read(BRIDGE)
            except KeyError:
                print(f"FATAL: missing {BRIDGE}", file=sys.stderr)
                return 1
    except FileNotFoundError:
        print(f"FATAL: APK not found: {apk}", file=sys.stderr)
        return 2
    except zipfile.BadZipFile:
        print(f"FATAL: not a valid APK: {apk}", file=sys.stderr)
        return 2

    if len(payload) < MIN_BYTES:
        print(f"FATAL: {BRIDGE} is too small: {len(payload)} bytes", file=sys.stderr)
        return 1
    digest = hashlib.sha256(payload).hexdigest()
    print(f"Ultra bridge OK: {BRIDGE} {len(payload)} bytes sha256={digest}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
